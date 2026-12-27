@echo off
rem Prepara VOLTONE. para ejecutarlo desde el codigo en Windows (una sola vez).
cd /d "%~dp0"
echo [1/3] Creando entorno de Python...
py -m venv venv || goto :err
venv\Scripts\python -m pip install --upgrade pip
venv\Scripts\python -m pip install -r requirements.txt || goto :err
echo [2/3] Descargando Deno (necesario para YouTube)...
if not exist deno.exe (
  powershell -NoProfile -Command "Invoke-WebRequest https://github.com/denoland/deno/releases/latest/download/deno-x86_64-pc-windows-msvc.zip -OutFile deno.zip; Expand-Archive deno.zip -DestinationPath . -Force; Remove-Item deno.zip"
)
echo [3/3] Comprobando libmpv-2.dll y vulkan-1.dll...
if not exist libmpv-2.dll echo   FALTA libmpv-2.dll: ponla junto a main.py (ver README)
if not exist vulkan-1.dll echo   FALTA vulkan-1.dll: copiala de un navegador o de Discord (ver README)
echo.
echo Listo. Para abrir la app: run.bat
goto :eof
:err
echo Algo fallo. Comprueba que Python este instalado (https://www.python.org) con "Add python.exe to PATH".
