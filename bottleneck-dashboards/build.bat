@echo off
call npm install
if errorlevel 1 exit /b 1
call npm run build
if errorlevel 1 exit /b 1
echo Building wet lab app...
call npm run build:wetlab
if errorlevel 1 exit /b 1
echo Building GLP-1 app...
call npm run build:glp1
if errorlevel 1 exit /b 1
echo Build complete. Start the server with: python yf_bridge.py
