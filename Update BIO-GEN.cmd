@echo off
setlocal
cd /d "%~dp0" || exit /b 1
git pull --ff-only
if errorlevel 1 goto failed
call "%~dp0Start BIO-GEN.cmd"
exit /b %errorlevel%
:failed
echo Pull failed. Check Git access and local changes. No reset was performed.
pause
exit /b 1
