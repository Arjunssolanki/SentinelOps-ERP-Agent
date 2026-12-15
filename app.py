import streamlit as st

from ui.state import init_session_state
from ui.sidebar import render_sidebar
from ui.tabs.triage import render_triage_tab
from ui.tabs.approvals import render_approvals_tab
from ui.tabs.audit import render_audit_tab

st.set_page_config(
    page_title="SentinelOps ERP Agent Console",
    page_icon="🛡️",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.title("🛡️ SentinelOps — Autonomous ERP Operations & Security Console")
st.caption(
    "Multi-Tenant Isolation | Local PII Anonymization | **MCP v2** Tools | "
    "**LangGraph** Cost-Aware Routing (`GPT-OSS-20B` / `Qwen3.8-27B` / `Gemini 2.5 Flash`)"
)

init_session_state()
render_sidebar()

tab_triage, tab_approvals, tab_audit = st.tabs(
    ["🚀 Live Agent Triage", "✅ Human-in-the-Loop Approvals", "📜 Immutable Audit & ERP State"]
)

with tab_triage:
    render_triage_tab()

with tab_approvals:
    render_approvals_tab()

with tab_audit:
    render_audit_tab()
