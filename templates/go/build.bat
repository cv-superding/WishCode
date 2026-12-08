@echo off
REM {{PROJECT_SLUG}} Windows 构建入口。产物输出到 dist\，dist 不提交。
setlocal
cd /d "%~dp0"

set CGO_ENABLED=0
set GOOS=windows
set GOARCH=amd64

echo [1/3] 运行测试...
go test ./... || goto :error

echo [2/3] 静态检查...
go vet ./... || goto :error

echo [3/3] 编译（CGO 关闭，尽量静态链接）...
if not exist dist mkdir dist
go build -trimpath -ldflags "-s -w" -o dist\{{PROJECT_SLUG}}.exe .\cmd\app || goto :error

echo.
echo 完成：dist\{{PROJECT_SLUG}}.exe
echo 注意：CGO_ENABLED=0 并不等于"完全无依赖"，仅在无 cgo 依赖时成立。
exit /b 0

:error
echo 构建失败（错误码 %errorlevel%）。
exit /b %errorlevel%
