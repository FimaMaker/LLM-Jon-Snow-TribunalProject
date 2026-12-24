"""Show which models your API key can use.   python list_models.py [gemini|groq|openai|ollama]"""
import os
import sys

from tribunal import llm

p = sys.argv[1] if len(sys.argv) > 1 else llm.provider()
cfg = llm.PRESETS[p]
key = os.getenv(cfg["key_env"]) if cfg["key_env"] else "ollama"
if not key:
    sys.exit(f"Set {cfg['key_env']} in .env first (or: set it in the terminal).")
from openai import OpenAI
client = OpenAI(api_key=key, base_url=cfg["base_url"]) if cfg["base_url"] else OpenAI(api_key=key)
for m in sorted(x.id for x in client.models.list()):
    print(m)
print("\nPut one of these names into MODEL=... in .env (or the Model field in the web UI).")
