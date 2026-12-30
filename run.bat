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
echo 처음 실행이라 준비 중이에요. 1~2분 걸릴 수 있어요...
%PY% -m venv --clear .venv || goto :error

:install
"%VENV_PY%" -m pip install --disable-pip-version-check -r requirements.txt || goto :error
copy /y requirements.txt ".venv\installed.txt" >nul

:run
start "" ".venv\Scripts\pythonw.exe" main.py
exit /b 0

:no_python
echo.
echo 파이썬 3.11 ~ 3.15 버전이 필요해요.
echo https://www.python.org/downloads/ 에서 설치한 뒤 run.bat을 다시 실행해 주세요.
echo 설치할 때 "Add python.exe to PATH"를 꼭 체크하세요.
echo.
echo 파이썬 없이 쓰려면 exe 버전을 받으세요.
echo https://github.com/hyeoxxx/GameChat_Translator/releases
echo.
pause
exit /b 1

:error
echo.
echo 설치하지 못했어요. 인터넷 연결을 확인하고 run.bat을 다시 실행해 주세요.
echo 계속 안 되면 .venv 폴더를 지우고 다시 실행해 보세요.
echo.
pause
exit /b 1
