#!/usr/bin/env bash
# WCA Linux/macOS 启动脚本
# 前置条件：Python 3.12+, Node 22+, uv, officecli
set -e

echo "============================================"
echo "  Web Office Agent (WCA) 启动"
echo "============================================"
echo ""

# Check .env
if [ ! -f ".env" ]; then
    echo "[!] 未找到 .env 配置文件"
    echo "    请复制 .env.example 为 .env 并填入 ANTHROPIC_API_KEY"
    exit 1
fi

# Install dependencies
echo "[0/2] 安装依赖..."
cd backend && uv sync && cd ..
cd frontend && npm install && cd ..

# Start backend
echo "[1/2] 启动后端服务..."
cd backend
uv run uvicorn src.wca.main:app --host 127.0.0.1 --port 8000 --reload &
BACKEND_PID=$!
cd ..

# Wait for backend
sleep 2

# Start frontend
echo "[2/2] 启动前端开发服务器..."
cd frontend
npm run dev &
FRONTEND_PID=$!
cd ..

echo ""
echo "============================================"
echo "  启动完成！"
echo "  后端:  http://127.0.0.1:8000"
echo "  前端:  http://localhost:5173"
echo "  API文档: http://127.0.0.1:8000/docs"
echo "============================================"
echo ""
echo "按 Ctrl+C 停止所有服务"

# Cleanup on exit
trap "kill $BACKEND_PID $FRONTEND_PID 2>/dev/null; exit" INT TERM
wait
