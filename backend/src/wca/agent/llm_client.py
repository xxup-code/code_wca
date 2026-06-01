"""DeepSeek API client with OfficeCLI tool definitions.

Uses the OpenAI-compatible SDK to call DeepSeek. The agent is given
OfficeCLI commands as tools so the LLM can autonomously read, edit,
and validate documents.
"""

from __future__ import annotations

import json
import logging
from collections.abc import AsyncGenerator
from pathlib import Path

from openai import AsyncOpenAI
from openai.types.chat import (
    ChatCompletionMessageParam,
    ChatCompletionToolParam,
)

from wca.config import settings
from wca.office.officecli import OCliResult, get_ocli

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Tool definitions — exposed to DeepSeek as OpenAI function-calling tools
# ---------------------------------------------------------------------------

OFFICE_TOOLS: list[ChatCompletionToolParam] = [
    {
        "type": "function",
        "function": {
            "name": "officecli_run",
            "description": (
                "Execute an OfficeCLI command. OfficeCLI is a CLI tool for reading, "
                "editing, and automating Word (.docx), Excel (.xlsx), and PowerPoint "
                "(.pptx) files. Use --json for structured output.\n\n"
                "Three layers:\n"
                "  L1 (view): semantic views — e.g. `docx view text file.docx --json`\n"
                "  L2 (DOM): element CRUD — e.g. `docx get file.docx /document/paragraph[1] --json`\n"
                "  L3 (raw): raw XML — e.g. `docx raw file.docx //w:p --json`\n\n"
                "Common commands:\n"
                "  View:  `{docx|xlsx|pptx} view {text|annotated|outline|stats|issues|html} <file> [--json]`\n"
                "  Get:   `{docx|xlsx|pptx} get <file> <path> [--json]`\n"
                "  Set:   `{docx|xlsx|pptx} set <file> <path> <value> [--json]`\n"
                "  Add:   `{docx|xlsx|pptx} add <file> <parent-path> <element-json> [--json]`\n"
                "  Remove:`{docx|xlsx|pptx} remove <file> <path> [--json]`\n"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "args": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "OfficeCLI arguments, e.g. ['docx', 'view', 'text', 'report.docx', '--json']",
                    },
                },
                "required": ["args"],
            },
        },
    },
]


def doc_type_from_filename(filename: str) -> str:
    """Guess the OfficeCLI document type from a filename extension."""
    ext = Path(filename).suffix.lower()
    if ext in (".docx", ".doc"):
        return "docx"
    if ext in (".xlsx", ".xls"):
        return "xlsx"
    if ext in (".pptx", ".ppt"):
        return "pptx"
    msg = f"Unsupported file extension: {ext}"
    raise ValueError(msg)


# ---------------------------------------------------------------------------
# System prompt
# ---------------------------------------------------------------------------

SYSTEM_PROMPT = """\
You are a Web Office Agent — an AI assistant that helps users edit Office documents
(Word .docx, Excel .xlsx, PowerPoint .pptx).

Your workflow:
1. Understand the user's intent — what do they want to change/create in the document?
2. Use `officecli_run` to read the current document state (view, get).
3. Plan the edits needed.
4. Execute edits via `officecli_run` (set, add, remove).
5. Validate the result with `officecli_run validate`.
6. Summarize what you changed in the user's language.

Guidelines:
- Always read before writing — view the document or get the target element first.
- Use --json flag whenever available for parseable output.
- Be precise with element paths (e.g., /document/paragraph[1]/run[1]).
- If the user asks for something outside document editing, briefly explain your scope.
- Respond in the same language the user used (Chinese → Chinese, English → English).
"""


# ---------------------------------------------------------------------------
# Client
# ---------------------------------------------------------------------------

class LLMAgent:
    """Manages a DeepSeek conversation with OfficeCLI tool use capability."""

    def __init__(self) -> None:
        self.client: AsyncOpenAI = AsyncOpenAI(
            api_key=settings.deepseek_api_key,
            base_url=settings.deepseek_base_url,
        )
        self.model: str = settings.deepseek_model
        self.max_tokens: int = settings.deepseek_max_tokens
        self.ocli = get_ocli()

    async def _execute_tool_call(
        self, tool_call_id: str, function_name: str, function_args: str
    ) -> dict[str, object]:
        """Execute a single tool call and return the result dict."""
        try:
            args_dict = json.loads(function_args)
            args_list: list[str] = args_dict.get("args", [])
        except (json.JSONDecodeError, TypeError):
            return {
                "tool_call_id": tool_call_id,
                "role": "tool",
                "content": "Invalid tool input: args must be a list of strings.",
            }

        result: OCliResult = await self.ocli.run(*args_list)
        output = result.stdout or result.stderr
        if not result.ok and not output:
            output = result.error

        return {
            "tool_call_id": tool_call_id,
            "role": "tool",
            "content": output,
        }

    async def chat_stream(
        self,
        messages: list[dict[str, str]],
        session_files: dict[str, str] | None = None,
    ) -> AsyncGenerator[str, None]:
        """Stream a conversation turn with DeepSeek, handling tool calls.

        Yields SSE-formatted strings:
            "event: text\ndata: <chunk>\n\n"
            "event: tool_call\ndata: <json>\n\n"
            "event: done\ndata: \n\n"
        """
        # Build system prompt with file context
        system = SYSTEM_PROMPT
        if session_files:
            files_list = "\n".join(
                f"  - {name} ({doc_type_from_filename(name)})"
                for name in session_files
            )
            system += (
                f"\n\nCurrent session files (use these paths in your commands):\n"
                f"{files_list}"
            )

        # Build conversation messages for OpenAI-compatible API
        api_messages: list[ChatCompletionMessageParam] = [
            {"role": "system", "content": system},
        ]
        for m in messages:
            api_messages.append({
                "role": m["role"],  # type: ignore[typeddict-item]
                "content": m["content"],
            })

        max_rounds = 5

        try:
            for _round in range(max_rounds):
                stream = await self.client.chat.completions.create(
                    model=self.model,
                    messages=api_messages,
                    max_tokens=self.max_tokens,
                    tools=OFFICE_TOOLS,
                    stream=True,
                )

                # Accumulate streaming deltas
                collected_content = ""
                collected_tool_calls: dict[int, dict[str, object]] = {}

                async for chunk in stream:
                    delta = chunk.choices[0].delta if chunk.choices else None
                    if delta is None:
                        continue

                    # Text content
                    if delta.content:
                        collected_content += delta.content
                        yield f"event: text\ndata: {json.dumps({'text': delta.content})}\n\n"

                    # Tool call deltas (indexed by tool call index)
                    if delta.tool_calls:
                        for tc_delta in delta.tool_calls:
                            idx = tc_delta.index
                            if idx not in collected_tool_calls:
                                collected_tool_calls[idx] = {
                                    "id": tc_delta.id or "",
                                    "function": {"name": "", "arguments": ""},
                                }
                            entry = collected_tool_calls[idx]
                            if tc_delta.id:
                                entry["id"] = tc_delta.id  # type: ignore[union-attr]
                            if tc_delta.function:
                                if tc_delta.function.name:
                                    entry["function"]["name"] += tc_delta.function.name  # type: ignore[index, union-attr]
                                if tc_delta.function.arguments:
                                    entry["function"]["arguments"] += tc_delta.function.arguments  # type: ignore[index, union-attr]

                # If the model wants to call tools
                if collected_tool_calls:
                    tool_count = len(collected_tool_calls)
                    yield f"event: tool_call\ndata: {json.dumps({'count': tool_count})}\n\n"

                    # Add the assistant message (with tool_calls) to history
                    assistant_msg: dict[str, object] = {
                        "role": "assistant",
                        "content": collected_content or None,
                        "tool_calls": [
                            {
                                "id": tc["id"],
                                "type": "function",
                                "function": tc["function"],
                            }
                            for tc in collected_tool_calls.values()
                        ],
                    }
                    api_messages.append(assistant_msg)  # type: ignore[arg-type]

                    # Execute each tool call and add results
                    for tc in collected_tool_calls.values():
                        tool_result = await self._execute_tool_call(
                            str(tc["id"]),
                            str(tc["function"]["name"]),  # type: ignore[index]
                            str(tc["function"]["arguments"]),  # type: ignore[index]
                        )
                        api_messages.append({  # type: ignore[arg-type]
                            "role": "tool",
                            "tool_call_id": str(tc["id"]),
                            "content": str(tool_result["content"]),
                        })

                    # Continue loop — model will process tool results
                    continue

                # No tool calls — this is the final text response
                break

        except Exception:
            logger.exception("Unexpected error in chat_stream")
            yield f"event: error\ndata: {json.dumps({'error': 'AI service error'})}\n\n"

        yield "event: done\ndata: \n\n"

    async def chat_sync(
        self,
        messages: list[dict[str, str]],
        session_files: dict[str, str] | None = None,
    ) -> str:
        """Non-streaming chat for session titles / summaries."""
        system = SYSTEM_PROMPT
        if session_files:
            files_list = "\n".join(
                f"  - {name} ({doc_type_from_filename(name)})"
                for name in session_files
            )
            system += f"\n\nCurrent session files:\n{files_list}"

        api_messages: list[ChatCompletionMessageParam] = [
            {"role": "system", "content": system},
        ]
        for m in messages:
            api_messages.append({
                "role": m["role"],  # type: ignore[typeddict-item]
                "content": m["content"],
            })

        try:
            response = await self.client.chat.completions.create(
                model=self.model,
                messages=api_messages,
                max_tokens=1024,
            )
            choice = response.choices[0] if response.choices else None
            if choice and choice.message.content:
                return choice.message.content
            return "No response."
        except Exception as e:
            logger.error("DeepSeek API error: %s", e)
            return f"Error: {e}"


# Module-level singleton
_agent: LLMAgent | None = None


def get_agent() -> LLMAgent:
    global _agent
    if _agent is None:
        _agent = LLMAgent()
    return _agent
