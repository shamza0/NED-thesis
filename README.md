# VizQuery

Ask a question about a food-delivery database — by typing or speaking — and get a chart.

Built for an MS thesis at NED University. Runs 100% locally: Ollama (LLM) + faster-whisper (speech-to-text).

---

## Requirements

- Python 3.11+
- [Ollama](https://ollama.com/download) installed and running

---

## Getting started

```bash
# 1. Clone and enter the project
git clone <repo-url>
cd ned-thesis

# 2. Create virtual environment
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Pull the LLM
ollama pull qwen2.5-coder:7b

# 5. Generate the database
python data/generate_data.py

# 6. (Voice) the speech model downloads once on first use, then works offline

# 7. Run
ollama serve          # keep this running in a separate terminal
streamlit run app.py
```

Open [http://localhost:8501](http://localhost:8501) in your browser.

---

## Run tests

```bash
pytest
```

## Run evaluation harness

```bash
python eval/run_eval.py                       # typed questions: accuracy, latency, chart agreement
python eval/run_speech_eval.py                # spoken questions (offline TTS audio): WER, spoken vs typed accuracy
python eval/run_speech_eval.py --audio-dir recordings/   # your own <id>.wav recordings of the 50 questions
```

## Results tables for the thesis

```bash
python eval/make_tables.py        # writes eval/results/thesis_tables.md (Table 1: typed, Table 2: speech)
```

## Using the app

Each answer has three tabs: **Chart** (switch between bar / line / pie / table), **Data** (the result rows, CSV
download) and **SQL & details** (edit the SQL and re-run it; read-only and safety-checked; plus reasoning and
latency). After each answer the app suggests follow-up questions, and the sidebar shows what data exists.

## Compare models

Switch on **Compare all models** in the sidebar to run a question on all three LLMs side by side
(pull `llama3.1:8b` and `phi3.5` with `ollama pull` first).

## Voice input

In the app, click the microphone, ask your question and click stop. The transcript is shown, the query runs,
and the chart appears. Pick a bigger speech model in the sidebar for accuracy (`small.en`) or speed (`tiny.en`).
The speech layer lives in `speech/` and is the only place that touches audio; `core/` stays UI- and audio-free.

---

## Stack

Python · SQLite · Ollama · faster-whisper · Streamlit · Plotly
