# CLAUDE.md

Context for AI coding assistants (Claude Code and similar) working in this repository.

## What this project is

**Tribunal (Case TRB-JS-001)**: a multi-agent LLM system that stages a fictional trial. Question: was Jon Snow justified in killing Daenerys Targaryen (HBO series, up to S8E6)? Four advocates argue separately, then three judges (Kant-, Mill- and Arendt-based) deliver independent verdicts. Course coursework on LLMs and vibe coding. Author: Efim Karant.

## Commands

```bash
pip install -r requirements-dev.txt   # runtime + pytest
streamlit run app.py                  # web interface
python run.py --mock                  # one trial, no API key needed
python run.py --runs 10 --baseline    # experiment with a profile-less control judge
python -m pytest                      # run the test suite (offline, no API key)
python list_models.py gemini          # list models the configured key can use
python analyze.py                     # compare verdicts across saved runs (outputs/, examples/)
```

## Layout

- `tribunal/core.py`: prompts, JSON validation, `run_trial`, reports, experiments.
- `tribunal/llm.py`: single `call_llm()` adapter for gemini / groq / ollama / openai / anthropic / mock.
- `data/`: the case and all prompts as plain text (`charge_sheet.md`, `rules.md`, `advocates/*.md`, `judges/*.md`).
- `app.py`: Streamlit UI. `run.py`: CLI. `analyze.py`: statistics over saved runs. `tests/`: pytest suite.
- `outputs/`: generated reports; not committed.

## Rules that must not be broken

1. **Judges are isolated.** A judge prompt contains the charge sheet and the advocates' arguments only, never another judge's ruling.
2. **Verdicts are never merged.** Show and save three separate rulings. Do not add a "combined" verdict.
3. **Advocates run separately** with the same charge sheet and never see each other's output.
4. **Evidence rules** in `data/rules.md` apply to everyone: only the charge sheet and the TV series; no novels, interviews, fan theories or modern criminal law.
5. **Output formats are enforced by code** (`validate_advocate`, `validate_judge`): exactly 3 arguments, closing of at most 120 words, verdict exactly `JUSTIFIED` or `NOT JUSTIFIED`, at least 2 reasons. If you change a format in a prompt, change the validator and its tests too.
6. Judges apply principles; they must not pretend to be Kant, Mill or Arendt.

## Conventions

- **Language:** all code, comments, prompts, docs and generated output are in English only.
- Prompts live in `data/*.md`, not in Python strings (the only inline prompt text is the JSON output format in `core.py`).
- New model providers go into `PRESETS` in `llm.py` (OpenAI-compatible providers need only a preset entry).
- Provider settings come from environment variables or `.env`. **Never commit `.env` or API keys**; never write keys into reports.
- Keep new tests offline: use `PROVIDER=mock` or monkeypatch `tribunal.core.call_llm`.
- Commit messages say what changed and why, for example `Add retry test for invalid judge JSON`, not `fix`.

## Known limits

One model plays all seven roles; results are stochastic, so use `--runs` for any claim about stability. Free API tiers have rate limits, which is why `llm.py` retries with growing pauses and fails fast on 400/401/403/404.
