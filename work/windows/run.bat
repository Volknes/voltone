@echo off
rem Lanzador para Windows (desde el codigo fuente)
cd /d "%~dp0"
if exist venv\Scripts\python.exe (venv\Scripts\python.exe main.py %*) else (python main.py %*)
