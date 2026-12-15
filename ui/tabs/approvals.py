import pandas as pd
import streamlit as st
from ui.state import fetch_tenant_orders, execute_human_approval

def render_approvals_tab():
    tenant_id = st.session_state.tenant_id
    user_id = st.session_state.user_id

    st.subheader("Manager Approval Queue (Disputes > $500 Autonomous Cap)")
    orders_df = fetch_tenant_orders(tenant_id)
    disputed_df = orders_df[orders_df["status"] == "disputed"] if not orders_df.empty else pd.DataFrame()

    if disputed_df.empty:
        st.info("No disputed orders pending manager approval for this tenant.")
    else:
        st.dataframe(disputed_df, use_container_width=True)
        target_order = st.selectbox("Select Order for Decision", disputed_df["order_ref"].tolist())
        b1, b2 = st.columns(2)
        if b1.button("Approve & Issue Credit Note", type="primary"):
            execute_human_approval(tenant_id, user_id, target_order, "APPROVE")
            st.success(f"Approved credit note for {target_order}. Audit log updated.")
            st.rerun()
        if b2.button("Reject Dispute"):
            execute_human_approval(tenant_id, user_id, target_order, "REJECT")
            st.warning(f"Rejected dispute for {target_order}. Order restored to confirmed.")
            st.rerun()
