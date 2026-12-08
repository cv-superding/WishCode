@echo off
setlocal
rem 仅提供源码打包入口，本次静态开发阶段未执行，不安装依赖。
rem Python 隔离模式避免从项目目录加载同名模块。
py -3 --version >nul 2>&1
if errorlevel 1 goto use_python
py -3 -I "%~dp0package.py"
exit /b %errorlevel%
:use_python
python --version >nul 2>&1
if errorlevel 1 goto missing_python
python -I "%~dp0package.py"
exit /b %errorlevel%
:missing_python
rem 保留 ASCII 错误提示，避免旧版 Windows 控制台代码页导致入口提示乱码。
echo Python 3.10+ is required only for source packaging. No dependencies are installed.
echo To play, extract the full folder and open src\index.html in a browser.
exit /b 1
