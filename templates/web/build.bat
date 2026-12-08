@echo off
setlocal
cd /d "%~dp0"
node scripts/build.mjs
exit /b %errorlevel%
