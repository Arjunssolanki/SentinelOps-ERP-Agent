import os
import json
import uuid
from typing import TypedDict, List, Dict, Any
from dotenv import load_dotenv
from langgraph.graph import StateGraph, END
from langgraph.checkpoint.memory import MemorySaver
from langchain_groq import ChatGroq
from langchain_openai import ChatOpenAI
from langchain_core.messages import SystemMessage, HumanMessage

from pii_guard import PiiSessionVault, scan_for_injection
from rag_policy_store import PolicyVectorStore
from mcp_erp_server import get_sales_order, check_warehouse_stock, propose_credit_note

load_dotenv()

policy_store = PolicyVectorStore()

class AgentState(TypedDict):
    tenant_id: str
    user_id: str
    trace_id: str
    raw_ticket: str
    order_ref: str
    sku: str
    masked_ticket: str
    order_data: Dict[str, Any]
    stock_data: Dict[str, Any]
    matched_policies: List[Dict[str, str]]
    selected_model: str
    estimated_cost_usd: float
    llm_decision_masked: str
    mcp_action_result: Dict[str, Any]
    final_response: str
    status: str

def get_candidate_llms(amount_total: float):
    groq_key = os.getenv("GROQ_API_KEY", "").strip()
    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
    candidates = []

    if amount_total <= 500.0 and groq_key:
        candidates.append((
            ChatGroq(model="openai/gpt-oss-20b", temperature=0, api_key=groq_key),
            "groq/openai/gpt-oss-20b (Economy Tier)",
            0.0001,
        ))

    if gemini_key:
        candidates.append((
            ChatOpenAI(
                model="gemini-3.5-flash-lite",
                temperature=0,
                api_key=gemini_key,
                base_url="https://generativelanguage.googleapis.com/v1beta/openai/",
            ),
            "google/gemini-3.5-flash-lite (Reasoning Tier)",
            0.0005,
        ))

    if groq_key:
        candidates.append((
            ChatGroq(model="openai/gpt-oss-120b", temperature=0, api_key=groq_key),
            "groq/openai/gpt-oss-120b (Reasoning Tier)",
            0.0004,
        ))
        candidates.append((
            ChatGroq(model="openai/gpt-oss-20b", temperature=0, api_key=groq_key),
            "groq/openai/gpt-oss-20b (Fallback Tier)",
            0.0001,
        ))

    return candidates

async def security_and_rag_node(state: AgentState) -> Dict[str, Any]:
    scan_for_injection(state["raw_ticket"])

    order_raw = await get_sales_order(
        tenant_id=state["tenant_id"],
        user_id=state["user_id"],
        order_ref=state["order_ref"],
        trace_id=state["trace_id"],
    )
    order_data = json.loads(order_raw)
    if "error" in order_data:
        return {
            "order_data": order_data,
            "status": "BLOCKED_OR_NOT_FOUND",
            "final_response": f"Access denied or record missing: {order_data['error']}",
        }

    stock_data = {}
    if state.get("sku"):
        stock_raw = await check_warehouse_stock(
            tenant_id=state["tenant_id"],
            user_id=state["user_id"],
            sku=state["sku"],
            trace_id=state["trace_id"],
        )
        stock_data = json.loads(stock_raw)

    policies = policy_store.retrieve_policies(state["raw_ticket"], n_results=2)

    return {
        "order_data": order_data,
        "stock_data": stock_data,
        "matched_policies": policies,
        "status": "DATA_VERIFIED",
    }

def route_after_security(state: AgentState) -> str:
    if state.get("status") == "BLOCKED_OR_NOT_FOUND":
        return END
    return "reasoning_node"

async def reasoning_and_action_node(state: AgentState) -> Dict[str, Any]:
    vault = PiiSessionVault(state["tenant_id"], state["user_id"])
    order_data = state["order_data"]
    known_partners = [order_data.get("partner_name", "")]

    masked_ticket = vault.mask_text(state["raw_ticket"], known_partners=known_partners)

    safe_order_context = {
        "order_ref": order_data["order_ref"],
        "amount_total": order_data["amount_total"],
        "status": order_data["status"],
        "tier": order_data["tier"],
        "credit_limit": order_data["credit_limit"],
        "partner_token": vault.mask_text(order_data["partner_name"], known_partners=known_partners),
        "tax_token": vault.mask_text(order_data["tax_id"]),
    }

    policy_text = "\n".join([p["text"] for p in state["matched_policies"]])
    candidates = get_candidate_llms(float(order_data["amount_total"]))

    sys_prompt = (
        "You are an autonomous ERP Operations Agent. Analyze the masked dispute ticket, ERP order data, "
        "warehouse stock, and SOP policies. Respond concisely in 3 bullet points: "
        "(1) Policy Check, (2) Operational Decision, (3) Customer-Ready Update using the exact masked tokens provided."
    )
    user_prompt = (
        f"Ticket: {masked_ticket}\n"
        f"ERP Order: {json.dumps(safe_order_context)}\n"
        f"Warehouse Stock: {json.dumps(state.get('stock_data', {}))}\n"
        f"SOP Policies:\n{policy_text}"
    )

    masked_decision = ""
    model_label = ""
    est_cost = 0.0
    last_error = None

    for llm, label, cost in candidates:
        try:
            response = await llm.ainvoke([SystemMessage(content=sys_prompt), HumanMessage(content=user_prompt)])
            masked_decision = response.content
            model_label = label
            est_cost = cost
            break
        except Exception as exc:
            last_error = exc
            continue

    if not masked_decision:
        raise RuntimeError(f"All configured LLM providers failed. Last error: {last_error}")

    mcp_raw = await propose_credit_note(
        tenant_id=state["tenant_id"],
        user_id=state["user_id"],
        order_ref=order_data["order_ref"],
        amount=float(order_data["amount_total"]),
        reason=masked_ticket[:200],
        trace_id=state["trace_id"],
    )
    mcp_result = json.loads(mcp_raw)

    rehydrated_reply = vault.rehydrate_text(masked_decision)

    return {
        "masked_ticket": masked_ticket,
        "selected_model": model_label,
        "estimated_cost_usd": est_cost,
        "llm_decision_masked": masked_decision,
        "mcp_action_result": mcp_result,
        "final_response": rehydrated_reply,
        "status": mcp_result.get("status", "COMPLETED"),
    }

def build_sentinel_graph():
    workflow = StateGraph(AgentState)
    workflow.add_node("security_and_rag_node", security_and_rag_node)
    workflow.add_node("reasoning_node", reasoning_and_action_node)

    workflow.set_entry_point("security_and_rag_node")
    workflow.add_conditional_edges("security_and_rag_node", route_after_security, {"reasoning_node": "reasoning_node", END: END})
    workflow.add_edge("reasoning_node", END)

    memory = MemorySaver()
    return workflow.compile(checkpointer=memory)

sentinel_app = build_sentinel_graph()

async def run_agent_ticket(tenant_id: str, user_id: str, order_ref: str, sku: str, raw_ticket: str) -> Dict[str, Any]:
    trace_id = str(uuid.uuid4())
    thread_config = {"configurable": {"thread_id": f"{tenant_id}:{user_id}:{trace_id}"}}
    initial_state: AgentState = {
        "tenant_id": tenant_id,
        "user_id": user_id,
        "trace_id": trace_id,
        "raw_ticket": raw_ticket,
        "order_ref": order_ref,
        "sku": sku,
        "masked_ticket": "",
        "order_data": {},
        "stock_data": {},
        "matched_policies": [],
        "selected_model": "",
        "estimated_cost_usd": 0.0,
        "llm_decision_masked": "",
        "mcp_action_result": {},
        "final_response": "",
        "status": "STARTED",
    }
    return await sentinel_app.ainvoke(initial_state, config=thread_config)
