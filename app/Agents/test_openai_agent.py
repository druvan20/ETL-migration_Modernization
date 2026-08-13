"""
Smoke-test agent. Proves Phoenix captures:
  - custom agent_span() wrappers
  - auto-instrumented OpenAI SDK calls
  - auto-instrumented LangChain calls

Run:
    Terminal 1: phoenix serve
    Terminal 2: python -m app.agents.test_openai_agent
    Browser:    http://localhost:6006
"""
from __future__ import annotations

import os

from dotenv import load_dotenv
from langchain_openai import ChatOpenAI
from openai import OpenAI

from app.observability import (
    agent_span,
    init_tracing,
    set_span_attributes,
    shutdown_tracing,
)

load_dotenv()


def run_direct_openai_call(prompt: str) -> str:
    """Verifies OpenAIInstrumentor auto-capture."""
    with agent_span(
        "direct_openai_test",
        agent_name="test_agent",
        pipeline_id="pl_smoke_test",
        phase="validation",
        model="gpt-4o-mini",
    ):
        client = OpenAI(api_key=os.environ["OPENAI_API_KEY"])
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[{"role": "user", "content": prompt}],
            temperature=0,
        )
        output = response.choices[0].message.content or ""
        set_span_attributes(
            output_length=len(output),
            tokens_used=response.usage.total_tokens if response.usage else 0,
        )
        return output


def run_langchain_call(prompt: str) -> str:
    """Verifies LangChainInstrumentor auto-capture."""
    with agent_span(
        "langchain_test",
        agent_name="test_agent",
        pipeline_id="pl_smoke_test",
        phase="validation",
        framework="langchain",
    ):
        llm = ChatOpenAI(model="gpt-4o-mini", temperature=0)
        result = llm.invoke(prompt)
        output = result.content if isinstance(result.content, str) else str(result.content)
        set_span_attributes(output_length=len(output))
        return output


def main() -> None:
    init_tracing(project_name=os.getenv("PHOENIX_PROJECT_NAME", "etl-migration-intelligence"))
    try:
        print("─" * 60)
        print("Test 1: Direct OpenAI SDK call")
        print("─" * 60)
        out1 = run_direct_openai_call("In one sentence, what is ETL?")
        print(f"Response: {out1}\n")

        print("─" * 60)
        print("Test 2: LangChain ChatOpenAI call")
        print("─" * 60)
        out2 = run_langchain_call("In one sentence, what is PySpark?")
        print(f"Response: {out2}\n")

        print("✅ Smoke test complete — check Phoenix UI at http://localhost:6006")
    finally:
        shutdown_tracing()


if __name__ == "__main__":
    main()
