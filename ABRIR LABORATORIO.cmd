@echo off
setlocal DisableDelayedExpansion
pushd "%~dp0" || exit /b 1
if not exist "optica\web.py" goto incomplete
if exist "EMPIEZA AQUI.txt" if not exist "runtime\python.exe" goto incomplete

set "optica_python=python.exe"
for /d %%D in ("%LocalAppData%\Programs\Python\Python3*" "%UserProfile%\AppData\Local\Programs\Python\Python3*") do (
    if exist "%%~fD\python.exe" set "optica_python=%%~fD\python.exe"
)
if exist ".venv\Scripts\python.exe" set "optica_python=.venv\Scripts\python.exe"
if exist "runtime\python.exe" set "optica_python=runtime\python.exe"

set "optica_log=%TEMP%\laboratorio-optico-%RANDOM%-%RANDOM%.log"
"%optica_python%" -m optica web --port 0 %* 2>"%optica_log%"
set "optica_status=%errorlevel%"
if "%optica_status%"=="0" (
    if exist "%optica_log%" del /q "%optica_log%"
) else (
    start "" notepad.exe "%optica_log%"
)
popd
exit /b %optica_status%

:incomplete
powershell.exe -NoProfile -NonInteractive -Command "Add-Type -AssemblyName System.Windows.Forms; [void][System.Windows.Forms.MessageBox]::Show('Extrae todo el ZIP y abre el lanzador desde la carpeta extraida.','Laboratorio optico')"
popd
exit /b 1
