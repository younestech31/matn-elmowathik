@echo off
rem مَتْن × ActaNext — تشغيل النسخة المحمولة على ويندوز
rem ActaNext x Matn - portable launcher. No admin rights, no network.
setlocal
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0verify-and-open.ps1" %*
if errorlevel 2 (
  echo.
  echo لم أجد ActaNext-Desk-AR.html بجوار هذا الملف.
  echo ضع الملفين في مجلد واحد ثم أعد المحاولة.
  echo.
  pause
)
endlocal
