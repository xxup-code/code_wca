# 📄 WCA — Web Office Agent

> AI 驱动的 Office 文档编辑助手 —— 在浏览器里用自然语言操作 Word、Excel、PowerPoint。

[![License](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.12+-blue.svg)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688.svg)](https://fastapi.tiangolo.com/)
[![React](https://img.shields.io/badge/React-19-61DAFB.svg)](https://react.dev/)
[![uv](https://img.shields.io/badge/uv-package%20manager-6E4B8A.svg)](https://docs.astral.sh/uv/)

---

## 概述

WCA (Web Office Agent) 是一个 Web 应用，让用户通过**自然语言对话**来编辑 Office 文档。上传一份 `.docx`、`.xlsx` 或 `.pptx` 文件，告诉 AI 你想怎么改，它自动执行编辑并展示结果。

### 核心能力

- **多格式支持** — Word (.docx)、Excel (.xlsx)、PowerPoint (.pptx) 三种文档的读写与编辑
- **自然语言驱动** — 说"把第三段翻译成英文"或"在表格第五行后插入一行"，AI 自动执行
- **实时预览** — 编辑后的文档通过 OfficeCLI watch 模式实时渲染为 HTML 展示
- **多轮对话** — 在一个会话内持续对话，AI 记住上下文，迭代修改文档
- **历史会话** — 切换不同会话，每个会话有独立的消息和文件上下文
- **流式响应** — 基于 SSE (Server-Sent Events)，AI 的思考和操作实时可见

### 架构概览

```
+--------------+     SSE/HTTP      +---------------+    subprocess     +---------------+
|  React 19    | <---------------> |  FastAPI      | <---------------> |  OfficeCLI    |
|  (Vite)      |                   |  (uv + Python)|                   |  v1.0.102     |
+------+-------+                   +-------+-------+                   +------+--------+
       |                                   |                                  |
       |  SSE 流式聊天 + iframe 预览       |  DeepSeek API (func call)        |  view/get/set
       |  Toast 通知 + 拖拽上传            |  SQLite (会话/消息/文件)          |  add/remove
       |  Tool call 可视化                 |  命令规范化 + 路径解析            |  validate/watch
       v                                   v                                  v
+--------------+                 +-----------------+                +--------------+
|  DeepSeek    |                 |  SQLite DB      |                |  docx/xlsx/  |
|  v4-flash    |                 |  + Uploads/     |                |  pptx files  |
+--------------+                 +-----------------+                +--------------+
```

---

## 快速开始

### 前置条件

| 工具 | 版本 | 说明 |
|------|------|------|
| [Python](https://www.python.org/) | ≥ 3.12 | 后端运行时 |
| [uv](https://docs.astral.sh/uv/) | latest | Python 包管理 |
| [Node.js](https://nodejs.org/) | ≥ 22 | 前端运行时 |
| [OfficeCLI](https://github.com/iOfficeAI/OfficeCLI) | latest | Office 文档操作引擎 |
| [DeepSeek API Key](https://platform.deepseek.com/) | — | AI 模型调用 |

### 安装 OfficeCLI

```bash
# macOS / Linux
curl -fsSL https://officecli.ai/SKILL.md | bash

# Windows PowerShell
irm https://officecli.ai/SKILL.md | iex
```

### 1. 克隆仓库

```bash
git clone https://github.com/xxup-code/code_wca.git
cd code_wca
```

### 2. 配置环境变量

```bash
cp .env.example .env
```

编辑 `.env`，填入你的 DeepSeek API Key：

```ini
WCA_DEEPSEEK_API_KEY=sk-xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
```

### 3. 安装依赖

```bash
# 后端
cd backend
uv sync

# 前端
cd ../frontend
npm install
cd ..
```

### 4. 启动

**Windows：**

```cmd
scripts\start.bat
```

**macOS / Linux：**

```bash
chmod +x scripts/start.sh
./scripts/start.sh
```

**Docker：**

```bash
docker compose up -d
```

### 5. 打开浏览器

访问 [http://localhost:5173](http://localhost:5173)

后端 API 文档： [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)

---

## 项目结构

```
code_wca/
├── backend/                     # Python 后端
│   ├── pyproject.toml           # uv 项目配置 (FastAPI + OpenAI SDK)
│   └── src/wca/
│       ├── main.py              # FastAPI 应用入口 + 生命周期
│       ├── config.py            # 环境变量配置 (pydantic-settings)
│       ├── agent/
│       │   └── llm_client.py    # DeepSeek API 客户端 + OfficeCLI tool 定义
│       ├── office/
│       │   └── officecli.py     # OfficeCLI subprocess 异步封装
│       ├── sessions/
│       │   ├── models.py        # SQLAlchemy ORM 模型
│       │   └── manager.py       # 会话/消息/文件 CRUD
│       └── routes/
│           ├── sessions.py      # 会话管理 API
│           ├── chat.py          # 聊天 + SSE 流式 API
│           └── files.py         # 文件上传/下载/预览 API
├── frontend/                    # React 前端
│   ├── package.json             # npm 项目配置
│   ├── vite.config.ts           # Vite 构建配置 (含 API 代理)
│   └── src/
│       ├── App.tsx              # 根组件：三栏布局
│       ├── App.css              # 全局样式 (深色主题)
│       ├── hooks/
│       │   └── useChat.ts       # SSE 流式聊天 Hook
│       ├── components/
│       │   ├── Chat.tsx         # 聊天面板 (消息列表 + tool call 可视化)
│       │   ├── ChatInput.tsx    # 输入组件 (自动扩高 + Enter 发送)
│       │   ├── SessionList.tsx  # 侧栏会话列表
│       │   ├── FileUpload.tsx   # 拖拽上传 + Toast 通知
│       │   ├── DocumentPreview.tsx # 文档预览 (直接 iframe OfficeCLI watch)
│       │   └── Toast.tsx        # 全局 Toast 通知组件
│       └── types/
│           └── index.ts         # TypeScript 类型定义
├── templates/                   # 模板文件 (预留)
├── uploads/                     # 用户上传的文档文件
├── scripts/
│   ├── start.sh                 # Linux/macOS 启动脚本
│   └── start.bat                # Windows 启动脚本
├── docker-compose.yml           # Docker 编排
├── Dockerfile.backend           # 后端 Docker 镜像
├── Dockerfile.frontend          # 前端 Docker 镜像
├── .env.example                 # 环境变量模板
├── .gitignore
└── README.md                    # 本文件
```

---

## API 接口

| 方法 | 路径 | 说明 |
|------|------|------|
| `GET` | `/api/health` | 健康检查 |
| `GET` | `/api/sessions` | 列出所有会话 |
| `POST` | `/api/sessions` | 创建新会话 |
| `GET` | `/api/sessions/{id}` | 获取会话详情 |
| `DELETE` | `/api/sessions/{id}` | 删除会话 |
| `GET` | `/api/sessions/{id}/messages` | 获取会话历史消息 |
| `POST` | `/api/chat/{id}` | 同步聊天 (非流式) |
| `POST` | `/api/chat/{id}/stream` | **SSE 流式聊天** (核心) |
| `POST` | `/api/files/{id}/upload` | 上传 Office 文档 |
| `GET` | `/api/files/{id}/list` | 列出会话文件 |
| `GET` | `/api/files/{id}/preview/{fid}` | 文档实时预览页面 |
| `GET` | `/api/files/{id}/download/{fid}` | 下载文件 |
| `DELETE` | `/api/files/{id}/{fid}` | 删除文件 |

### SSE 事件格式

流式聊天 (`/api/chat/{id}/stream`) 使用 Server-Sent Events：

```
event: text
data: {"text": "好的，我先来查看文档内容…"}

event: tool_call
data: {"count": 1}

event: text
data: {"text": "已成功修改第三段。"}

event: done
data:
```

---

## 技术决策

| 决策点 | 选择 | 原因 |
|--------|------|------|
| **后端框架** | FastAPI | 异步原生支持、自动 OpenAPI 文档、SSE/WebSocket 一等公民 |
| **AI 模型** | DeepSeek (deepseek-chat → v4-flash) | OpenAI 兼容 API，支持 function calling，高性价比 |
| **前端框架** | React 19 + Vite | Hooks + SSE 流式渲染，Vite HMR 热更新 |
| **文档引擎** | OfficeCLI v1.0.102 (subprocess) | C# 单二进制，零依赖，自动检测文件格式，JSON 输出 |
| **文档预览** | OfficeCLI watch + iframe | 实时 HTML 渲染，自动刷新，Excel 支持单元格编辑 |
| **会话存储** | SQLite + aiosqlite | 零配置、单文件、异步支持，后期可无缝迁 PostgreSQL |
| **AI 协议** | OpenAI function calling → subprocess | LLM 生成 function call，后端转为 OfficeCLI 命令执行 |
| **流式协议** | SSE (Server-Sent Events) | 标准 HTTP 流式，逐字推送 + tool_call 事件 |
| **部署** | 本地 MVP + Docker 预留 | 架构预留容器化和多用户扩展点 |

---

## 工作流程

1. **新建会话** — 点击 ＋ 按钮创建会话
2. **上传文档** — 拖拽 `.docx`/`.xlsx`/`.pptx` 文件到侧栏上传区
3. **发起对话** — 在聊天框输入自然语言指令
4. **AI 执行** — DeepSeek 通过 function call 调用 `officecli_run`，后端自动规范化命令格式、解析文件路径
5. **流式返回** — SSE 实时推送文本 + tool_call 事件，前端展示操作过程
6. **实时预览** — 点击文件名，自动启动 OfficeCLI watch，前端 iframe 直接渲染
7. **迭代修改** — 同一会话内持续对话，AI 记住完整上下文

> **提示**：可以先让 AI "查看这个文档的结构" 了解文档内容，再提出具体修改需求。

---

## 已验证功能

- [x] DeepSeek API 连通 + function calling（v4-flash 模型）
- [x] OfficeCLI v1.0.102 命令执行（view/get/set/add/remove/validate/watch）
- [x] 文件上传 + AI 读取文档内容
- [x] SSE 流式聊天 + tool_call 事件推送
- [x] 多轮对话 + 历史会话切换 + SQLite 持久化
- [x] OfficeCLI watch 实时预览（独立端口，前端 iframe）
- [x] 前端生产打包（Vite build，~208KB JS + ~11KB CSS）

## 扩展路线

- [ ] 用户认证与多用户隔离
- [ ] WebSocket 替代 SSE (双向通信，支持中断)
- [ ] Excel 前端交互增强 (单元格编辑、公式预览)
- [ ] 文档版本历史
- [ ] PostgreSQL 迁移 (多用户并发)
- [ ] 多模型后端可切换

---

## 许可

MIT License

---

🤖 由 [Claude Code](https://claude.com/claude-code) 协助构建
