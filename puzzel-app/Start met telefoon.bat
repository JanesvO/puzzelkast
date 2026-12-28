@echo off
cd /d "%~dp0"
if not exist "python\python.exe" (
  echo Pak eerst de hele zip uit: klik er met rechts op en kies "Alles uitpakken".
  echo Start de app daarna vanuit de uitgepakte map.
  pause
  exit /b 1
)
"python\python.exe" server.py --telefoon %*
pause
