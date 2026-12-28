@echo off
cd /d "%~dp0"
if not exist "programma\python\python.exe" (
  echo Pak eerst de hele zip uit: klik er met rechts op en kies "Alles uitpakken".
  echo Dubbelklik daarna in de uitgepakte map op Installeren.
  pause
  exit /b 1
)
"programma\python\python.exe" "programma\installeer.py" %*
