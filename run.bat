@echo off
cd /d "%~dp0"

rem Remove stale Python bytecode left by older launch methods.
if exist "__pycache__" rmdir /s /q "__pycache__"

rem -B prevents Python from writing new bytecode files.
python -B main.py
if errorlevel 1 pause
