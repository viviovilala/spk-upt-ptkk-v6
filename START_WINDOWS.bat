@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>&1
if not errorlevel 1 (
  py -3 app.py --open
) else (
  python app.py --open
)
if errorlevel 1 echo Gagal menjalankan. Pastikan Python 3.10 atau lebih baru sudah terpasang.
pause
