"""One place to configure the LLM, so you can swap providers via .env."""
import os

from langchain.chat_models import init_chat_model


def get_llm(temperature: float = 0.3):
    # Format is "provider:model", e.g. "anthropic:claude-haiku-5-5",
    # "openai:gpt-4o-mini", or "ollama:llama3.1" (free, runs locally)
    return init_chat_model(os.getenv("MODEL", "anthropic:claude-haiku-5-5"),
                           temperature=temperature)
