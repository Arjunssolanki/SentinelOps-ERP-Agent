import asyncio
import streamlit as st
from pii_guard import SecurityViolationError
from agent_graph import run_agent_ticket

def render_triage_tab():
    tenant_id = st.session_state.tenant_id
    user_id = st.session_state.user_id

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
