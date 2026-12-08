@echo off
REM {{PROJECT_SLUG}} Windows 构建入口。
REM 需要：Python 3.10+ 与 pip。产物输出到 dist\，dist 不提交到仓库。
setlocal
cd /d "%~dp0"

echo [1/3] 安装依赖...
python -m pip install --upgrade pip >nul
python -m pip install -r requirements.txt || goto :error
python -m pip install pyinstaller || goto :error

echo [2/3] 运行测试...
python -m pytest -q || goto :error

echo [3/3] 打包...
python -m PyInstaller --noconfirm --clean --onefile --name {{PROJECT_SLUG}} ^
  --distpath dist --workpath build src\main.py || goto :error

echo.
echo 完成：dist\{{PROJECT_SLUG}}.exe
echo 注意：只有在 Windows 上实际运行过该 exe 才算验证通过。
exit /b 0

:error
echo 构建失败（错误码 %errorlevel%）。
exit /b %errorlevel%
