@echo off
rem Abre K552 Studio sin ventana de consola
cd /d "%~dp0"
start "" pythonw "%~dp0main.py"
