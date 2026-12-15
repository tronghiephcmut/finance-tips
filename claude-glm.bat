@echo off
rem Nhap dup de mo Claude Code voi model GLM cua Z.ai
cd /d "%~dp0"
where py >nul 2>nul && (py claude_glm.py %* & goto done)
python claude_glm.py %*
:done
if errorlevel 1 pause
