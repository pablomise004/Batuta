@echo off
chcp 65001 >nul
cd /d "%~dp0"
if exist .venv\Scripts\python.exe goto arrancar
echo Preparando Batuta por primera vez...
py -3.13 -m venv .venv || goto fallo
.venv\Scripts\python.exe -m pip install -q -r requirements.txt || goto fallo
:arrancar
.venv\Scripts\python.exe batuta.py
if not errorlevel 1 exit /b
:fallo
echo.
echo Algo ha fallado: el motivo esta aqui arriba.
pause
