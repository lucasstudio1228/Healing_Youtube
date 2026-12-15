@echo off
REM ============================================================
REM  Healing YouTube (Mashup Music Tool) - CAP NHAT (double-click)
REM  Tai ban moi nhat tu GitHub (nhanh main). KHONG dung toi
REM  data\, media\, .env, profile trinh duyet. Khong ghi de file
REM  ban da sua tay.
REM ============================================================
setlocal
cd /d "%~dp0"
chcp 65001 >nul
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8

echo.
echo ============================================================
echo   HEALING YOUTUBE - CAP NHAT BAN MOI
echo ============================================================
echo.

if not exist ".venv\Scripts\python.exe" (
    echo [LOI] Chua cai dat. Hay chay install.bat truoc.
    goto :end
)
if not exist "updater.py" (
    echo [LOI] Thieu updater.py - tai lai tool tu GitHub.
    goto :end
)

where git >nul 2>&1
if errorlevel 1 goto :nogit
goto :run

:nogit
echo [!] May chua cai Git - can Git de tai ban moi tu GitHub.
where winget >nul 2>&1
if errorlevel 1 goto :gitmanual
choice /c YN /m "Cai Git tu dong bang winget ngay bay gio"
if errorlevel 2 goto :gitmanual
winget install -e --id Git.Git --accept-package-agreements --accept-source-agreements
echo.
echo Cai Git xong. DONG cua so nay roi chay lai update.bat.
goto :end

:gitmanual
echo   Cai Git tai: https://git-scm.com/download/win
echo   (hoac lenh:  winget install -e --id Git.Git)
echo   roi chay lai update.bat.
goto :end

:run
.venv\Scripts\python.exe updater.py --manual
if errorlevel 1 (
    echo.
    echo [!] Chua cap nhat duoc - xem ly do o dong [update] ben tren.
) else (
    echo.
    echo Xong! Mo lai tool bang MashupMusicTool.exe hoac start.bat.
)

:end
echo.
pause
endlocal
