import os
import asyncio
from dotenv import load_dotenv
from langchain_groq import ChatGroq
from langchain_openai import ChatOpenAI
from langchain_core.messages import SystemMessage, HumanMessage

load_dotenv()

async def check_all_models():
    groq_key = os.getenv("GROQ_API_KEY", "").strip()
    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()

    print(f"GROQ_API_KEY loaded: {bool(groq_key)}")
    print(f"GEMINI_API_KEY loaded: {bool(gemini_key)}")
    print("-" * 55)

    models_to_test = [
        (
            "google/gemini-3.5-flash-lite (Reasoning Primary)",
            ChatOpenAI(
                model="gemini-3.5-flash-lite",
                temperature=0,
                api_key=gemini_key,
                base_url="https://generativelanguage.googleapis.com/v1beta/openai/",
            ) if gemini_key else None,
        ),
        (
            "groq/openai/gpt-oss-120b (Reasoning Failover)",
            ChatGroq(
                model="openai/gpt-oss-120b",
                temperature=0,
                api_key=groq_key,
            ) if groq_key else None,
        ),
        (
            "groq/openai/gpt-oss-20b (Economy & Fallback)",
            ChatGroq(
                model="openai/gpt-oss-20b",
                temperature=0,
                api_key=groq_key,
            ) if groq_key else None,
        ),
    ]

    messages = [
        SystemMessage(content="You are a connectivity test probe."),
        HumanMessage(content="Reply with OK only."),
    ]

    for label, llm in models_to_test:
        if llm is None:
            print(f"[SKIPPED] {label} -> Missing API key in .env")
            continue

        try:
            response = await llm.ainvoke(messages)
            reply = response.content.strip()
            print(f"[CONNECTED] {label} -> Response: {reply}")
        except Exception as exc:
            print(f"[FAILED] {label} -> {type(exc).__name__}: {exc}")

if __name__ == "__main__":
    asyncio.run(check_all_models())
