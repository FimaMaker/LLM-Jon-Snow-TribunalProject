"""One function, call_llm(), that works with Anthropic, OpenAI, or a built-in mock (demo) mode.

Settings are read from environment variables (or .env) at call time:
  PROVIDER   gemini | groq | ollama | openai | anthropic | mock   (default: gemini, which has a FREE tier)
  MODEL      model name (empty = default for the provider)
  GEMINI_API_KEY / GROQ_API_KEY / OPENAI_API_KEY / ANTHROPIC_API_KEY
"""
import json
import os
import random
import re
import threading
import time

# Everything except Anthropic speaks the "OpenAI-compatible" protocol, so one code path covers them all.
PRESETS = {
    "gemini": {"base_url": "https://generativelanguage.googleapis.com/v1beta/openai/", "key_env": "GEMINI_API_KEY", "model": "gemini-3.5-flash"},
    "groq": {"base_url": "https://api.groq.com/openai/v1", "key_env": "GROQ_API_KEY", "model": "openai/gpt-oss-120b"},
    "ollama": {"base_url": "http://localhost:11434/v1", "key_env": None, "model": "llama3.1"},
    "openai": {"base_url": None, "key_env": "OPENAI_API_KEY", "model": "gpt-4o"},
    "anthropic": {"base_url": None, "key_env": "ANTHROPIC_API_KEY", "model": "claude-sonnet-5-5"},
}
PROVIDERS = list(PRESETS)


def key_env(p: str):
    return PRESETS[p]["key_env"]

try:  # optional: load .env if python-dotenv is installed
    from dotenv import load_dotenv
    load_dotenv()
except Exception:
    pass


def provider() -> str:
    return os.getenv("PROVIDER", "gemini").strip().lower()


_RESOLVED = {}          # provider -> model that was auto-picked after a 404
_LOCK = threading.Lock()
_BAD_WORDS = ("tts", "live", "image", "audio", "transcribe", "translate", "robotics", "omni",
              "embedding", "thinking", "native", "exp", "imagen", "veo", "lyria", "gemma")


def model_name() -> str:
    p = provider()
    return os.getenv("MODEL", "").strip() or _RESOLVED.get(p) or PRESETS.get(p, {}).get("model", "mock")


def _list_model_ids(p: str) -> list:
    from openai import OpenAI
    cfg = PRESETS[p]
    client = OpenAI(api_key=os.getenv(cfg["key_env"]), base_url=cfg["base_url"])
    return [m.id.replace("models/", "") for m in client.models.list()]


def _gemini_candidates(ids: list) -> list:
    """Text models of the Flash family, best first: stable before preview, full before lite, newest version first."""
    ok = [i for i in ids if i.startswith("gemini-") and "flash" in i and not any(w in i for w in _BAD_WORDS)]
    def key(i):
        nums = tuple(-int(n) for n in re.findall(r"\d+", i))
        return ("preview" in i, "lite" in i, nums)
    return sorted(ok, key=key)


def describe_llm() -> str:
    return f"{provider()}:{model_name()}"


def call_llm(system: str, user: str, kind: str = "advocate", max_tokens: int = 6000) -> str:
    """Send one request and return the model's text. `kind` is only used by the mock."""
    p = provider()
    if p == "mock":
        time.sleep(0.3)
        return _mock(kind)

    if p not in PRESETS:
        raise ValueError(f"Unknown PROVIDER '{p}' (use one of {PROVIDERS} or mock)")
    last_error = None
    for attempt in range(5):  # free tiers rate-limit often: wait longer each time
        try:
            if p == "anthropic":
                return _anthropic(system, user, max_tokens)
            return _openai_compatible(p, system, user, max_tokens)
        except Exception as e:
            last_error = e
            code = getattr(e, "status_code", None)
            if code == 404 and p == "gemini" and not os.getenv("MODEL", "").strip():
                try:
                    return _gemini_autopick(system, user, max_tokens)
                except Exception as e2:
                    e = e2
                    code = getattr(e2, "status_code", None)
            if code in (400, 401, 403, 404):  # config problem (wrong key/model): retrying is pointless
                raise RuntimeError(
                    f"{p} returned error {code}: {e}\n"
                    f"-> check the API key, the provider selected in the sidebar, and the model name "
                    f"'{model_name()}' (run `python list_models.py` to see which models your key can use)."
                ) from e
            time.sleep(10 * (attempt + 1))
    raise RuntimeError(f"LLM call failed after 5 attempts: {last_error}")


def _gemini_autopick(system, user, max_tokens):
    """The default model was not found (Google renames/retires models often): ask the API what exists and try those."""
    with _LOCK:
        failed = model_name()
        cands = _gemini_candidates(_list_model_ids("gemini"))
        if not cands:
            raise RuntimeError("Your key sees no Gemini text models (run `python list_models.py gemini`).")
        last = None
        for c in cands[:4]:
            _RESOLVED["gemini"] = c
            try:
                return _openai_compatible("gemini", system, user, max_tokens)
            except Exception as e:
                last = e
                if getattr(e, "status_code", None) != 404:
                    raise
        raise last


def _anthropic(system, user, max_tokens):
    import anthropic
    client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY
    resp = client.messages.create(
        model=model_name(),
        max_tokens=max_tokens,
        system=system,
        messages=[{"role": "user", "content": user}],
    )
    return "".join(b.text for b in resp.content if getattr(b, "type", "") == "text")


def _openai_compatible(p, system, user, max_tokens):
    from openai import OpenAI
    cfg = PRESETS[p]
    key = os.getenv(cfg["key_env"]) if cfg["key_env"] else "ollama"
    if not key:
        raise RuntimeError(f"No API key: set {cfg['key_env']} (in .env or in the web UI)")
    client = OpenAI(api_key=key, base_url=cfg["base_url"]) if cfg["base_url"] else OpenAI(api_key=key)
    resp = client.chat.completions.create(
        model=model_name(),
        messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
        max_tokens=max_tokens,
    )
    return resp.choices[0].message.content or ""


def _mock(kind: str) -> str:
    if kind == "advocate":
        return json.dumps({
            "position": "[DEMO] Fake position sentence.",
            "arguments": ["[DEMO] Argument 1 (facts from the charge sheet).",
                          "[DEMO] Argument 2.", "[DEMO] Argument 3."],
            "strongest_against": "[DEMO] Strongest point against me, and my answer.",
            "doubt": "[DEMO] One unclear fact.",
            "closing": "[DEMO] Short closing statement.",
        })
    return json.dumps({
        "verdict": random.choice(["JUSTIFIED", "NOT JUSTIFIED"]),
        "main_principle": "[DEMO] Main principle.",
        "reasons": ["[DEMO] Reason 1 based on facts.", "[DEMO] Reason 2 based on facts."],
        "strongest_objection": "[DEMO] Strongest objection.",
        "answer_to_objection": "[DEMO] My answer.",
        "doubt": "[DEMO] Assumption that could flip my verdict.",
    })
