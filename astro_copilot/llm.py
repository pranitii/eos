"""One place to configure the LLM, so you can swap providers via .env."""
import os

from langchain.chat_models import init_chat_model


def get_llm(temperature: float = 0.3, max_words: int | None = None):
    # Format is "provider:model", e.g. "anthropic:claude-haiku-5-5",
    # "openai:gpt-4o-mini", or "ollama:llama3.1" (free, runs locally)
    model = os.getenv("MODEL", "anthropic:claude-haiku-5-5")
    extra = {}
    if model.startswith("ollama:"):
        extra["keep_alive"] = "30m"  # stay loaded between questions: loading takes several seconds
        if max_words:
            extra["num_predict"] = int(max_words * 1.6)
    elif max_words:
        extra["max_tokens"] = int(max_words * 1.6)
    return init_chat_model(model, temperature=temperature, **extra)
