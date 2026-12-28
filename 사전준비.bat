@echo off
chcp 65001 >nul
rem P0 사전 준비 (Windows). 더블클릭하면 uv를 설치하고 prepare\prepare.py를 실행합니다.
cd /d "%~dp0"
set "UV="
for /f "delims=" %%i in ('where uv 2^>nul') do if not defined UV set "UV=%%i"
if not defined UV if exist "%USERPROFILE%\.local\bin\uv.exe" set "UV=%USERPROFILE%\.local\bin\uv.exe"
if not defined UV (
  echo uv^(파이썬 도구^)를 설치합니다.
  powershell -NoProfile -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
  set "UV=%USERPROFILE%\.local\bin\uv.exe"
)
if not exist "%UV%" (
  echo uv 설치에 실패했습니다. 인터넷 연결을 확인하고 다시 실행해 주세요.
  pause
  exit /b 1
)
"%UV%" run --no-project --python 3.12 prepare\prepare.py %*
echo 끝나면 Codex 앱을 완전히 닫았다가 다시 여세요. 새로 설치한 uv를 Codex가 찾게 됩니다.
pause
