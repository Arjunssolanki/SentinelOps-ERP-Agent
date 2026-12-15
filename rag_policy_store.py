import os
import chromadb
from chromadb.utils import embedding_functions

os.environ["ONNX_CACHE_DIR"] = os.path.join(os.getcwd(), "models")

SOP_DOCUMENTS = [
    {
        "id": "SOP-FIN-01",
        "tenant_id": "global",
        "category": "refund_authority",
        "text": "Policy SOP-FIN-01: Autonomous AI agents may auto-approve credit notes up to $500.00 USD only when order status is disputed and inventory damage or shortage is verified. Any credit note exceeding $500.00 USD MUST be escalated for Human-in-the-Loop manager approval.",
    },
    {
        "id": "SOP-OPS-02",
        "tenant_id": "global",
        "category": "tier_sla",
        "text": "Policy SOP-OPS-02: Enterprise tier partners receive priority 4-hour dispute triage and replacement stock reservation if warehouse stock exceeds 10 units. Standard tier partners receive 24-hour SLA resolution.",
    },
    {
        "id": "SOP-SEC-03",
        "tenant_id": "global",
        "category": "data_privacy",
        "text": "Policy SOP-SEC-03: Raw partner names, tax IDs, emails, and phone numbers must never be transmitted unmasked to external LLM APIs. All write actions require an immutable audit log entry with tenant_id, user_id, and trace_id.",
    },
    {
        "id": "SOP-INV-04",
        "tenant_id": "global",
        "category": "low_stock",
        "text": "Policy SOP-INV-04: If warehouse stock for a disputed SKU falls below 10 units, do not promise immediate replacement shipment; issue a credit note proposal instead and flag procurement.",
    },
]

class PolicyVectorStore:
    def __init__(self, persist_dir: str = "./chroma_db"):
        self.client = chromadb.PersistentClient(path=persist_dir)
        self.embed_fn = embedding_functions.DefaultEmbeddingFunction()
        self.collection = self.client.get_or_create_collection(
            name="sentinel_sop_policies",
            embedding_function=self.embed_fn,
        )
        self._seed_policies()

    def _seed_policies(self):
        existing = self.collection.count()
        if existing == 0:
            self.collection.add(
                ids=[doc["id"] for doc in SOP_DOCUMENTS],
                documents=[doc["text"] for doc in SOP_DOCUMENTS],
                metadatas=[{"category": doc["category"], "tenant_id": doc["tenant_id"]} for doc in SOP_DOCUMENTS],
            )

    def retrieve_policies(self, query: str, n_results: int = 2) -> list[dict]:
        results = self.collection.query(query_texts=[query], n_results=n_results)
        matched = []
        if results and results["documents"]:
            for idx, doc_text in enumerate(results["documents"][0]):
                matched.append({
                    "policy_id": results["ids"][0][idx],
                    "text": doc_text,
                })
        return matched

