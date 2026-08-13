# filename: llm/__init__.py

"""LLM client + prompt registry."""

from .openai_client import OpenAIClient, get_openai_client

__all__ = ["OpenAIClient", "get_openai_client"]