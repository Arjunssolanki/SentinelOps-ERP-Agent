import os
import asyncio
import pandas as pd
import streamlit as st
from pii_guard import SecurityViolationError
from agent_graph import run_agent_ticket
from ui.state import get_sync_db
from s3_data_ingestor import ingest_s3_csv_to_mysql, run_batch_from_s3

def create_custom_order(tenant_id: str, partner_name: str, email: str, tax_id: str, order_ref: str, amount: float):
    conn = get_sync_db()
    try:
        cursor = conn.cursor()
        cursor.execute(
            "INSERT INTO res_partner (tenant_id, name, email, tax_id, tier, credit_limit) VALUES (%s, %s, %s, %s, 'enterprise', 5000.00)",
            (tenant_id, partner_name, email, tax_id),
        )
        partner_id = cursor.lastrowid
        cursor.execute(
            "INSERT INTO sale_order (tenant_id, order_ref, partner_id, amount_total, status) VALUES (%s, %s, %s, %s, 'disputed')",
            (tenant_id, order_ref, partner_id, amount),
        )
        cursor.close()
    finally:
        conn.close()

def reset_demo_orders():
    conn = get_sync_db()
    try:
        cursor = conn.cursor()
        cursor.execute("UPDATE sale_order SET status = 'disputed' WHERE order_ref IN ('SO-2026-101', 'SO-2026-102')")
        cursor.close()
    finally:
        conn.close()

def render_triage_tab():
    tenant_id = st.session_state.tenant_id
    user_id = st.session_state.user_id

    with st.expander("☁️ AWS S3 Dataset Ingestion & Batch Model Testing (500 Records)"):
        s3_col1, s3_col2, s3_col3 = st.columns([2, 2, 1])
        bucket_name = s3_col1.text_input("S3 Bucket Name", value=os.getenv("S3_BUCKET_NAME", ""))
        object_key = s3_col2.text_input("S3 CSV File Key", value=os.getenv("S3_CSV_KEY", "data/erp_disputes_batch.csv"))
        test_limit = s3_col3.number_input("Batch Test Rows", min_value=1, max_value=25, value=5, step=1)

        btn_ingest, btn_test_s3 = st.columns(2)
        if btn_ingest.button("1. Sync 500 S3 Rows into MySQL"):
            try:
                with st.spinner("Streaming CSV from AWS S3 into MySQL..."):
                    summary = ingest_s3_csv_to_mysql(bucket_name.strip(), object_key.strip(), max_rows=500)
                st.success(f"Read {summary['rows_read']} rows from S3; inserted {summary['orders_inserted']} new disputed orders into MySQL.")
            except Exception as err:
                st.error(f"S3 Ingestion Error: {err}")

        if btn_test_s3.button("2. Sync S3 & Run Agent Batch Test", type="primary"):
            try:
                with st.spinner(f"Running LangGraph agent across {int(test_limit)} S3 disputes..."):
                    batch_out = asyncio.run(run_batch_from_s3(bucket_name.strip(), object_key.strip(), test_limit=int(test_limit)))
                st.success(f"Processed {len(batch_out)} disputes directly from AWS S3!")
                st.dataframe(pd.DataFrame(batch_out), use_container_width=True)
            except Exception as err:
                st.error(f"S3 Batch Test Error: {err}")

    with st.expander("➕ Create Custom Client & Disputed Order (or Reset Demo Data)"):
        c_left, c_right = st.columns([3, 1])
        with c_left:
            with st.form("new_order_form"):
                r1c1, r1c2, r1c3 = st.columns(3)
                new_partner = r1c1.text_input("Client Company Name", value="Apex ColdStorage Ltd")
                new_email = r1c2.text_input("Client Email", value="ops@apexcold.in")
                new_tax = r1c3.text_input("GSTIN / Tax ID", value="27CCCCC3333C1Z9")
                r2c1, r2c2 = st.columns(2)
                new_ref = r2c1.text_input("New Order Ref", value="SO-2026-306")
                new_amt = r2c2.number_input("Order Amount ($ USD)", min_value=10.0, max_value=10000.0, value=750.0, step=50.0)
                if st.form_submit_button("Add Client & Disputed Order"):
                    try:
                        create_custom_order(tenant_id, new_partner.strip(), new_email.strip(), new_tax.strip(), new_ref.strip(), float(new_amt))
                        st.success(f"Created {new_ref} (${new_amt:.2f}) for {new_partner} under {tenant_id}!")
                    except Exception as e:
                        st.error(f"Could not create order: {e}")
        with c_right:
            st.markdown("**Demo Controls**")
            if st.button("Reset Sample Orders"):
                reset_demo_orders()
                st.info("SO-2026-101 & SO-2026-102 reset to disputed.")

    st.subheader(f"Submit Operational Dispute ({tenant_id})")
    default_order = "SO-2026-101" if tenant_id == "tenant_alpha" else "SO-2026-102"
    default_sku = "SKU-IND-01" if tenant_id == "tenant_alpha" else "SKU-PKG-09"
    default_ticket = (
        "Acme Logistics Pvt Ltd (GSTIN22AAAAA0000A1Z5, billing@acmelogistics.in) reported damaged thermal sensors on SO-2026-101 and requested a $1250 refund."
        if tenant_id == "tenant_alpha"
        else "Bistro Fresh Foods (orders@bistrofresh.com, GSTIN27BBBBB1111B2Z6) reported damaged crates on SO-2026-102 and requested a $240 credit note."
    )

    with st.form("triage_form"):
        c1, c2 = st.columns(2)
        order_ref = c1.text_input("Order Reference", value=default_order)
        sku = c2.text_input("Warehouse SKU", value=default_sku)
        raw_ticket = st.text_area("Incoming Customer / Vendor Ticket", value=default_ticket, height=100)
        submitted = st.form_submit_button("Run Autonomous Agent")

    if submitted:
        try:
            with st.spinner("Running Security Guard, MCP Tools, RAG Policy Search & Cost Router..."):
                result = asyncio.run(
                    run_agent_ticket(tenant_id, user_id, order_ref.strip(), sku.strip(), raw_ticket)
                )
                st.session_state.last_agent_result = result
        except SecurityViolationError as sec_err:
            st.error(f"SECURITY BLOCKED: {sec_err}")
            return
        except Exception as err:
            st.error(f"Execution Error: {err}")
            return

    result = st.session_state.last_agent_result
    if result:
        if result.get("status") == "BLOCKED_OR_NOT_FOUND":
            st.error(result.get("final_response"))
        else:
            st.success(
                f"Completed via **{result['selected_model']}** | "
                f"Est. Cost: **${result['estimated_cost_usd']:.4f}** | "
                f"Action Status: **{result['status']}**"
            )
            m1, m2 = st.columns(2)
            with m1:
                st.markdown("**Masked Payload Sent to Cloud LLM (Zero PII):**")
                st.code(result["masked_ticket"], language="text")
                st.json(result["mcp_action_result"])
            with m2:
                st.markdown("**Locally Re-Hydrated Final Output:**")
                st.write(result["final_response"])
