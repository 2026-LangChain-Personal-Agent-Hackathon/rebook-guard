"""Token and cost telemetry for LangChain / Gemini Deep Agents runs."""

from __future__ import annotations

from typing import Any

# Conservative reference pricing per 1M tokens (USD) for Gemini models.
# Actual billing depends on the user's API tier; these figures provide transparent estimates.
MODEL_PRICING_USD_PER_1M: dict[str, tuple[float, float]] = {
    "gemini-3.5-flash-lite": (0.10, 0.40),
    "gemini-3.1-flash-lite": (0.10, 0.40),
    "gemini-2.5-flash-lite": (0.10, 0.40),
    "gemini-2.5-flash": (0.15, 0.60),
    "gemini-3.5-flash": (0.15, 0.60),
    "gemini-4-hydrogen": (0.25, 1.50),
}
DEFAULT_PRICING = (0.10, 0.40)
USD_TO_KRW = 1400.0


def _pricing_for(model: str) -> tuple[float, float]:
    key = (model or "").lower()
    for prefix, rates in MODEL_PRICING_USD_PER_1M.items():
        if prefix in key:
            return rates
    return DEFAULT_PRICING


def extract_usage(messages: list[Any], model: str = "gemini-3.5-flash-lite") -> dict[str, Any]:
    """Extract cumulative token usage and estimated cost from LangChain messages."""
    input_tokens = 0
    output_tokens = 0
    total_tokens = 0
    llm_calls = 0

    for msg in messages or []:
        meta = getattr(msg, "usage_metadata", None)
        if not meta and isinstance(msg, dict):
            meta = msg.get("usage_metadata")
        if not meta:
            resp_meta = getattr(msg, "response_metadata", None)
            if isinstance(resp_meta, dict):
                meta = resp_meta.get("usage_metadata") or resp_meta.get("token_usage")
        if isinstance(meta, dict):
            inp = int(meta.get("input_tokens") or meta.get("prompt_token_count") or 0)
            out = int(meta.get("output_tokens") or meta.get("candidates_token_count") or 0)
            tot = int(meta.get("total_tokens") or meta.get("total_token_count") or (inp + out))
            if inp or out or tot:
                input_tokens += inp
                output_tokens += out
                total_tokens += tot
                llm_calls += 1

    in_rate, out_rate = _pricing_for(model)
    estimated_usd = round((input_tokens * in_rate + output_tokens * out_rate) / 1_000_000, 6)
    estimated_krw = round(estimated_usd * USD_TO_KRW, 2)
    return {
        "model": model,
        "llmCalls": llm_calls,
        "inputTokens": input_tokens,
        "outputTokens": output_tokens,
        "totalTokens": total_tokens,
        "estimatedUsd": estimated_usd,
        "estimatedKrw": estimated_krw,
    }


def summarize_history_usage(history: list[dict[str, Any]]) -> dict[str, Any]:
    """Aggregate token usage across recorded decisions and agent actions."""
    runs = 0
    zero_token_filtered = 0
    llm_calls = 0
    input_tokens = 0
    output_tokens = 0
    total_tokens = 0
    estimated_usd = 0.0
    estimated_krw = 0.0
    models: set[str] = set()

    for entry in history or []:
        usage = entry.get("usage")
        if isinstance(usage, dict) and (usage.get("totalTokens") or usage.get("llmCalls")):
            runs += 1
            llm_calls += int(usage.get("llmCalls") or 0)
            input_tokens += int(usage.get("inputTokens") or 0)
            output_tokens += int(usage.get("outputTokens") or 0)
            total_tokens += int(usage.get("totalTokens") or 0)
            estimated_usd += float(usage.get("estimatedUsd") or 0.0)
            estimated_krw += float(usage.get("estimatedKrw") or 0.0)
            if usage.get("model"):
                models.add(str(usage["model"]))
        elif entry.get("action") in {"SILENCE", "HOLD"} and entry.get("engine") == "local":
            zero_token_filtered += 1

    return {
        "liveRuns": runs,
        "zeroTokenFiltered": zero_token_filtered,
        "llmCalls": llm_calls,
        "inputTokens": input_tokens,
        "outputTokens": output_tokens,
        "totalTokens": total_tokens,
        "estimatedUsd": round(estimated_usd, 6),
        "estimatedKrw": round(estimated_krw, 2),
        "avgTokensPerRun": round(total_tokens / runs) if runs else 0,
        "avgKrwPerRun": round(estimated_krw / runs, 2) if runs else 0.0,
        "models": sorted(models),
    }
