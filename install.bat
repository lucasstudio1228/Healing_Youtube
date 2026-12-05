@echo off
REM ============================================================
REM  Healing YouTube (Mashup Music Tool) - INSTALLER cho Windows 10/11
REM  Chay 1 lan duy nhat: tao .venv + cai thu vien + PyTorch.
REM  Can Python 3.10 hoac 3.11 (Python 3.12+ chua ho tro).
REM ============================================================
setlocal EnableDelayedExpansion
cd /d "%~dp0"

echo.
echo ============================================================
echo   HEALING YOUTUBE - Dang cai dat tren Windows...
echo ============================================================
echo.

REM --- Tim Python 3.11 / 3.10 (uu tien py launcher) ---
set "PY="
py -3.11 --version >nul 2>&1 && set "PY=py -3.11"
if not defined PY ( py -3.10 --version >nul 2>&1 && set "PY=py -3.10" )
if not defined PY (
    for /f "tokens=2" %%v in ('python --version 2^>^&1') do set "PYVER=%%v"
    if defined PYVER (
        echo !PYVER! | findstr /r "^3\.1[01]\." >nul && set "PY=python"
    )
)
if not defined PY (
    echo [LOI] Khong tim thay Python 3.10 hoac 3.11.
    if defined PYVER echo       May dang co Python !PYVER! - phien ban nay CHUA ho tro.
    echo.
    echo   Cai Python 3.11 bang 1 trong 2 cach:
    echo     - Lenh:   winget install -e --id Python.Python.3.11
    echo     - Hoac tai: https://www.python.org/downloads/release/python-3119/
    echo       ^(tick "Add python.exe to PATH" khi cai^)
    echo   Sau do chay lai install.bat.
    pause
    exit /b 1
)
for /f "tokens=*" %%v in ('%PY% --version 2^>^&1') do echo       Dung: %%v  [%PY%]

echo [1/5] Tao virtual environment (.venv)...
if not exist ".venv\Scripts\python.exe" (
    %PY% -m venv .venv
    if errorlevel 1 (
        echo [LOI] Khong tao duoc virtual env.
        pause
        exit /b 1
    )
) else (
    echo       .venv da ton tai - bo qua.
)

echo [2/5] Nang cap pip...
call .venv\Scripts\python.exe -m pip install --upgrade pip

echo [3/5] Cai PyTorch...
nvidia-smi >nul 2>&1
if errorlevel 1 (
    echo       Khong thay GPU NVIDIA - cai ban CPU ^(tach stem cham hon, cac phan khac binh thuong^).
    call .venv\Scripts\python.exe -m pip install torch==2.5.1 torchaudio==2.5.1
) else (
    echo       Co GPU NVIDIA - cai ban CUDA 12.1.
    call .venv\Scripts\python.exe -m pip install torch==2.5.1 torchaudio==2.5.1 --index-url https://download.pytorch.org/whl/cu121
    if errorlevel 1 (
        echo [CANH BAO] Cai torch CUDA that bai. Thu ban CPU...
        call .venv\Scripts\python.exe -m pip install torch==2.5.1 torchaudio==2.5.1
    )
)

echo [4/5] Cai cac thu vien con lai (co the mat vai phut)...
call .venv\Scripts\python.exe -m pip install -r requirements.txt
if errorlevel 1 (
    echo [LOI] Cai dependencies that bai.
    pause
    exit /b 1
)

echo [5/5] Cai trinh duyet Chromium cho Playwright (tu dong hoa trinh duyet)...
call .venv\Scripts\python.exe -m playwright install chromium
if errorlevel 1 (
    echo [CANH BAO] Cai Chromium that bai - chay lai: .venv\Scripts\python.exe -m playwright install chromium
)

REM --- Kiem tra ffmpeg (bat buoc cho tron nhac / ghep video) ---
ffmpeg -version >nul 2>&1
if errorlevel 1 (
    echo.
    echo [CANH BAO] Khong tim thay ffmpeg trong PATH.
    echo   Cai bang lenh:  winget install -e --id Gyan.FFmpeg
    echo   ^(cai xong DONG cua so nay, mo lai de PATH co hieu luc^)
)

REM --- Kiem tra git (can cho tu cap nhat) ---
git --version >nul 2>&1
if errorlevel 1 (
    echo.
    echo [GOI Y] Chua co Git - tool van chay, nhung khong tu cap nhat duoc.
    echo   Cai bang lenh:  winget install -e --id Git.Git
)

REM --- Tao file .env neu chua co ---
if not exist ".env" (
    if exist ".env.example" (
        copy ".env.example" ".env" >nul
        echo.
        echo [*] Da tao file .env tu mau. API key nhap trong Settings cua tool ^(hoac sua .env^).
    )
)

echo.
echo ============================================================
echo   CAI DAT XONG.
echo   Mo tool: double-click MashupMusicTool.exe  ^(hoac start.bat^)
echo ============================================================
echo.
pause
endlocal
