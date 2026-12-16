@echo off
setlocal
cd /d "%~dp0"

if exist "%~dp0frontend\dist\index.html" goto run
echo 首次使用，先构建前端（约 5 秒）...
pushd "%~dp0frontend"
call npm run build
popd
:run

pythonw "%~dp0backend\launch.py"
