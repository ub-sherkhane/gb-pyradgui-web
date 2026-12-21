@echo off
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
  echo PyRadGUI Web is not installed yet.
  echo Run: powershell -ExecutionPolicy Bypass -File .\install_windows.ps1
  pause
  exit /b 1
)

call ".venv\Scripts\activate.bat"
pyradgui-web --server.address 127.0.0.1 --server.port 8501
