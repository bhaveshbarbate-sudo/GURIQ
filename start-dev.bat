@echo off
title GURIQ Development Server
cd /d "C:\Users\bhave\GURIQ\guriq-frontend"
echo Starting GURIQ Development Servers...
echo Frontend: http://localhost:3000
echo Backend: http://localhost:8000
echo.
call npm run dev-all
pause