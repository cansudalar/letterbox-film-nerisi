@echo off
REM Letterboxd Film Keşif uygulamasını başlatır
REM Çift tıklayarak çalıştırın
cd /d "%~dp0"
echo Streamlit baslatiliyor...
echo Tarayicida http://localhost:8501 acilacak
echo Kapatmak icin bu pencerede Ctrl+C basin
echo.
".venv\Scripts\streamlit.exe" run app.py
pause
