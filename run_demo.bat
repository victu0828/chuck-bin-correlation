@echo off
rem Run the synthetic demo and open the report. Installs the libraries the first time.
cd /d "%~dp0"
set "PY=python"
where py >nul 2>nul && set "PY=py"
%PY% -c "import numpy, pandas, scipy, matplotlib" >nul 2>nul
if errorlevel 1 (
    echo Installing numpy, pandas, scipy, matplotlib ...
    %PY% -m pip install -r requirements.txt
    if errorlevel 1 (
        echo Install failed. Check that Python is installed and pip can reach the internet.
        pause
        exit /b 1
    )
)
%PY% -m chuckbin demo --open
if errorlevel 1 pause
