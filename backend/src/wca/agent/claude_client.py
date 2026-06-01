"""Claude API client with OfficeCLI tool definitions.

Uses the Anthropic Python SDK. The agent is given OfficeCLI commands
as tools so Claude can autonomously read, edit, and validate documents.
"""

from __future__ import annotations

import json
import logging
from collections.abc import AsyncGenerator
from dataclasses import dataclass
from pathlib import Path

from anthropic import (
    Anthropic,
    AsyncAnthropic,
    APIStatusError,
    APITimeoutError,
)
from anthropic.types import Message, MessageStreamEvent, TextBlock, ToolUseBlock

from wca.config import settings
from wca.office.officecli import OCliResult, get_ocli

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Tool definitions — exposed to Claude as callable officecli operations
# ---------------------------------------------------------------------------

OFFICE_TOOLS = [
    {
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
            "  Validate: `{docx|xlsx|pptx} validate <file> [--json]`\n"
        ),
        "input_schema": {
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

@dataclass
class ToolResult:
    """The result of executing an OfficeCLI tool call."""
    tool_use_id: str
    args: list[str]
    output: str
    is_error: bool = False


class ClaudeAgent:
    """Manages a Claude conversation with OfficeCLI tool use capability."""

    def __init__(self) -> None:
        self.client: AsyncAnthropic = AsyncAnthropic(api_key=settings.anthropic_api_key)
        self.model: str = settings.anthropic_model
        self.max_tokens: int = settings.anthropic_max_tokens
        self.ocli = get_ocli()

    async def run_tool(self, tool_use: ToolUseBlock) -> ToolResult:
        """Execute an officecli_run tool call and return the result."""
        try:
            args: list[str] = tool_use.input.get("args", [])  # type: ignore[assignment]
        except Exception:
            return ToolResult(
                tool_use_id=tool_use.id,
                args=[],
                output="Invalid tool input: args must be a list of strings.",
                is_error=True,
            )

        result: OCliResult = await self.ocli.run(*args)
        return ToolResult(
            tool_use_id=tool_use.id,
            args=args,
            output=result.stdout or result.stderr,
            is_error=not result.ok,
        )

    async def chat_stream(
        self,
        messages: list[dict[str, str]],
        session_files: dict[str, str] | None = None,
    ) -> AsyncGenerator[str, None]:
        """Stream a conversation turn with Claude, handling tool calls automatically.

        Yields SSE-formatted strings:
            "event: text\ndata: <chunk>\n\n"
            "event: tool_call\ndata: <json>\n\n"
            "event: done\ndata: \n\n"

        Parameters
        ----------
        messages : list of {"role": "user"|"assistant", "content": "..."}
        session_files : optional dict of filename -> filepath for context
        """
        # Convert our simple message format to Anthropic's API format
        anthropic_messages: list[dict[str, object]] = []
        for m in messages:
            anthropic_messages.append({"role": m["role"], "content": m["content"]})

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

        try:
            # First request
            stream = await self.client.messages.create(
                model=self.model,
                max_tokens=self.max_tokens,
                system=system,
                messages=anthropic_messages,  # type: ignore[arg-type]
                tools=OFFICE_TOOLS,
                stream=True,
            )

            # Collect content blocks as they stream in
            content_blocks: list[dict[str, object]] = []
            current_text = ""
            tool_uses: list[dict[str, object]] = []

            async for event in stream:  # type: ignore[attr-defined]
                if event.type == "content_block_start":
                    block = event.content_block
                    if block.type == "text":
                        current_text = ""
                        content_blocks.append({"type": "text", "text": ""})
                    elif block.type == "tool_use":
                        tool_block = {
                            "type": "tool_use",
                            "id": block.id,
                            "name": block.name,
                            "input": {},
                        }
                        content_blocks.append(tool_block)
                        tool_uses.append(tool_block)

                elif event.type == "content_block_delta":
                    delta = event.delta
                    if hasattr(delta, "text") and delta.text:
                        yield f"event: text\ndata: {json.dumps({'text': delta.text})}\n\n"
                    elif hasattr(delta, "input_json") and delta.input_json:
                        pass  # accumulate in content_block_stop

                elif event.type == "content_block_stop":
                    # Finalize the last block
                    pass

                elif event.type == "message_delta":
                    pass  # usage info, etc.

                elif event.type == "message_stop":
                    pass  # end of stream

            # After stream completes, process any tool calls
            # Reconstruct the message from streamed content
            # （注：简化的流处理——完整实现需要逐块累积 tool_use input_json）
            # For now, we handle tool calls in a second non-streaming pass

            # If there were tool_use blocks, make a follow-up call
            if tool_uses:
                yield f"event: tool_call\ndata: {json.dumps({'count': len(tool_uses)})}\n\n"
                # Re-send with a non-streaming request to get full tool_use blocks
                await self._handle_tool_loop(anthropic_messages, system, tool_uses)

        except APITimeoutError:
            yield f"event: error\ndata: {json.dumps({'error': 'Claude API timeout'})}\n\n"
        except APIStatusError as e:
            yield f"event: error\ndata: {json.dumps({'error': f'Claude API error: {e.status_code} {e.message}'})}\n\n"
        except Exception:
            logger.exception("Unexpected error in chat_stream")
            yield f"event: error\ndata: {json.dumps({'error': 'Unexpected error'})}\n\n"

        yield "event: done\ndata: \n\n"

    async def _handle_tool_loop(
        self,
        messages: list[dict[str, object]],
        system: str,
        tool_uses: list[dict[str, object]],
    ) -> None:
        """Handle the tool-use loop (up to 5 rounds). Non-streaming for simplicity."""
        # This is a simplified handler; a full implementation would parse
        # tool_use blocks from a non-streaming response and loop.
        pass  # FIXME: implement full tool loop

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

        anthropic_messages: list[dict[str, object]] = []
        for m in messages:
            anthropic_messages.append({"role": m["role"], "content": m["content"]})

        try:
            response: Message = await self.client.messages.create(
                model=self.model,
                max_tokens=1024,
                system=system,
                messages=anthropic_messages,  # type: ignore[arg-type]
            )

            for block in response.content:
                if isinstance(block, TextBlock):
                    return block.text
            return "No response text."
        except APIStatusError as e:
            logger.error("Claude API error: %s", e)
            return f"Error: {e.message}"


# Module-level singleton
_agent: ClaudeAgent | None = None


def get_agent() -> ClaudeAgent:
    global _agent
    if _agent is None:
        _agent = ClaudeAgent()
    return _agent
