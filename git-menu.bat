@echo off
rem Nhap dup de mo menu Git
cd /d "%~dp0"
where pyw >nul 2>nul && (start "" pyw git_menu.py & exit /b)
where pythonw >nul 2>nul && (start "" pythonw git_menu.py & exit /b)
echo May nay chua cai Python. Tai tai https://www.python.org/downloads/
pause
