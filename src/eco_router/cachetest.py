"""Measure prompt-cache behaviour of an endpoint: N calls sharing one long prefix."""
import json
import urllib.error
import urllib.request

FILLER = "The quick brown fox jumps over the lazy dog. "


def prefix(tokens: int) -> str:
    return (FILLER * (tokens * 4 // len(FILLER) + 1))[: tokens * 4]


def parse_usage(usage: dict) -> dict:
    """Normalise Anthropic, OpenAI and DeepSeek usage shapes to input/cache_read/cache_write/output."""
    out = usage.get("output_tokens", usage.get("completion_tokens", 0))
    if "cache_read_input_tokens" in usage or "input_tokens" in usage:      # Anthropic: input excludes hits
        return {"input_tokens": usage.get("input_tokens", 0), "cache_read": usage.get("cache_read_input_tokens", 0),
                "cache_write": usage.get("cache_creation_input_tokens", 0), "output_tokens": out}
    if "prompt_cache_hit_tokens" in usage:                                  # DeepSeek native
        return {"input_tokens": usage.get("prompt_cache_miss_tokens", 0), "cache_read": usage["prompt_cache_hit_tokens"],
                "cache_write": 0, "output_tokens": out}
    cached = (usage.get("prompt_tokens_details") or {}).get("cached_tokens", 0)  # OpenAI
    return {"input_tokens": usage.get("prompt_tokens", 0) - cached, "cache_read": cached,
            "cache_write": 0, "output_tokens": out}


def _request(base_url, model, api, key, headers, text, messages):
    base = base_url.rstrip("/")
    if api == "anthropic":
        url = f"{base}/v1/messages"
        body = {"model": model, "max_tokens": 16,
                "system": [{"type": "text", "text": text, "cache_control": {"type": "ephemeral"}}],
                "messages": messages}
        h = {"x-api-key": key, "anthropic-version": "2023-06-01"}
    else:
        url = f"{base}/chat/completions" if base.endswith("/v1") else f"{base}/v1/chat/completions"
        body = {"model": model, "max_tokens": 16,
                "messages": [{"role": "system", "content": text}, *messages]}
        h = {}
    h.update({"Authorization": f"Bearer {key}", "Content-Type": "application/json", **headers})
    return urllib.request.Request(url, json.dumps(body).encode(), h, method="POST")


def run(base_url, model, api="anthropic", calls=4, prefix_tokens=2000, min_hit_rate=0.8,
        key="sk-eco-local", headers=None, price=None, pattern="fixed") -> dict:
    """pattern fixed: same prefix, new short question each call. growing: one conversation that gets longer
    (what a Claude Code session looks like): each request must extend the previous one byte for byte."""
    text, results, convo = prefix(prefix_tokens), [], []
    for i in range(calls):
        user = {"role": "user", "content": f"Reply with OK. (turn {i:03d})"}
        messages = [*convo, user] if pattern == "growing" else [user]
        req = _request(base_url, model, api, key, headers or {}, text, messages)
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                data = json.load(r)
        except urllib.error.HTTPError as e:
            raise RuntimeError(f"{req.full_url}: HTTP {e.code} {e.read()[:300].decode(errors='replace')}")
        except OSError as e:
            raise RuntimeError(f"cannot reach {req.full_url}: {e}")
        results.append(parse_usage(data.get("usage", {})))
        convo = [*messages, {"role": "assistant", "content": "OK"}]
    later = results[1:]
    denom = sum(c["cache_read"] + c["input_tokens"] + c["cache_write"] for c in later)
    rate = sum(c["cache_read"] for c in later) / denom if denom else 0.0
    rep = {"model": model, "api": api, "pattern": pattern, "calls": results, "hit_rate": rate,
           "min_hit_rate": min_hit_rate, "passed": rate >= min_hit_rate}
    if price:
        pin, pout, phit, pwrite = price
        rep["cost_usd"] = sum(c["input_tokens"] * pin + c["output_tokens"] * pout + c["cache_read"] * phit
                              + c["cache_write"] * pwrite for c in results) / 1e6
    return rep
