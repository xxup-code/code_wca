@echo off
REM WCA Windows 启动脚本
REM 前置条件：安装 Python 3.12+, Node 22+, uv, officecli
echo ============================================
echo   Web Office Agent (WCA) 启动
echo ============================================
echo.

REM 检查 .env 文件
if not exist ".env" (
    echo [!] 未找到 .env 配置文件
    echo     请复制 .env.example 为 .env 并填入 ANTHROPIC_API_KEY
    pause
    exit /b 1
)

REM 启动后端
echo [1/2] 启动后端服务...
cd backend
start "WCA Backend" cmd /c "uv run uvicorn src.wca.main:app --host 127.0.0.1 --port 8000 --reload"
cd ..

REM 等待后端就绪
echo     等待后端就绪...
timeout /t 3 /nobreak >nul

REM 启动前端
echo [2/2] 启动前端开发服务器...
cd frontend
start "WCA Frontend" cmd /c "npm run dev"
cd ..

echo.
echo ============================================
echo   启动完成！
echo   后端:  http://127.0.0.1:8000
echo   前端:  http://localhost:5173
echo   API文档: http://127.0.0.1:8000/docs
echo ============================================
pause
