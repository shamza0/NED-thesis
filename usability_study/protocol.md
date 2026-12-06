# Usability Study Protocol — VizQuery (speech-driven data visualization)

Addresses **RQ3**: *How usable is a speech-driven data visualization system for non-technical users?*
Thesis: MS Data Science, NED University (CT-5002). Researcher: Syed Muhammad Hamza. Supervisor: Dr. Murk Marvi.

> **Before recruiting anyone:** confirm with your supervisor what ethics approval NED requires for user testing.
> The proposal promises informed consent and the right to withdraw; the consent form here is a *template* to adapt.

## 1. Participants
- Target **8–12** adults who are non-technical with respect to databases/SQL (e.g. students from other
  departments, administrative staff, small-business owners). Exclude people who write SQL regularly.
- Record only: participant code (P01, P02, …), age band, English comfort (1–5), prior voice-assistant use (Y/N).
  **No names, no audio recordings are stored by the app** — audio stays in memory and is discarded after transcription.
- Data used is the synthetic food-delivery database; no real personal data is involved.

## 2. Setup
- Run the app, switch on **🧪 Study mode** in the sidebar, enter the participant code.
- Quiet room, laptop microphone or headset (use the same for everyone). Speech model: `base.en`; LLM: `qwen2.5-coder:7b`.
- Make sure the model is warm (run one example question first) so latency matches normal use.

## 3. Procedure (~25 minutes per participant)
1. **Consent** (5 min): read and sign `consent_form.md`; explain they may stop at any time.
2. **Demo** (2 min): show one example question typed and one spoken. Do not demonstrate wording for the tasks.
3. **Tasks T1–T8** (15 min): the app shows each scenario in the sidebar. The participant asks questions in their own
   words. Alternate which tasks must be done **by voice** vs **by typing** (counterbalance across participants:
   odd participants voice on T1,T3,T5,T7; even participants voice on T2,T4,T6,T8). They may retry/rephrase.
4. After each answer the participant presses 👍 (*this answers my task*) or 👎. Move on after success, or after
   3 failed attempts / 3 minutes (record as failure).
5. **SUS questionnaire** (3 min): `sus_questionnaire.md`, then enter answers in `sus_responses.csv`.
6. **Debrief** (3 min): two open questions — *What was frustrating?* *What would you change?* Note answers verbatim.

## 4. Measures
| Measure | Source |
|---|---|
| Task success rate (👍 within limits) | app log |
| Attempts per task, time on task | app log |
| Correct chart type on first attempt | app log (`chart_kind` vs expected) |
| Voice vs typed: success, time, attempts | app log (`mode`) |
| Usability score (SUS, 0–100; 68 = average) | questionnaire |
| Qualitative issues | debrief notes |

## 5. Analysis
```
python usability_study/analyze_usability.py --sus usability_study/sus_responses.csv
```
Report success rate, median time on task, voice-vs-typed comparison (descriptive; n is small — avoid heavy
significance claims), SUS mean ± SD, and a thematic summary of the debrief notes.

## 6. Tasks
See `study/tasks.py` (shown to the participant in the app). Each has an expected chart type for the first-attempt check.
