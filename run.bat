@echo off
chcp 65001 >nul
cd /d "%~dp0"
set "VENV_PY=.venv\Scripts\python.exe"

rem requirements.txt가 바뀌었으면 다시 설치한다.
fc requirements.txt ".venv\installed.txt" >nul 2>&1 || goto :setup
"%VENV_PY%" -c "" >nul 2>&1 && goto :run

:setup
"%VENV_PY%" -m pip --version >nul 2>&1 && goto :install
set "CHECK=import sys; sys.exit(not (3, 11) <= sys.version_info[:2] <= (3, 15))"
set "PY="
py -3 -c "%CHECK%" >nul 2>&1 && set "PY=py -3"
if not defined PY python -c "%CHECK%" >nul 2>&1 && set "PY=python"
if not defined PY goto :no_python
echo 첫 실행 준비 중... (1~2분)
%PY% -m venv --clear .venv || goto :error

:install
"%VENV_PY%" -m pip install --disable-pip-version-check -r requirements.txt || goto :error
copy /y requirements.txt ".venv\installed.txt" >nul

:run
start "" ".venv\Scripts\pythonw.exe" main.py
exit /b 0

:no_python
echo.
echo 파이썬 3.11 ~ 3.15 필요
echo https://www.python.org/downloads/ 에서 설치 후 run.bat 재실행
echo 설치할 때 "Add python.exe to PATH" 체크 필수
echo.
echo 파이썬 없이 쓰려면 exe 버전
echo https://github.com/hyeoxxx/GameChat_Translator/releases
echo.
pause
exit /b 1

:error
echo.
echo 설치 실패. 인터넷 연결 확인 후 run.bat 재실행
echo 계속 안 되면 .venv 폴더 삭제 후 재실행
echo.
pause
exit /b 1
