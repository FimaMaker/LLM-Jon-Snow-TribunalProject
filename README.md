# Tribunal: Case TRB-JS-001 (Jon Snow)

A multi-agent LLM system that stages a fictional moral and political trial.

**Question of the case:** Was Jon Snow justified in deliberately killing Daenerys Targaryen (HBO series *Game of Thrones*, up to Season 8, Episode 6), judged by what he knew at that moment?

Four advocates argue the case separately, then three judges, each built on the ideas of a different philosopher, deliver independent verdicts. The verdicts are **never merged** into one answer.

Author: Efim Karant. Coursework project on LLMs and vibe coding.

---

## 1. What the project does

The system follows the rules of the course asset pack ("Tribunal / Jon Snow Case Asset Pack"):

1. **Stage 1, advocates.** Each of the four advocates gets the same charge sheet and their own profile, and is run as a separate model call. They never see each other's answers.
   - Defense: **Jon Snow**, **Tyrion Lannister**
   - Prosecution: **Daenerys Targaryen**, **Grey Worm**
2. **Stage 2, judges.** Each of the three judges gets the charge sheet and all advocate arguments, and is run as a separate model call. A judge never sees another judge's ruling.
   - **Judge A, Duty and Right** (Kant-based)
   - **Judge B, Harm and Liberty** (Mill-based)
   - **Judge C, Power and Responsibility** (Arendt-based)
3. **Output.** The three verdicts are shown side by side and saved to files. The system does not produce a "combined" decision.

```
                charge sheet + evidence rules
                            |
      +------------+--------+--------+-------------+
      |            |                 |             |
     Jon        Tyrion          Daenerys       Grey Worm      (4 separate calls, in parallel)
      |            |                 |             |
      +------------+--------+--------+-------------+
                            |   all 4 arguments (order shuffled per judge)
            +---------------+---------------+
            |               |               |
         Judge A         Judge B         Judge C              (3 separate calls, in parallel)
          Kant            Mill           Arendt
            |               |               |
         verdict         verdict         verdict              (shown separately, never merged)
```

The judges do not pretend to be Kant, Mill or Arendt and make no claim about what those thinkers would have decided. Their profiles turn ideas from specific books into working rules.

### Evidence rules (applied to every agent)

- Only two sources of facts: the agreed facts in the charge sheet, and what happens in the HBO series.
- Not allowed: events from the novels, interviews with actors or writers, fan theories, modern criminal law.
- A guess about the future, or about what Jon could have done instead, must be labeled as a guess.

---

## 2. Project structure (where everything is)

```
.
├── app.py                     Web interface (Streamlit)
├── run.py                     Command-line runner (single trial or experiment)
├── list_models.py             Lists the models your API key can use
├── analyze.py                 Compares verdicts across many runs (agreement, baseline, order effect)
├── requirements.txt           Python dependencies
├── requirements-dev.txt       Dependencies plus pytest
├── .env.example               Template for your API key settings
├── .gitignore                 Keeps .env, caches and generated outputs out of git
├── README.md                  This file
├── CLAUDE.md                  Context and working rules for AI coding assistants
├── pytest.ini                 Test configuration
├── data/
│   ├── charge_sheet.md        The shared case: facts, open questions, allowed verdicts
│   ├── rules.md               Evidence and independence rules, included in every prompt
│   ├── advocates/             One profile per advocate (jon, tyrion, daenerys, grey_worm)
│   └── judges/                One profile per judge (kant, mill, arendt) + baseline
├── tribunal/
│   ├── core.py                Engine: prompts, validation, trials, reports, experiments
│   └── llm.py                 Model adapter: gemini / groq / ollama / openai / anthropic / mock
├── tests/
│   ├── test_core.py           Offline tests for the engine and the provider adapter
│   └── test_analyze.py        Offline tests for the experiment analysis
└── outputs/                   Generated reports (.md) and raw data (.json), not committed
```

The prompts live in plain text files under `data/`, so they can be edited without touching the code.

---

## 3. How it is built

### Structured output and automatic validation

Every agent must answer with one JSON object. The code validates it against the assignment's required formats:

| Role | Required fields | Automatic checks |
|---|---|---|
| Advocate | position, 3 arguments, strongest point against, doubt, closing | exactly 3 arguments; closing is 120 words or fewer |
| Judge | verdict, main principle, reasons, strongest objection and answer, doubt | verdict is exactly `JUSTIFIED` or `NOT JUSTIFIED`; at least 2 reasons |

If an answer breaks a rule, the model receives the error message and is asked to correct it (up to 2 retries).

### Reducing bias

- The order of the advocates' arguments is **shuffled separately for each judge**, so a verdict cannot simply depend on who came first.
- An optional **baseline judge** (no philosophical profile) can be added as a control, to see what the profiles actually change.

### Reliability

- Network errors and rate limits: the call is retried up to 5 times with a growing pause.
- Configuration errors (400, 401, 403, 404) stop immediately with a clear hint about what to check (key, provider, model name).
- Model names at providers change often. If the default Gemini model is not found, the program asks the API which models your key can see, picks a suitable Flash model and records it in the report.

### Supported providers

| Provider | Key variable | Notes |
|---|---|---|
| `gemini` (default) | `GEMINI_API_KEY` | Has a free tier, no card needed |
| `groq` | `GROQ_API_KEY` | Free tier available |
| `ollama` | none | Runs fully locally |
| `openai` | `OPENAI_API_KEY` | Paid |
| `anthropic` | `ANTHROPIC_API_KEY` | Paid |
| `mock` | none | Demo mode: fake answers, no API calls |

Everything except Anthropic goes through one OpenAI-compatible code path.

---

## 4. How to run it

**Requirements:** Python 3.10 or newer.

```bash
pip install -r requirements.txt
streamlit run app.py
```

In the browser sidebar choose a provider (for example `gemini`), paste your API key and press **Run the Tribunal**. Without a key, tick **Demo mode** to try the interface with fake answers.

To avoid pasting the key every time, copy `.env.example` to `.env` and fill in the key there. **Never commit `.env` to git.** The key typed in the web interface is kept only in memory and is not written to any file or report.

### Free Gemini key

1. Open https://aistudio.google.com/apikey and sign in with a Google account.
2. Click **Create API key** and copy it.
3. Use it as `GEMINI_API_KEY` or paste it in the sidebar.

Free tiers have request limits per minute and per day, which change over time. One trial uses 7 requests (4 advocates + 3 judges).

### Command line

```bash
python run.py                       # one trial, printed and saved to outputs/
python run.py --runs 10 --baseline  # experiment: 10 trials plus a baseline judge
python run.py --runs 5 --no-shuffle # keep advocate order fixed (to test order effects)
python run.py --mock                # test everything without an API key
python analyze.py                   # analyse saved runs: agreement, baseline judge, order effect
python list_models.py gemini        # show which models your key can use
```

### Outputs

- `outputs/trial_*.md`: readable report of one trial (advocates and the three judgments)
- `outputs/trial_*.json`: the same trial as raw data
- `outputs/experiment_*.md`: summary table of verdicts over many runs, and how often the judges agreed
- The web interface also offers download buttons for the report and the raw data.
- `python analyze.py` reads the saved `.json` files (from `outputs/` or `examples/`) and reports how often each judge says JUSTIFIED, how often the three profile judges agree, how close each profile judge is to the baseline judge, and whether the side of the first advocate shown to a judge affects the verdict. Add `--out analysis.md` to save the report.

### Tests

The test suite runs fully offline (no API key, no network):

```bash
pip install -r requirements-dev.txt
python -m pytest
```

It checks the JSON parser, the advocate and judge validators (3 arguments, 120-word limit, exact verdict values, at least 2 reasons), the retry on invalid model output, the isolation of judges (a judge prompt never contains another judge's ruling), the shuffling and reproducibility of advocate order, full mock trials with and without the baseline judge, the report and experiment summaries, the provider adapter (Gemini model fallback ranking, unknown provider, missing key), and the statistics in `analyze.py`.

`CLAUDE.md` documents the project context, commands and the rules that must not be broken, so that AI coding assistants can work in the repository consistently.

---

## 5. Example result

A real run with the model `gemini-3.5-flash` (18 December 2026, shuffle on, no baseline judge):

| Judge | Verdict | Core idea |
|---|---|---|
| A, Duty and Right (Kant-based) | NOT JUSTIFIED | A private person may not take public authority and kill an unarmed person on personal predictions |
| B, Harm and Liberty (Mill-based) | JUSTIFIED | Force is justified to prevent imminent catastrophic harm when institutions have collapsed |
| C, Power and Responsibility (Arendt-based) | JUSTIFIED | Violence can be a rare last measure once a ruler has destroyed the shared political space |

The judges agreed on the facts and disagreed on **principles**: Judge A weighs the rule and lawful authority, Judges B and C weigh consequences and the collapse of institutions. All four advocates, and both "justified" judges, named the same open question: whether public non-violent steps (for example Jon openly asserting his own claim to the throne) could have restrained Daenerys. The "justified" verdicts rest on the unproven assumption that they would not have worked.

The full texts are in `tribunal_report.md` and `tribunal_result.json`, and the written analysis is in `Tribunal_Coursework_Report.docx`.

---

## 6. Limitations

- **One run is not a statistic.** Language models are non-deterministic. Use `--runs` to measure how stable the verdicts are.
- **One model plays all seven roles**, so the roles may share the same habits and be less independent than real people.
- **Not the real philosophers.** The judges apply ideas from the profiles to a fictional case. Their verdicts say nothing about what Kant, Mill or Arendt would actually have decided.
- **Fiction only.** The system is a course exercise about a TV-series case, not legal or moral advice.

---

## 7. Development process

The project was developed in a vibe-coding workflow with AI assistance (Claude): the assignment pack was turned into prompt files, the engine and interface were generated and tested step by step (first in the offline `mock` mode, then with a real provider), and problems found along the way were fixed iteratively. Examples are the provider and model-name errors (404), which led to the clearer error messages and the automatic Gemini model fallback described above.

---

## 8. Troubleshooting

- **404 error:** the model name does not exist for your key. Run `python list_models.py <provider>`, then type one of the listed names into the **Model** field. For `gemini`, leave the field empty to use the automatic fallback.
- **401 error:** the API key is wrong. Copy it again without spaces.
- **Key and provider must match.** A Groq key does not work for Gemini, and the other way around.
- **429 or slow runs:** you hit a rate limit. The program waits and retries on its own; on free tiers a full trial can take one to three minutes.
- **Demo mode is on:** if you see answers starting with `[DEMO]`, untick **Demo mode** in the sidebar.

---

## Sources

- Course material: *Tribunal / Jon Snow Case Asset Pack* (charge sheet, advocate profiles, judge profiles), based on the HBO series *Game of Thrones*, Season 8, Episodes 5 and 6.
- Judge profiles are built on works by Immanuel Kant, John Stuart Mill and Hannah Arendt, as summarized in the asset pack.
