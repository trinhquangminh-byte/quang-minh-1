@echo off
REM ==================================================================
REM  Tao bo cai dat DamBTCT cho Windows.
REM  Bam dup file nay. Lan dau mat khoang 5-10 phut (tai thu vien).
REM  Ket qua: Output\DamBTCT_Setup_0.7.0.exe
REM ==================================================================
chcp 65001 >nul
setlocal EnableDelayedExpansion
cd /d "%~dp0"

echo [1/5] Kiem tra Python...
set "PY="
py -3 -c "import sys; assert sys.version_info>=(3,10)" >nul 2>nul && set "PY=py -3"
if not defined PY (
  python -c "import sys; assert sys.version_info>=(3,10)" >nul 2>nul && set "PY=python"
)
if not defined PY (
  echo     Chua co Python ^>= 3.10. Dang cai Python 3.12 bang winget...
  winget install -e --id Python.Python.3.12 --scope user --accept-package-agreements --accept-source-agreements
  if exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" (
    set "PY=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
  ) else (
    echo     KHONG cai duoc Python. Hay cai thu cong tu https://www.python.org roi chay lai.
    pause & exit /b 1
  )
)
echo     Dung: !PY!

echo [2/5] Tao moi truong ao .venv...
if not exist ".venv\Scripts\python.exe" (
  !PY! -m venv .venv || (echo Loi tao venv & pause & exit /b 1)
)
set "VPY=.venv\Scripts\python.exe"

echo [3/5] Cai thu vien...
"%VPY%" -m pip install --upgrade pip >nul
"%VPY%" -m pip install -r requirements.txt pyinstaller || (echo Loi cai thu vien & pause & exit /b 1)

echo [4/5] Kiem tra loi tinh toan va dong goi chuong trinh...
"%VPY%" tests\test_core.py || (echo Kiem thu that bai & pause & exit /b 1)
"%VPY%" -m PyInstaller --noconfirm --clean --windowed --name DamBTCT ^
  --icon assets\app.ico ^
  --add-data "dambtct\data;dambtct\data" ^
  --add-data "assets;assets" ^
  --exclude-module tkinter ^
  main.py || (echo Loi PyInstaller & pause & exit /b 1)

echo [5/5] Tao bo cai dat bang Inno Setup...
set "ISCC="
if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if exist "%ProgramFiles%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"
if exist "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe" set "ISCC=%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"
if not defined ISCC (
  echo     Chua co Inno Setup. Dang cai bang winget...
  winget install -e --id JRSoftware.InnoSetup --scope user --accept-package-agreements --accept-source-agreements
  if exist "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe" set "ISCC=%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"
  if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
)
if not defined ISCC (
  echo     Khong tim thay Inno Setup. Ban van co the chay truc tiep: dist\DamBTCT\DamBTCT.exe
  pause & exit /b 0
)
"%ISCC%" installer.iss || (echo Loi tao bo cai & pause & exit /b 1)

echo.
echo ==================================================================
echo  XONG! Bo cai dat: %CD%\Output\DamBTCT_Setup_0.7.0.exe
echo ==================================================================
explorer Output
pause
