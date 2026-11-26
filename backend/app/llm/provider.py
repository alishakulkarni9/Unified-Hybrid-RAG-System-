"""Provider-independent LLM access via LangChain chat models.
LLM_PROVIDER=groq|gemini -> real model (Groq primary with Gemini fallback when both keys exist);
LLM_PROVIDER=mock -> `available=False`, every pipeline stage uses its deterministic path."""
from __future__ import annotations

import logging
import re
import time
from functools import lru_cache

from ..config import settings

log = logging.getLogger(__name__)


class LLM:
    name = "mock"
    available = False

    def complete(self, system: str, user: str) -> str:  # pragma: no cover - mock never called
        raise RuntimeError("No LLM configured (LLM_PROVIDER=mock)")


class LangChainLLM(LLM):
    available = True

    def __init__(self, provider: str):
        # Order (groq): primary Groq model -> fallback Groq model -> Gemini. Each Groq model has its own quota.
        groq, gemini = [], []
        if settings.groq_api_key:
            from langchain_groq import ChatGroq
            models = [settings.groq_model]
            if settings.groq_fallback_model and settings.groq_fallback_model != settings.groq_model:
                models.append(settings.groq_fallback_model)
            for i, m in enumerate(models):
                kw = {"reasoning_effort": "low"} if "gpt-oss" in m else {}
                # fewer retries on the primary when a fallback exists: fail over fast on rate limits
                retries = 1 if i < len(models) - 1 or settings.gemini_api_key else 2
                groq.append((ChatGroq(model=m, api_key=settings.groq_api_key, temperature=0, max_retries=retries,
                                      timeout=40, max_tokens=2500, **kw), f"groq:{m}"))  # cap runaway output
        if settings.gemini_api_key:
            from langchain_google_genai import ChatGoogleGenerativeAI
            gemini.append((ChatGoogleGenerativeAI(model=settings.gemini_model, google_api_key=settings.gemini_api_key,
                                                  temperature=0, max_retries=2, timeout=40, max_output_tokens=2500),
                           f"gemini:{settings.gemini_model}"))
        ordered = (groq + gemini) if provider == "groq" else (gemini + groq) if provider == "gemini" else []
        chain, names = [m for m, _ in ordered], [n for _, n in ordered]
        if not chain:
            raise RuntimeError(f"No API key for provider '{provider}'")
        self.model = chain[0].with_fallbacks(chain[1:]) if len(chain) > 1 else chain[0]
        self.name = " → ".join(names)
        self.calls = 0

    def complete(self, system: str, user: str) -> str:
        from langchain_core.messages import HumanMessage, SystemMessage
        t0 = time.perf_counter()
        res = self.model.invoke([SystemMessage(system), HumanMessage(user)])
        self.calls += 1
        log.info("LLM call %.0f ms", (time.perf_counter() - t0) * 1000)
        content = res.content
        if isinstance(content, list):  # some providers return content parts
            content = "".join(p.get("text", "") if isinstance(p, dict) else str(p) for p in content)
        return re.sub(r"<think>.*?</think>", "", content, flags=re.S).strip()


@lru_cache(maxsize=4)
def get_llm(provider: str | None = None) -> LLM:
    provider = (provider or settings.llm_provider).lower()
    if provider == "mock":
        return LLM()
    try:
        return LangChainLLM(provider)
    except Exception as e:  # never block the app on provider problems
        log.warning("LLM provider '%s' unavailable (%s); falling back to mock", provider, e)
        return LLM()
