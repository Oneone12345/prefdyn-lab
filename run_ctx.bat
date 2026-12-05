@echo off
rem Double-click this file. It handles the working directory, the code page and the log,
rem so nothing depends on how the shell was opened.
chcp 65001 >nul
cd /d "%~dp0"

echo ============================================================
echo  1. environment
echo ============================================================
where python
if errorlevel 1 (
  echo [FAIL] python not found on PATH. Install Python 3.10+ or fix PATH.
  pause
  exit /b 1
)
python -V
echo working dir: %CD%

echo.
echo ============================================================
echo  2. config
echo ============================================================
if exist "llmexp\local.json" (
  echo local.json found, skipping setup.
) else (
  echo No config yet. You will be asked for endpoint and API key.
  echo The key is typed hidden and never echoed.
  python -m llmexp.setup
  if errorlevel 1 (
    echo [FAIL] setup did not complete.
    pause
    exit /b 1
  )
)

echo.
echo ============================================================
echo  3. preflight   ^(no network, no cost^)
echo ============================================================
python -m llmexp.preflight
if errorlevel 1 (
  echo [FAIL] preflight failed. Fix the items marked !! above.
  pause
  exit /b 1
)

echo.
echo ============================================================
echo  4. smoke run   ^(48 calls^)
echo ============================================================
python -m llmexp.run_context --repeats 1 > run.log 2>&1
set RC=%errorlevel%
echo exit code: %RC%
echo --- tail of run.log ---
powershell -NoProfile -Command "Get-Content run.log -Tail 18"
echo ------------------------

echo.
if %RC%==0 (
  echo [OK] smoke run finished. Check the numbers above:
  echo      empty responses must be 0 of 48, else the batch is invalid.
  echo      If clean, run:  python -m llmexp.run_context --repeats 5
) else (
  echo [FAIL] see run.log. Common causes:
  echo        401 = key invalid      404 = model/base_url mismatch
  echo        400 = parameter rejected  timeout = endpoint slow
)
pause
