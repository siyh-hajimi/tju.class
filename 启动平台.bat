@echo off
chcp 65001 >nul
cd /d "%~dp0"
title 高情商语音对话 - 交互平台

echo ============================================================
echo   高情商语音对话 - 交互平台
echo   场景：考前焦虑疏导
echo ============================================================
echo.

set "PY="
py -3 -c "import sys" >nul 2>&1 && set "PY=py -3"
if not defined PY python -c "import sys" >nul 2>&1 && set "PY=python"
if not defined PY if exist "%USERPROFILE%\.dsh\dsh-runtimes\dsh-next-primary-runtime\dependencies\python\python.exe" set "PY=%USERPROFILE%\.dsh\dsh-runtimes\dsh-next-primary-runtime\dependencies\python\python.exe"

if not defined PY (
    echo [!] 没找到可用的 Python。
    echo     去 https://www.python.org/downloads/ 装一个，安装时勾选 Add python.exe to PATH
    echo.
    pause
    exit /b 1
)

echo    解释器：%PY%
echo    正在启动，几秒后浏览器会自动打开
echo    地址：看下面打印的 http://127.0.0.1:xxxx（默认 8765，被占用会自动顺延）
echo.
echo    要停止：关掉这个黑窗口，或按 Ctrl+C
echo.

set "OPENARG=--open"
if defined NOOPEN set "OPENARG="

%PY% "src\server.py" %OPENARG%

echo.
echo [!] 服务已退出。上面如果有报错，截图发群里。
pause
