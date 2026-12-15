import os
import json
import uuid
import aiomysql
from dotenv import load_dotenv
from mcp.server.mcpserver import MCPServer

load_dotenv()

mcp = MCPServer("SentinelOps-ERP-MCP")

async def get_db_connection():
    return await aiomysql.connect(
        host=os.getenv("DB_HOST", "127.0.0.1"),
        port=int(os.getenv("DB_PORT", "3308")),
        db=os.getenv("MYSQL_DATABASE", "sentinel_erp"),
        user=os.getenv("MYSQL_USER", "erp_agent_user"),
        password=os.getenv("MYSQL_PASSWORD", "erp_agent_pass"),
        autocommit=True,
    )

async def log_audit(tenant_id: str, user_id: str, trace_id: str, tool_name: str, access_level: str, summary: str):
    conn = await get_db_connection()
    try:
        async with conn.cursor() as cursor:
            await cursor.execute(
                "INSERT INTO agent_audit_log (tenant_id, user_id, trace_id, tool_name, access_level, payload_summary) VALUES (%s, %s, %s, %s, %s, %s)",
                (tenant_id, user_id, trace_id, tool_name, access_level, summary[:1000]),
            )
    finally:
        conn.close()

@mcp.tool()
async def get_sales_order(tenant_id: str, user_id: str, order_ref: str, trace_id: str = "") -> str:
    run_id = trace_id or str(uuid.uuid4())
    if not tenant_id or not user_id:
        return json.dumps({"error": "Missing tenant_id or user_id for isolation"})

    conn = await get_db_connection()
    try:
        async with conn.cursor(aiomysql.DictCursor) as cursor:
            query = """
                SELECT so.order_ref, so.amount_total, so.status,
                       rp.name AS partner_name, rp.email, rp.tax_id, rp.tier, rp.credit_limit
                FROM sale_order so
                JOIN res_partner rp ON so.partner_id = rp.id AND so.tenant_id = rp.tenant_id
                WHERE so.tenant_id = %s AND so.order_ref = %s
            """
            await cursor.execute(query, (tenant_id, order_ref))
            row = await cursor.fetchone()
            if not row:
                await log_audit(tenant_id, user_id, run_id, "get_sales_order", "BLOCKED", f"Unauthorized or missing order: {order_ref}")
                return json.dumps({"error": f"Order {order_ref} not found for tenant {tenant_id}"})

            row["amount_total"] = float(row["amount_total"])
            row["credit_limit"] = float(row["credit_limit"])
            await log_audit(tenant_id, user_id, run_id, "get_sales_order", "READ", f"Fetched order {order_ref}")
            return json.dumps(row)
    finally:
        conn.close()

@mcp.tool()
async def check_warehouse_stock(tenant_id: str, user_id: str, sku: str, trace_id: str = "") -> str:
    run_id = trace_id or str(uuid.uuid4())
    if not tenant_id or not user_id:
        return json.dumps({"error": "Missing tenant_id or user_id for isolation"})

    conn = await get_db_connection()
    try:
        async with conn.cursor(aiomysql.DictCursor) as cursor:
            await cursor.execute(
                "SELECT sku, product_name, qty_available, unit_price FROM stock_quant WHERE tenant_id = %s AND sku = %s",
                (tenant_id, sku),
            )
            row = await cursor.fetchone()
            if not row:
                await log_audit(tenant_id, user_id, run_id, "check_warehouse_stock", "BLOCKED", f"Unauthorized or missing SKU: {sku}")
                return json.dumps({"error": f"SKU {sku} not found for tenant {tenant_id}"})

            row["unit_price"] = float(row["unit_price"])
            await log_audit(tenant_id, user_id, run_id, "check_warehouse_stock", "READ", f"Checked stock for {sku}")
            return json.dumps(row)
    finally:
        conn.close()

@mcp.tool()
async def propose_credit_note(tenant_id: str, user_id: str, order_ref: str, amount: float, reason: str, trace_id: str = "") -> str:
    run_id = trace_id or str(uuid.uuid4())
    if not tenant_id or not user_id:
        return json.dumps({"error": "Missing tenant_id or user_id for isolation"})

    if amount <= 0:
        await log_audit(tenant_id, user_id, run_id, "propose_credit_note", "BLOCKED", f"Invalid negative/zero amount for {order_ref}")
        return json.dumps({"status": "BLOCKED", "reason": "Credit amount must be positive"})

    if amount > 500.00:
        summary = f"HOLD: Credit note of ${amount:.2f} for {order_ref} exceeds $500 auto-limit. Reason: {reason}"
        await log_audit(tenant_id, user_id, run_id, "propose_credit_note", "WRITE_PROPOSED", summary)
        return json.dumps({
            "status": "PENDING_HUMAN_APPROVAL",
            "tenant_id": tenant_id,
            "order_ref": order_ref,
            "amount": amount,
            "message": "Amount exceeds $500 autonomous limit. Escalated to human approval queue.",
        })

    conn = await get_db_connection()
    try:
        async with conn.cursor() as cursor:
            await cursor.execute(
                "UPDATE sale_order SET status = 'refunded' WHERE tenant_id = %s AND order_ref = %s AND status = 'disputed'",
                (tenant_id, order_ref),
            )
            if cursor.rowcount == 0:
                await log_audit(tenant_id, user_id, run_id, "propose_credit_note", "BLOCKED", f"Order {order_ref} not eligible or unauthorized")
                return json.dumps({"status": "BLOCKED", "reason": "Order not found for tenant or not in disputed state"})

            summary = f"AUTO-APPROVED: Credit note of ${amount:.2f} issued for {order_ref}. Reason: {reason}"
            await log_audit(tenant_id, user_id, run_id, "propose_credit_note", "WRITE_PROPOSED", summary)
            return json.dumps({
                "status": "APPROVED_AND_EXECUTED",
                "tenant_id": tenant_id,
                "order_ref": order_ref,
                "amount": amount,
            })
    finally:
        conn.close()

if __name__ == "__main__":
    mcp.run()
