import os
import io
import json
import asyncio
import boto3
import pandas as pd
import mysql.connector
from dotenv import load_dotenv
from pii_guard import SecurityViolationError
from agent_graph import run_agent_ticket

load_dotenv()

def get_db_connection():
    return mysql.connector.connect(
        host=os.getenv("DB_HOST", "127.0.0.1"),
        port=int(os.getenv("DB_PORT", "3308")),
        database=os.getenv("MYSQL_DATABASE", "sentinel_erp"),
        user=os.getenv("MYSQL_USER", "erp_agent_user"),
        password=os.getenv("MYSQL_PASSWORD", "erp_agent_pass"),
        autocommit=True,
    )

def fetch_csv_from_s3(bucket_name: str, object_key: str) -> pd.DataFrame:
    region = os.getenv("AWS_REGION", "ap-south-1").strip()
    access_key = os.getenv("AWS_ACCESS_KEY_ID", "").strip()
    secret_key = os.getenv("AWS_SECRET_ACCESS_KEY", "").strip()

    s3_client = boto3.client(
        "s3",
        region_name=region,
        aws_access_key_id=access_key,
        aws_secret_access_key=secret_key,
    )

    response = s3_client.get_object(Bucket=bucket_name, Key=object_key)
    csv_text = response["Body"].read().decode("utf-8")
    return pd.read_csv(io.StringIO(csv_text))

def ingest_s3_csv_to_mysql(bucket_name: str, object_key: str, max_rows: int = 500) -> dict:
    df = fetch_csv_from_s3(bucket_name, object_key).head(max_rows)
    conn = get_db_connection()
    inserted_orders = 0
    records = df.to_dict(orient="records")

    try:
        cursor = conn.cursor()
        for row in records:
            tenant_id = str(row["tenant_id"]).strip()
            partner_name = str(row["partner_name"]).strip()
            email = str(row["email"]).strip()
            tax_id = str(row["tax_id"]).strip()
            tier = str(row.get("tier", "standard")).strip()
            order_ref = str(row["order_ref"]).strip()
            amount_total = float(row["amount_total"])

            cursor.execute(
                "SELECT id FROM res_partner WHERE tenant_id = %s AND tax_id = %s",
                (tenant_id, tax_id),
            )
            existing_partner = cursor.fetchone()

            if existing_partner:
                partner_id = existing_partner[0]
            else:
                credit_limit = 5000.00 if tier == "enterprise" else 1000.00
                cursor.execute(
                    "INSERT INTO res_partner (tenant_id, name, email, tax_id, tier, credit_limit) VALUES (%s, %s, %s, %s, %s, %s)",
                    (tenant_id, partner_name, email, tax_id, tier, credit_limit),
                )
                partner_id = cursor.lastrowid

            cursor.execute(
                "INSERT IGNORE INTO sale_order (tenant_id, order_ref, partner_id, amount_total, status) VALUES (%s, %s, %s, %s, 'disputed')",
                (tenant_id, order_ref, partner_id, amount_total),
            )
            if cursor.rowcount > 0:
                inserted_orders += 1

        cursor.close()
    finally:
        conn.close()

    return {
        "rows_read": len(records),
        "orders_inserted": inserted_orders,
        "records": records,
    }

async def run_batch_from_s3(bucket_name: str, object_key: str, test_limit: int = 5) -> list[dict]:
    summary = ingest_s3_csv_to_mysql(bucket_name, object_key, max_rows=500)
    sample_records = summary["records"][:test_limit]
    results = []

    for row in sample_records:
        tenant_id = str(row["tenant_id"]).strip()
        order_ref = str(row["order_ref"]).strip()
        sku = str(row["sku"]).strip()
        ticket_text = str(row["ticket_text"]).strip()

        try:
            agent_out = await run_agent_ticket(
                tenant_id=tenant_id,
                user_id="s3_batch_tester",
                order_ref=order_ref,
                sku=sku,
                raw_ticket=ticket_text,
            )
            results.append({
                "tenant_id": tenant_id,
                "order_ref": order_ref,
                "status": agent_out.get("status"),
                "model": agent_out.get("selected_model"),
                "cost_usd": agent_out.get("estimated_cost_usd"),
            })
        except SecurityViolationError as sec_err:
            results.append({
                "tenant_id": tenant_id,
                "order_ref": order_ref,
                "status": "SECURITY_BLOCKED",
                "reason": str(sec_err),
            })
        except Exception as err:
            results.append({
                "tenant_id": tenant_id,
                "order_ref": order_ref,
                "status": "ERROR",
                "reason": str(err),
            })

    return results

if __name__ == "__main__":
    bucket = os.getenv("S3_BUCKET_NAME", "").strip()
    key = os.getenv("S3_CSV_KEY", "data/erp_disputes_batch.csv").strip()
    batch_results = asyncio.run(run_batch_from_s3(bucket, key, test_limit=5))
    print(json.dumps(batch_results, indent=2))
