import streamlit as st
from ui.state import fetch_tenant_orders, fetch_tenant_audit

def render_audit_tab():
    tenant_id = st.session_state.tenant_id

    orders_df = fetch_tenant_orders(tenant_id)
    audit_df = fetch_tenant_audit(tenant_id)

    c1, c2, c3 = st.columns(3)
    c1.metric("Tenant Orders", len(orders_df))
    c2.metric("Disputed / Pending HITL", int((orders_df["status"] == "disputed").sum()) if not orders_df.empty else 0)
    c3.metric("Audit Events Logged", len(audit_df))

    st.subheader(f"ERP Orders ({tenant_id})")
    st.dataframe(orders_df, use_container_width=True)

    st.subheader(f"Immutable Audit Trail ({tenant_id})")
    st.dataframe(audit_df, use_container_width=True)
