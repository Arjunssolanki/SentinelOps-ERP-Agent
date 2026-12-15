import os
import pandas as pd
import mysql.connector
import streamlit as st
from dotenv import load_dotenv

load_dotenv()

def init_session_state():
    if "tenant_id" not in st.session_state:
        st.session_state.tenant_id = "tenant_alpha"
    if "user_id" not in st.session_state:
        st.session_state.user_id = "manager_arjun"
    if "last_agent_result" not in st.session_state:
        st.session_state.last_agent_result = None

def get_sync_db():
    return mysql.connector.connect(
        host=os.getenv("DB_HOST", "127.0.0.1"),
        port=int(os.getenv("DB_PORT", "3308")),
        database=os.getenv("MYSQL_DATABASE", "sentinel_erp"),
        user=os.getenv("MYSQL_USER", "erp_agent_user"),
        password=os.getenv("MYSQL_PASSWORD", "erp_agent_pass"),
        autocommit=True,
    )

def fetch_tenant_orders(tenant_id: str) -> pd.DataFrame:
    conn = get_sync_db()
    try:
        query = """
            SELECT so.order_ref, rp.name AS partner_name, rp.tier, so.amount_total, so.status, so.created_at
            FROM sale_order so
            JOIN res_partner rp ON so.partner_id = rp.id AND so.tenant_id = rp.tenant_id
            WHERE so.tenant_id = %s
            ORDER BY so.id DESC
        """
        return pd.read_sql(query, conn, params=(tenant_id,))
    finally:
        conn.close()

def fetch_tenant_audit(tenant_id: str) -> pd.DataFrame:
    conn = get_sync_db()
    try:
        query = """
            SELECT id, user_id, trace_id, tool_name, access_level, payload_summary, executed_at
            FROM agent_audit_log
            WHERE tenant_id = %s
            ORDER BY id DESC
            LIMIT 25
        """
        return pd.read_sql(query, conn, params=(tenant_id,))
    finally:
        conn.close()

def execute_human_approval(tenant_id: str, approver_id: str, order_ref: str, decision: str):
    conn = get_sync_db()
    try:
        cursor = conn.cursor()
        new_status = "refunded" if decision == "APPROVE" else "confirmed"
        cursor.execute(
            "UPDATE sale_order SET status = %s WHERE tenant_id = %s AND order_ref = %s",
            (new_status, tenant_id, order_ref),
        )
        cursor.execute(
            "INSERT INTO agent_audit_log (tenant_id, user_id, trace_id, tool_name, access_level, payload_summary) VALUES (%s, %s, %s, %s, %s, %s)",
            (
                tenant_id,
                approver_id,
                "HUMAN-HITL-OVERRIDE",
                "human_approval_gate",
                "WRITE_PROPOSED",
                f"Manager {approver_id} chose {decision} for order {order_ref} -> status set to {new_status}",
            ),
        )
        cursor.close()
    finally:
        conn.close()
