@echo off
chcp 65001 >nul
cd /d "%~dp0"
python tests.py
python test_decks.py
pause
