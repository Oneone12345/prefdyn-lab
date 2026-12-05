@echo off
rem Double-click this file. It picks a working interpreter, sets the code page,
rem pins the working directory, and keeps the window open at the end.
chcp 65001 >nul
cd /d "%~dp0"

echo ============================================================
echo  1. find a real interpreter
echo ============================================================
rem The Microsoft Store alias at WindowsApps\python.exe is a stub: it exits
rem without printing anything, which is why an earlier run produced a 0-byte log.
set "PY="
for %%P in (
  "C:\Users\28231\.workbuddy\binaries\python\versions\3.13.12\python.exe"
  "C:\Anaconda\python.exe"
  "C:\Program Files\Python313\python.exe"
  "C:\Program Files\Python312\python.exe"
) do (
  if not defined PY (
    "%%~P" -c "import sys" >nul 2>&1 && set "PY=%%~P"
  )
)
if not defined PY (
  python -c "import sys" >nul 2>&1 && set "PY=python"
)

if not defined PY (
  echo [FAIL] No working python.exe found.
  echo        where python reported:
  where python
  echo.
  echo        The WindowsApps entry is a Store stub and does nothing.
  echo        Install Python 3.10+ or fix PATH so a real interpreter comes first.
  pause
  exit /b 1
)

echo interpreter: %PY%
"%PY%" -V

echo.
echo ============================================================
echo  2. config
echo ============================================================
if exist "llmexp\local.json" (
  echo local.json found, skipping setup.
) else (
  echo No config yet.
  echo.
  echo   TIP: if pasting into this window does not work, open Notepad,
  echo        paste your key, and save as:  llmexp\key.txt
  echo        then run this file again. It reads that file automatically.
  "%PY%" -m llmexp.setup
  if not exist "llmexp\local.json" (
    echo [FAIL] setup did not produce llmexp\local.json.
    echo        If the key prompt was interrupted, run this file again.
    pause
    exit /b 1
  )
)

echo.
echo ============================================================
echo  3. preflight   ^(no network, no cost^)
echo ============================================================
"%PY%" -m llmexp.preflight
if errorlevel 1 (
  echo [FAIL] preflight failed. Fix the items marked !! above.
  pause
  exit /b 1
)

echo.
echo ============================================================
echo  4. smoke run   ^(48 calls^)
echo ============================================================
"%PY%" -m llmexp.run_context --repeats 1 > run.log 2>&1
set RC=%errorlevel%
echo exit code: %RC%
echo --- last lines of run.log ---
"%PY%" -c "import io;print(''.join(io.open('run.log',encoding='utf-8',errors='replace').readlines()[-18:]))"
echo -----------------------------

echo.
if %RC%==0 (
  echo [OK] smoke run finished. Look at the "empty" figure above.
  echo      If it is 0 of 48, run the full batch with:
  echo        "%PY%" -m llmexp.run_context --repeats 5
) else (
  echo [FAIL] see run.log. Common causes:
  echo        401 = key invalid or copied incompletely
  echo        404 = model name does not match base_url
  echo        400 = parameter rejected, retry without the thinking field
  echo        timeout = endpoint slow
)
pause
