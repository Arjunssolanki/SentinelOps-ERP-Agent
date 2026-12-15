import asyncio
import streamlit as st
from pii_guard import SecurityViolationError
from agent_graph import run_agent_ticket
from ui.state import get_sync_db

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

    with st.expander("➕ Create Custom Client & Disputed Order (or Reset Demo Data)"):
        c_left, c_right = st.columns([3, 1])
        with c_left:
            with st.form("new_order_form"):
                r1c1, r1c2, r1c3 = st.columns(3)
                new_partner = r1c1.text_input("Client Company Name", value="Apex ColdStorage Ltd")
                new_email = r1c2.text_input("Client Email", value="ops@apexcold.in")
                new_tax = r1c3.text_input("GSTIN / Tax ID", value="27CCCCC3333C1Z9")
                r2c1, r2c2 = st.columns(2)
                new_ref = r2c1.text_input("New Order Ref", value="SO-2026-305")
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
