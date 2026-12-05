import json
import time
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Optional

import httpx

from app.config import settings

# Approximate USD per 1M tokens (Ollama local = $0.00)
MODEL_PRICING_PER_1M = {
    "gemini-2.0-flash": (0.10, 0.40),
    "gemini-1.5-flash": (0.075, 0.30),
    "gpt-4o-mini": (0.15, 0.60),
    "gpt-4o": (2.50, 10.00),
}


@dataclass
class LLMUsage:
    model_used: str
    prompt_tokens: int
    completion_tokens: int
    estimated_cost_usd: float
    llm_ms: int


def active_model_label() -> str:
    provider = settings.llm_provider.lower()
    if provider == "gemini":
        return f"gemini:{settings.gemini_model}"
    if provider == "openai":
        return f"openai:{settings.openai_model}"
    return f"ollama:{settings.ollama_model}"


def estimate_cost(provider: str, model: str, prompt_tokens: int, completion_tokens: int) -> float:
    if provider == "ollama" or provider == "extractive":
        return 0.0
    in_price, out_price = MODEL_PRICING_PER_1M.get(model, (0.15, 0.60))
    return round((prompt_tokens * in_price + completion_tokens * out_price) / 1_000_000.0, 6)


def _approx_tokens(text: str) -> int:
    return max(1, len(text) // 4)


async def stream_chat_completion(
    system_prompt: str,
    messages: list[dict[str, str]],
    usage_out: dict,
) -> AsyncIterator[str]:
    """
    Streams assistant tokens from configured LLM provider (ollama | gemini | openai).
    Populates usage_out with prompt_tokens, completion_tokens, estimated_cost_usd, llm_ms, model_used.
    """
    provider = settings.llm_provider.lower()
    t0 = time.perf_counter()
    prompt_text = system_prompt + "\n" + "\n".join(m["content"] for m in messages)
    prompt_tokens = _approx_tokens(prompt_text)
    completion_chunks: list[str] = []
    model_name = settings.ollama_model

    try:
        if provider == "ollama":
            model_name = settings.ollama_model
            payload = {
                "model": model_name,
                "stream": True,
                "messages": [{"role": "system", "content": system_prompt}, *messages],
                "options": {"temperature": 0.1},
            }
            async with httpx.AsyncClient(timeout=120.0) as client:
                async with client.stream(
                    "POST",
                    f"{settings.ollama_base_url.rstrip('/')}/api/chat",
                    json=payload,
                ) as resp:
                    resp.raise_for_status()
                    async for line in resp.aiter_lines():
                        if not line.strip():
                            continue
                        data = json.loads(line)
                        delta = data.get("message", {}).get("content", "")
                        if delta:
                            completion_chunks.append(delta)
                            yield delta
                        if data.get("done"):
                            prompt_tokens = data.get("prompt_eval_count") or prompt_tokens
                            comp_tok = data.get("eval_count") or _approx_tokens("".join(completion_chunks))
                            usage_out.update(
                                {
                                    "prompt_tokens": int(prompt_tokens),
                                    "completion_tokens": int(comp_tok),
                                }
                            )

        elif provider == "gemini":
            model_name = settings.gemini_model
            if not settings.gemini_api_key:
                raise RuntimeError("GEMINI_API_KEY is not configured in .env")
            contents = []
            for m in messages:
                role = "model" if m["role"] == "assistant" else "user"
                contents.append({"role": role, "parts": [{"text": m["content"]}]})
            payload = {
                "system_instruction": {"parts": [{"text": system_prompt}]},
                "contents": contents,
                "generationConfig": {"temperature": 0.1},
            }
            url = (
                f"https://generativelanguage.googleapis.com/v1beta/models/"
                f"{model_name}:streamGenerateContent?alt=sse&key={settings.gemini_api_key}"
            )
            async with httpx.AsyncClient(timeout=120.0) as client:
                async with client.stream("POST", url, json=payload) as resp:
                    resp.raise_for_status()
                    async for line in resp.aiter_lines():
                        if not line.startswith("data: "):
                            continue
                        raw = line[6:].strip()
                        if not raw or raw == "[DONE]":
                            continue
                        data = json.loads(raw)
                        cands = data.get("candidates") or []
                        if cands:
                            parts = cands[0].get("content", {}).get("parts") or []
                            for p in parts:
                                txt = p.get("text", "")
                                if txt:
                                    completion_chunks.append(txt)
                                    yield txt
                        um = data.get("usageMetadata")
                        if um:
                            usage_out["prompt_tokens"] = um.get("promptTokenCount", prompt_tokens)
                            usage_out["completion_tokens"] = um.get("candidatesTokenCount", 0)

        elif provider == "openai":
            model_name = settings.openai_model
            if not settings.openai_api_key:
                raise RuntimeError("OPENAI_API_KEY is not configured in .env")
            payload = {
                "model": model_name,
                "stream": True,
                "temperature": 0.1,
                "messages": [{"role": "system", "content": system_prompt}, *messages],
            }
            async with httpx.AsyncClient(timeout=120.0) as client:
                async with client.stream(
                    "POST",
                    f"{settings.openai_base_url.rstrip('/')}/chat/completions",
                    headers={"Authorization": f"Bearer {settings.openai_api_key}"},
                    json=payload,
                ) as resp:
                    resp.raise_for_status()
                    async for line in resp.aiter_lines():
                        if not line.startswith("data: "):
                            continue
                        raw = line[6:].strip()
                        if raw == "[DONE]":
                            break
                        data = json.loads(raw)
                        choices = data.get("choices") or []
                        if choices:
                            delta = choices[0].get("delta", {}).get("content", "")
                            if delta:
                                completion_chunks.append(delta)
                                yield delta
                        if data.get("usage"):
                            usage_out["prompt_tokens"] = data["usage"].get("prompt_tokens", prompt_tokens)
                            usage_out["completion_tokens"] = data["usage"].get("completion_tokens", 0)

        else:
            raise ValueError(f"Unsupported LLM_PROVIDER: {provider}")

    finally:
        elapsed_ms = int((time.perf_counter() - t0) * 1000)
        comp_tokens = usage_out.get("completion_tokens") or _approx_tokens("".join(completion_chunks))
        p_tokens = usage_out.get("prompt_tokens") or prompt_tokens
        usage_out.update(
            {
                "model_used": f"{provider}:{model_name}",
                "prompt_tokens": int(p_tokens),
                "completion_tokens": int(comp_tokens),
                "estimated_cost_usd": estimate_cost(provider, model_name, int(p_tokens), int(comp_tokens)),
                "llm_ms": elapsed_ms,
            }
        )


async def complete_text(system_prompt: str, user_prompt: str) -> Optional[str]:
    """Quick non-streaming helper for query translation/rewriting; returns None on error."""
    usage: dict = {}
    parts: list[str] = []
    try:
        async for tok in stream_chat_completion(
            system_prompt,
            [{"role": "user", "content": user_prompt}],
            usage,
        ):
            parts.append(tok)
        return "".join(parts).strip()
    except Exception:
        return None
