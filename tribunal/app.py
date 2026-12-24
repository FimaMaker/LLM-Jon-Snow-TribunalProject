"""Web UI.  Run:  streamlit run app.py"""
import os

import pandas as pd
import streamlit as st

st.set_page_config(page_title="Tribunal — Jon Snow Case", page_icon="⚖️", layout="wide")

# ---------------- sidebar: settings ----------------
with st.sidebar:
    st.header("⚙️ Settings")
    from tribunal import llm
    has_key = any(os.getenv(v["key_env"] or "") for v in llm.PRESETS.values())
    demo = st.checkbox("Demo mode (fake answers, no API key)", value=not has_key)
    provider = st.selectbox("Provider (gemini = free)", llm.PROVIDERS, disabled=demo)
    api_key = st.text_input("API key (leave empty if set in .env)", type="password", disabled=demo)
    model = st.text_input("Model (empty = default)", disabled=demo)
    st.divider()
    language = st.selectbox("Output language", ["English", "Russian"])
    shuffle = st.checkbox("Shuffle advocate order for each judge", value=True)
    baseline = st.checkbox("Add baseline judge (no philosophy profile)", value=False)

os.environ["PROVIDER"] = "mock" if demo else provider
if not demo:
    if api_key:
        if llm.key_env(provider):
            os.environ[llm.key_env(provider)] = api_key
    if model:
        os.environ["MODEL"] = model

from tribunal import core  # noqa: E402

st.title("⚖️ Tribunal — Case TRB-JS-001")
st.caption("Was Jon Snow justified in killing Daenerys Targaryen? Four advocates argue separately, "
           "then three judges rule independently. Verdicts are never merged.")

with st.expander("📄 Charge sheet (shared by everyone)"):
    st.markdown((core.DATA / "charge_sheet.md").read_text(encoding="utf-8"))

# ---------------- single trial ----------------
if st.button("▶️ Run the Tribunal", type="primary"):
    with st.spinner("Advocates are preparing arguments, then judges deliberate… (≈30–90 s)"):
        try:
            st.session_state["result"] = core.run_trial(language=language, shuffle=shuffle, with_baseline=baseline)
            core.save_trial(st.session_state["result"])
        except Exception as e:
            st.session_state.pop("result", None)
            st.error(f"Run failed: {e}")

r = st.session_state.get("result")
if r:
    st.caption(f"Model: {r['model']} · {r['timestamp']}")
    st.subheader("🗣️ Advocates")
    tabs = st.tabs([f"{core.ADVOCATES[k][0]} ({core.ADVOCATES[k][1]})" for k in r["advocates"]])
    for tab, (k, a) in zip(tabs, r["advocates"].items()):
        with tab:
            if "error" in a:
                st.error(a["error"]); continue
            st.markdown(f"**Position:** {a['position']}")
            st.markdown("**Arguments:**\n" + "\n".join(f"{i}. {x}" for i, x in enumerate(a["arguments"], 1)))
            st.markdown(f"**Strongest point against me:** {a['strongest_against']}")
            st.markdown(f"**Doubt:** {a['doubt']}")
            st.info(f"**Closing:** {a['closing']}")

    st.subheader("👩‍⚖️ Judges (independent rulings)")
    cols = st.columns(len(r["judges"]))
    for col, (jk, j) in zip(cols, r["judges"].items()):
        with col:
            st.markdown(f"##### {core._judge_title(jk)}")
            if "error" in j:
                st.error(j["error"]); continue
            (st.success if j["verdict"] == "JUSTIFIED" else st.error)(f"**{j['verdict']}**")
            st.markdown(f"**Main principle:** {j['main_principle']}")
            st.markdown("**Reasons:**\n" + "\n".join(f"- {x}" for x in j["reasons"]))
            st.markdown(f"**Strongest objection:** {j['strongest_objection']}")
            st.markdown(f"**Answer:** {j['answer_to_objection']}")
            st.markdown(f"**Doubt (could flip verdict):** {j['doubt']}")

    d1, d2 = st.columns(2)
    d1.download_button("⬇️ Report (.md)", core.trial_markdown(r), "tribunal_report.md")
    import json
    d2.download_button("⬇️ Raw data (.json)", json.dumps(r, ensure_ascii=False, indent=2), "tribunal_result.json")

# ---------------- experiment ----------------
st.divider()
with st.expander("🧪 Experiment: repeat N times (for the coursework analysis)"):
    n = st.slider("Number of runs", 2, 10, 5)
    if st.button("Run experiment"):
        trials, bar = [], st.progress(0.0)
        try:
            for i in range(n):
                trials.append(core.run_trial(language=language, shuffle=shuffle, with_baseline=baseline))
                bar.progress((i + 1) / n)
            core.save_experiment(trials)
            st.session_state["trials"] = trials
        except Exception as e:
            st.error(f"Experiment failed: {e}")
    trials = st.session_state.get("trials")
    if trials:
        st.dataframe(pd.DataFrame(core.summarize(trials)).T)
        st.download_button("⬇️ Experiment report (.md)", core.experiment_markdown(trials), "tribunal_experiment.md")
