@echo off
chcp 65001 >nul
rem 만드는 중인 앱을 엽니다 (Windows). 받아 둔 패키지만 씁니다.
cd /d "%~dp0"
if not exist app\pyproject.toml (
  echo 아직 앱이 없습니다. P2까지 진행해 주세요.
  pause
  exit /b 1
)
set "UV_OFFLINE=1"
set "UV_FROZEN=1"
set "UV="
for /f "delims=" %%i in ('where uv 2^>nul') do if not defined UV set "UV=%%i"
if not defined UV set "UV=%USERPROFILE%\.local\bin\uv.exe"
"%UV%" run --project app python -m lecture_helper
if errorlevel 1 (
  echo 앱이 오류로 끝났습니다. 위 내용을 Codex에 알려 주세요.
  pause
)
