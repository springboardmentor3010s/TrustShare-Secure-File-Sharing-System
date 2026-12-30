@echo off
cd /d "%~dp0backend"
.venv\Scripts\python.exe -m unittest discover -s tests -v
pause
