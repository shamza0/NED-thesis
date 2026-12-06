"""Streamlit UI — thin layer over core.pipeline (text) and speech.transcribe (voice)."""
import hashlib
import time
import streamlit as st
from core import config
from core.pipeline import ask, PipelineResult
from core.sql_guard import guard, GuardError
from core.db import execute_query, QueryError, QueryTimeoutError
from core.charts import build_chart_ex, build_chart_as, available_kinds
from core.llm import prewarm
from speech import transcribe, SpeechUnavailable
from speech.transcriber import STT_MODELS, DEFAULT_MODEL

st.set_page_config(page_title="VizQuery", page_icon="📊", layout="wide")

EXAMPLE_QUESTIONS = [
    "Show monthly revenue for the last 6 months",
    "Top 5 restaurants by number of orders",
    "Split of payment methods",
    "Average delivery time by zone for delivered orders",
    "How many orders were placed in total?",
    "Which cuisine type has the highest average rating?",
]
MORE_QUESTIONS = [
    "How many orders were cancelled?",
    "Top 10 customers by total spending",
    "Average order value by payment method",
    "Number of orders per day of the week",
    "Which delivery zone has the most orders?",
    "Average food rating by cuisine type",
    "Number of riders by vehicle type",
]
KIND_LABELS = {"stat": "🔢 Number", "bar": "📊 Bar", "line": "📈 Line", "pie": "🥧 Pie",
               "scatter": "⚬ Scatter", "table": "🗂 Table"}


@st.cache_data(show_spinner=False)
def schema_overview() -> dict:
    tables = execute_query("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")["name"].tolist()
    out = {}
    for t in tables:
        cols = execute_query(f"PRAGMA table_info({t})")["name"].tolist()
        out[t] = (cols, int(execute_query(f"SELECT COUNT(*) AS n FROM {t}")["n"].iloc[0]))
    return out


def render_basic(r: PipelineResult, key: str):
    """Compact rendering (used inside the model-comparison columns)."""
    if r.fig:
        st.plotly_chart(r.fig, width="stretch", key=f"chart_{key}")
    elif not r.df.empty:
        st.dataframe(r.df, width="stretch")
    else:
        st.info("No data matched your query.")
    with st.expander("SQL"):
        st.code(r.sql, language="sql")


def _rerun_sql(idx: int):
    """Callback: run the user-edited SQL (through the same read-only guard) and add it to the chat."""
    hist = st.session_state["history"]
    r: PipelineResult = hist[idx]["result"]
    try:
        safe = guard(st.session_state.get(f"sql_{idx}", r.sql))
        t0 = time.perf_counter()
        df = execute_query(safe)
        lat = time.perf_counter() - t0
    except GuardError as e:
        st.session_state["flash"] = f"Blocked by the SQL guard: {e}"
        return
    except (QueryError, QueryTimeoutError) as e:
        st.session_state["flash"] = f"The SQL failed: {e}"
        return
    fig, kind, over = build_chart_ex(df, r.plan)
    new = PipelineResult(plan=r.plan, sql=safe, df=df, fig=fig, llm_latency=0.0, sql_latency=lat,
                         retried=False, chart_kind=kind, hint_overridden=over)
    hist.append({"role": "user", "content": "✏️ Re-ran edited SQL"})
    hist.append({"role": "assistant", "result": new})


def render_result(r: PipelineResult, idx: int, stt_latency: float | None = None):
    tab_chart, tab_data, tab_sql = st.tabs(["📈 Chart", "🗂 Data", "🧾 SQL & details"])

    with tab_chart:
        kinds = available_kinds(r.df)
        if len(kinds) > 1:
            default = kinds.index(r.chart_kind) if r.chart_kind in kinds else len(kinds) - 1
            chosen = st.radio("Chart type", kinds, index=default, horizontal=True, key=f"kind_{idx}",
                              format_func=lambda k: KIND_LABELS.get(k, k), label_visibility="collapsed")
        else:
            chosen = kinds[0]
        fig = r.fig if chosen == r.chart_kind else build_chart_as(r.df, chosen, r.plan.title)
        if fig is not None:
            st.plotly_chart(fig, width="stretch", key=f"chart_{idx}")
        elif not r.df.empty:
            st.dataframe(r.df, width="stretch")
        else:
            st.info("No data matched your query.")

    with tab_data:
        st.caption(f"{len(r.df)} row(s)")
        st.dataframe(r.df, width="stretch")
        if not r.df.empty:
            st.download_button("⬇️ Download CSV", r.df.to_csv(index=False).encode("utf-8"),
                               file_name="vizquery_result.csv", mime="text/csv", key=f"dl_{idx}")

    with tab_sql:
        st.text_area("SQL — edit it and run again (read-only, safety-checked)", value=r.sql, key=f"sql_{idx}", height=130)
        st.button("▶ Run edited SQL", key=f"run_{idx}", on_click=_rerun_sql, args=(idx,))
        st.markdown(f"**Reasoning:** {r.plan.reasoning}")
        total = r.llm_latency + r.sql_latency + (stt_latency or 0)
        parts = (f"Speech→text {stt_latency:.2f}s · " if stt_latency else "") + \
                f"LLM {r.llm_latency:.2f}s · SQL {r.sql_latency:.3f}s · Total {total:.2f}s"
        st.markdown(f"**Latency:** {parts}" + (" _(retried)_" if r.retried else ""))
        st.markdown(f"**Chart:** {r.chart_kind}" + (" _(rules overrode the model's hint)_" if r.hint_overridden else ""))


# --- Sidebar ---
with st.sidebar:
    st.header("⚙️ Settings")
    compare = st.toggle("🆚 Compare all models", value=False,
                        help="Runs each question on every model, one after another, and shows them side by side.")
    model = st.selectbox("Model", config.ALL_MODELS, index=0, disabled=compare)
    st.markdown("---")
    voice_on = st.toggle("🎤 Voice input", value=True)
    if voice_on:
        stt_model = st.selectbox("Speech model", STT_MODELS, index=STT_MODELS.index(DEFAULT_MODEL),
                                 help="Bigger = more accurate, slower. Runs fully offline.")
        auto_run = st.checkbox("Run query right after transcription", value=True)
    st.markdown("---")
    st.subheader("Example questions")
    for q in EXAMPLE_QUESTIONS:
        if st.button(q, width="stretch"):
            st.session_state["prefill"] = q
    with st.expander("📚 What data is available?"):
        try:
            for t, (cols, n) in schema_overview().items():
                st.markdown(f"**{t}** · {n:,} rows")
                st.caption(", ".join(cols))
        except Exception as e:
            st.caption(f"Could not read the database: {e}")
    st.markdown("---")
    if st.button("🗑 Clear conversation", width="stretch"):
        st.session_state["history"] = []
        st.session_state.pop("transcript", None)
        st.rerun()

# --- Pre-warm model once per session ---
if "warmed" not in st.session_state:
    with st.spinner(f"Loading {model} into memory…"):
        prewarm(model)
    st.session_state["warmed"] = True

st.title("📊 VizQuery")
st.caption("Ask a question about the Karachi food delivery platform — by typing or speaking — and get a chart. "
           "Everything runs locally.")

if "flash" in st.session_state:
    st.warning(st.session_state.pop("flash"))

# --- Chat history ---
st.session_state.setdefault("history", [])
history = st.session_state["history"]
for i, entry in enumerate(history):
    with st.chat_message(entry["role"]):
        if entry["role"] == "user":
            st.write(entry["content"])
        elif "compare" in entry:
            cols = st.columns(len(entry["compare"]))
            for col, (m, res) in zip(cols, entry["compare"].items()):
                with col:
                    st.subheader(m)
                    if isinstance(res, str):
                        st.error(res)
                    else:
                        st.caption(f"{res.llm_latency + res.sql_latency:.1f}s")
                        render_basic(res, key=f"{i}_{m}")
        else:
            render_result(entry["result"], i, entry.get("stt_latency"))

# --- Suggested follow-ups (after the latest answer) ---
if history and history[-1]["role"] == "assistant":
    asked = {h["content"].removeprefix("🎤 ").strip().lower() for h in history if h["role"] == "user"}
    ideas = [q for q in EXAMPLE_QUESTIONS + MORE_QUESTIONS if q.lower() not in asked][:3]
    if ideas:
        st.caption("💡 Try next:")
        for col, q in zip(st.columns(len(ideas)), ideas):
            if col.button(q, key=f"idea_{len(history)}_{q}", width="stretch"):
                st.session_state["prefill"] = q

# --- Voice input ---
question, stt_latency = None, None
if voice_on:
    audio = st.audio_input("🎤 Click the microphone, ask your question, then click stop")
    if audio is not None:
        data = audio.getvalue()
        digest = hashlib.sha1(data).hexdigest()
        if st.session_state.get("last_audio") != digest:        # new recording only
            st.session_state["last_audio"] = digest
            try:
                with st.spinner("Transcribing locally…"):
                    tr = transcribe(data, model_size=stt_model)
                st.session_state["transcript"] = tr.text
                st.session_state["stt_latency"] = tr.latency
                st.session_state["transcript_box"] = tr.text
                if auto_run and tr.text:
                    question, stt_latency = tr.text, tr.latency
                    st.session_state.pop("transcript", None)
            except SpeechUnavailable as e:
                st.error(str(e))
            except Exception as e:
                st.error(f"Could not transcribe the recording: {e}")
    if st.session_state.get("transcript") is not None and not question:
        st.caption(f"Heard (speech→text {st.session_state.get('stt_latency', 0):.1f}s) — edit if needed:")
        edited = st.text_input("Transcript", key="transcript_box", label_visibility="collapsed")
        if st.button("Run this query", type="primary") and edited.strip():
            question, stt_latency = edited.strip(), st.session_state.get("stt_latency")
            st.session_state.pop("transcript", None)

# --- Text input ---
prefill = st.session_state.pop("prefill", "")
typed = st.chat_input("…or type a question about your data")
used_voice = question is not None
if not question:
    question = typed or prefill or None
    if question:
        stt_latency = None

if question:
    label = f"🎤 {question}" if used_voice else question
    history.append({"role": "user", "content": label})
    with st.chat_message("user"):
        st.write(label)

    ok = False
    with st.chat_message("assistant"):
        if compare:
            results = {}
            with st.spinner(f"Running {len(config.ALL_MODELS)} models one after another — this can take a while…"):
                for m in config.ALL_MODELS:
                    try:
                        results[m] = ask(question, model=m)
                    except GuardError as e:
                        results[m] = f"Unsafe/invalid query blocked: {e}"
                    except (QueryError, QueryTimeoutError) as e:
                        results[m] = f"SQL failed after retry: {e}"
                    except Exception as e:   # e.g. model not pulled in Ollama
                        results[m] = f"{type(e).__name__}: {e}"
            history.append({"role": "assistant", "compare": results})
            ok = True
        else:
            with st.spinner("Thinking…"):
                try:
                    result = ask(question, model=model)
                    history.append({"role": "assistant", "result": result, "stt_latency": stt_latency})
                    ok = True
                except GuardError as e:
                    st.error("I generated an unsafe or invalid query. Try rephrasing your question.")
                    st.caption(f"Guard detail: {e}")
                except (QueryError, QueryTimeoutError) as e:
                    st.error("The generated query failed even after one retry. Try rephrasing your question.")
                    st.caption(f"SQL error: {e}")
                except Exception as e:
                    st.error(f"Unexpected error: {e}")
    if ok:
        st.rerun()   # redraw from history so the new answer appears with its tabs and follow-ups
