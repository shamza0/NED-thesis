@echo off
REM One-click setup + launch for VizQuery (Windows). Safe to re-run.
cd /d "%~dp0"

if not exist .venv ( py -3 -m venv .venv || goto :fail )
call .venv\Scripts\activate || goto :fail

echo [1/5] Installing dependencies...
pip install -q -r requirements.txt || goto :fail

echo [2/5] Checking database...
if not exist data\foodpanda_lite.db ( python data\generate_data.py || goto :fail )

echo [3/5] Running tests...
python -m pytest -q
if errorlevel 1 ( echo Tests failed - fix before continuing. & pause & exit /b 1 )

echo [4/5] Making sure Ollama is running and the model is present...
ollama list >nul 2>&1 || start "" /b ollama serve
ollama pull qwen2.5-coder:7b || goto :fail

echo [5/5] Starting VizQuery at http://localhost:8501
streamlit run app.py
exit /b 0

:fail
echo Setup failed - see the message above.
pause
exit /b 1
