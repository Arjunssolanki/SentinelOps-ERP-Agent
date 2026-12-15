import streamlit as st

def render_sidebar():
    with st.sidebar:
        st.header("Tenant & Session Isolation")
        st.session_state.tenant_id = st.selectbox(
            "Active Tenant ID",
            ["tenant_alpha", "tenant_beta"],
            index=0 if st.session_state.tenant_id == "tenant_alpha" else 1,
        )
        st.session_state.user_id = st.text_input(
            "Operator User ID",
            value=st.session_state.user_id,
        )
        st.divider()
        st.markdown("**Security Guardrails Active:**")
        st.markdown("- Cross-Tenant SQL Isolation (`WHERE tenant_id = %s`)")
        st.markdown("- Local PII Vault (`[PARTNER]`, `[TAX_ID]`, `[EMAIL]`)")
        st.markdown("- Autonomous Credit Cap: **$500.00 USD**")
