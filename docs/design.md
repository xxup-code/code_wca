# WCA 设计文档

> 版本: 0.1.0 | 日期: 2026-06-01

---

## 1. 设计目标

WCA (Web Office Agent) 旨在将 AI 大模型的自然语言理解能力与 OfficeCLI 的文档操作能力结合，为用户提供一个**浏览器中的 Office 文档 AI 助手**。

### 1.1 核心用户故事

- 用户上传一份 Word 文档，说"把本文翻译成英文"，系统自动完成整篇翻译
- 用户上传一份 Excel 表格，说"在第三行后插入一行并计算合计"，系统自动插入行并填入公式
- 用户上传一份 PPT，说"把第二页的图表颜色改为蓝色调"，系统自动修改图表样式
- 用户在同一个会话中继续提修改建议，AI 理解上下文进行迭代修改

### 1.2 非目标

- 不是 Google Docs / Office 365 的替代品 — 不做完整的在线编辑器
- 不是多人协同编辑工具 — 单用户单会话
- 不替代 OfficeCLI — OfficeCLI 是底层引擎，WCA 是面向最终用户的 Web UI

---

## 2. 系统架构

### 2.1 三层架构

```
┌──────────────────────────────────────────────────────┐
│                     展示层 (React)                     │
│  ┌──────────┐  ┌──────────────┐  ┌────────────────┐  │
│  │ SessionList│  │   Chat       │  │ DocumentPreview│  │
│  │ (会话列表) │  │ (对话面板)   │  │ (文档预览iframe)│  │
│  └──────────┘  └──────────────┘  └────────────────┘  │
├──────────────────────────────────────────────────────┤
│                     服务层 (FastAPI)                   │
│  ┌──────────┐  ┌──────────────┐  ┌────────────────┐  │
│  │ Sessions │  │  LLMAgent   │  │  FileManager   │  │
│  │  Router  │  │ (func call) │  │  (upload/dl)   │  │
│  └──────────┘  └──────┬───────┘  └────────────────┘  │
│                       │                               │
│              ┌────────▼────────┐                      │
│              │  OfficeCLI      │                      │
│              │  (subprocess)   │                      │
│              └─────────────────┘                      │
├──────────────────────────────────────────────────────┤
│                     数据层                             │
│  ┌──────────┐  ┌──────────────┐  ┌────────────────┐  │
│  │  SQLite  │  │  File System │  │  DeepSeek API │  │
│  │(会话/消息)│  │  (uploads/)  │  │  (external)   │  │
│  └──────────┘  └──────────────┘  └────────────────┘  │
└──────────────────────────────────────────────────────┘
```

### 2.2 数据流 (一次典型对话)

```
User: "把第一段翻译成英文"
  │
  ▼
[1] React → POST /api/chat/{id}/stream  {"message": "把第一段翻译成英文"}
  │
  ▼
[2] FastAPI → save user message (SQLite)
  │
  ▼
[3] FastAPI → load history + files → build system prompt
  │
  ▼
[4] LLM Agent → DeepSeek API (stream=true, tools=[officecli_run])
  │
  ├─► DeepSeek decides: need to read document first
  │   → function_call: officecli_run(["docx","view","text","report.docx","--json"])
  │
  ▼
[5] WCA → subprocess: officecli docx view text report.docx --json
  │   → returns document text content
  │
  ▼
[6] LLM Agent → DeepSeek API (continue with tool_result)
  │
  ├─► DeepSeek reads content, plans edit
  │   → function_call: officecli_run(["docx","get","report.docx","/document/paragraph[1]","--json"])
  │   → function_call: officecli_run(["docx","set","report.docx","/document/paragraph[1]/run[1]","English text...","--json"])
  │
  ▼
[7] WCA → subprocess: execute edits
  │
  ▼
[8] DeepSeek → final text response: "已将第一段翻译为英文。"
  │
  ▼
[9] FastAPI → SSE events → React renders streaming text
  │
  ▼
[10] FastAPI → save assistant message (SQLite)
```

### 2.3 OfficeCLI 三层模型

OfficeCLI 提供三个抽象层次，LLM Agent 根据任务复杂度自动选择：

| 层次 | 命令 | 用途 | 示例 |
|------|------|------|------|
| **L1** Semantic | `view text/html/outline/stats/issues` | 语义视图，快速了解文档 | `docx view text report.docx --json` |
| **L2** DOM | `get/query/set/add/remove/move/swap` | 结构化元素操作 | `docx get report.docx /document/paragraph[1] --json` |
| **L3** Raw XML | `raw/raw-set/add-part/validate` | 直接 XPath 操作 | `docx raw report.docx //w:p --json` |

Agent 的工作流原则：
1. **L1 先行** — 永远先 `view` 了解文档全貌
2. **L2 主力** — 大部分编辑任务用 DOM 路径完成
3. **L3 兜底** — 复杂或非标操作用 XML 层

---

## 3. 关键模块设计

### 3.1 LLM Agent (`agent/llm_client.py`)

```
LLMAgent
├── client: AsyncOpenAI (DeepSeek endpoint)
├── model: str (e.g., "deepseek-chat")
├── ocli: OfficeCLI (subprocess wrapper)
│
├── chat_stream() → AsyncGenerator[str]  # SSE 流式对话
├── chat_sync()   → str                  # 同步对话 (标题生成等)
└── _execute_tool_call()                 # function call 执行
```

**Function 定义**：`officecli_run` — 唯一的 function，参数为 OfficeCLI 命令行参数数组。DeepSeek 通过 OpenAI-compatible function calling 获得完整的 OfficeCLI 能力。

**命令规范化**：LLM 可能生成错误格式（如 `docx read file.docx`），`_normalize_args()` 负责：

- 剥离多余的 officecli/docx/xlsx/pptx 前缀
- 翻译自然语言动词（read→view, write→set）
- 重排参数为 OfficeCLI v1.0.102 格式：`verb <file> [args...]`
- 解析裸文件名为 uploads/ 目录下的完整路径

**文档预览**：`officecli watch <file> --port N` 启动独立 HTTP 服务器（HTML 渲染）。
后端 preview API 返回 watch URL，前端 iframe 直接加载，无需嵌套 iframe。

**System Prompt** 引导 Agent 遵循 Read → Plan → Edit → Validate 四步工作流。

### 3.2 会话管理 (`sessions/`)

```
SessionModel (id, title, created_at, updated_at)
  ├── MessageModel[] (id, session_id, role, content, tool_calls, created_at)
  └── FileModel[] (id, session_id, original_name, stored_path, doc_type, size_bytes)
```

- 每个会话有多条消息和多份文件
- 消息按时间顺序排列，前端加载历史时用于构建对话上下文
- 文件与会话关联，Agent 在 system prompt 中接收文件路径信息

### 3.3 文档预览 (`routes/files.py` → `DocumentPreview.tsx`)

预览采用 OfficeCLI 的 `watch` 模式：

```
1. 用户点击文件列表中的文件名
2. 前端请求 GET /api/files/{sessionId}/preview/{fileId}
3. 后端检查 OfficeCLI watch 进程是否已启动
   - 如果未启动：await ocli.watch(doc_type, file_path, port)
   - 如果已启动：复用已有进程
4. 后端返回 HTML 页面，内含 <iframe src="http://127.0.0.1:{port}">
5. 前端 DocumentPreview 组件用 iframe 嵌入此页面
```

**端口分配**：`port = WCA_OFFICECLI_WATCH_PORT_BASE + hash(file_id) % 1000`

**进程生命周期**：watch 进程由 asyncio subprocess 管理，会话关闭或服务停止时终止。

---

## 4. 前端组件树

```
App
├── Sidebar
│   ├── SessionList
│   │   ├── SessionItem[] (点击切换, 悬停显示删除按钮)
│   │   └── NewSessionButton
│   └── FileUpload (活跃会话时显示)
│       ├── FileDropZone (拖拽上传)
│       └── FileItem[] (点击预览, 删除按钮)
├── MainArea
│   └── Chat (或空状态提示)
│       ├── MessageList
│       │   └── MessageBubble[] (user/assistant/tool)
│       └── ChatInput (textarea + send button)
└── PreviewPanel (选中文件时显示)
    └── DocumentPreview
        ├── Header (文件名 + 弹出链接)
        └── iframe → OfficeCLI watch HTML
```

**布局**：三栏响应式 — 侧栏 300px 固定 | 聊天区 弹性 | 预览面板 50% 宽度 (选中文件时显示)

---

## 5. API 设计决策

### 5.1 SSE vs WebSocket

首版使用 **SSE** (Server-Sent Events)：
- **理由**：单向后端→前端，足够满足流式聊天。实现简单，HTTP 兼容，无需额外库
- **后续**：需要中断 Agent 操作时迁到 WebSocket

### 5.2 Tool 调用可视化

当前版本 Agent 的 tool 调用通过 SSE `event: tool_call` 事件通知前端。前端在聊天界面展示 "Agent 正在操作文档…" 状态。

完整实现（后续）应该展示每个 tool 调用的具体内容和结果。

---

## 6. 安全考量

- **API Key**：通过环境变量注入，不进入代码仓库
- **文件上传**：限制 `.docx/.xlsx/.pptx/.csv` 类型，限制大小
- **路径遍历**：stored_path 使用 UUID 前缀，不信任用户输入的文件名
- **OfficeCLI 子进程**：参数为服务器端构建，不直接拼接用户输入
- **CORS**：生产环境限制到前端域名

---

## 7. 项目约定

| 约定 | 说明 |
|------|------|
| 语言 | Python 3.12+, TypeScript 5.7+, 注释使用双语 (中/英) |
| 格式化 | Python: ruff, TypeScript: Prettier |
| 包管理 | Python: uv, Node.js: npm |
| 端口 | 后端 8000, 前端 5173 (非 80/443 默认端口) |
| 分支策略 | main 分支保持可运行，功能开发在 feature 分支 |
