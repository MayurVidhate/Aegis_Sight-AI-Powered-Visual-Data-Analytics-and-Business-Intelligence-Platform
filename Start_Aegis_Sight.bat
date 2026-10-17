
@echo off
title Aegis Sight Launcher

cd /d "D:\Visual processing and safety detection\backend"
start "Aegis Sight Backend" cmd /k "call .venv\Scripts\activate.bat && python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000"

cd /d "D:\Visual processing and safety detection\frontend"
start "Aegis Sight Frontend" cmd /k "npm run dev"

timeout /t 5 /nobreak >nul
start "" http://localhost:5173
