"""DeepSeek API client with OfficeCLI tool definitions.

Uses the OpenAI-compatible SDK to call DeepSeek. The agent is given
OfficeCLI commands as tools so the LLM can autonomously read, edit,
and validate documents.
"""

from __future__ import annotations

import json
import logging
from collections.abc import AsyncGenerator

from openai import AsyncOpenAI
from openai.types.chat import (
    ChatCompletionMessageParam,
    ChatCompletionToolParam,
)

from wca.config import settings
from wca.office.officecli import OCliResult, doc_type_from_filename, get_ocli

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
                "Execute an OfficeCLI command to read or edit Office documents.\n"
                "OfficeCLI auto-detects format (docx/xlsx/pptx) from file extension.\n\n"
                "CRITICAL — exact command syntax (args array):\n"
                "  view <file> text [--json]                — read document as plain text\n"
                "  view <file> html [--json]                — view as HTML\n"
                "  view <file> outline [--json]             — show document structure\n"
                "  view <file> issues [--json]              — check document issues\n"
                "  view <file> annotated [--json]           — annotated text view\n"
                "  get <file> <path> [--json]                — read specific element by path\n"
                "  set <file> <path> <value> [--json]        — modify element value\n"
                "  add <file> <parent-path> <json>           — insert new element\n"
                "  remove <file> <path>                       — delete element\n"
                "  validate <file> [--json]                   — validate document structure\n"
                "  help                                       — show command help\n\n"
                "Examples:\n"
                "  args=['view','/path/to/doc.docx','text','--json']\n"
                "  args=['get','/path/to/doc.docx','/body/p[1]','--json']\n"
                "  args=['set','/path/to/doc.docx','/body/p[1]','new text','--json']\n"
                "DO NOT use 'docx'/'xlsx'/'pptx' as subcommands.\n"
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

    @staticmethod
    def _normalize_args(args: list[str]) -> list[str]:
        """Normalize LLM-generated args to valid OfficeCLI command format.

        OfficeCLI v1.0.102 uses: officecli <verb> <file> [args...]
        It auto-detects format from file extension (no docx/xlsx/pptx subcommand).
        """
        if not args:
            return args

        normalized = list(args)

        # Strip leading 'officecli' or 'officecli_run' prefix
        while normalized and normalized[0] in ("officecli", "officecli_run"):
            normalized.pop(0)
        if not normalized:
            return ["help"]

        # Known OfficeCLI verbs
        OC_VERBS = {
            "view", "get", "set", "add", "remove",
            "validate", "raw", "help", "open", "close",
            "watch", "query", "move", "swap", "install",
        }
        # Correct view modes
        VIEW_MODES = {
            "text", "html", "annotated", "outline", "stats", "issues",
            "forms", "svg", "screenshot", "pdf",
        }
        # Map natural-language verbs to real OfficeCLI verbs
        VERB_MAP: dict[str, str] = {
            "read": "view",
            "show": "view",
            "display": "view",
            "write": "set",
            "update": "set",
            "modify": "set",
            "change": "set",
            "delete": "remove",
            "insert": "add",
            "create": "add",
        }
        # Format tokens to remove (OfficeCLI auto-detects from file extension)
        FORMAT_TOKENS = {
            "docx", "xlsx", "pptx", "word", "excel", "ppt", "powerpoint",
        }

        # Step 1: Remove format tokens (docx, xlsx, pptx) — not needed
        normalized = [a for a in normalized if a.lower() not in FORMAT_TOKENS]

        if not normalized:
            return ["help"]

        # Step 2: Map natural-language verbs to real verbs
        if normalized[0] in VERB_MAP:
            logger.info("Normalized command: '%s' -> '%s'", normalized[0], VERB_MAP[normalized[0]])
            normalized[0] = VERB_MAP[normalized[0]]

        # Step 3: If first arg is not a known verb, it might be a file path — prepend 'view'
        if normalized[0] not in OC_VERBS:
            if "." in normalized[0]:
                # Looks like a file path — default to 'view' for reading
                normalized.insert(0, "view")
            else:
                # Unknown — just try help
                normalized = ["help"]

        # Step 4: For 'view', ensure correct arg order: view <file> <mode> [flags]
        if normalized[0] == "view" and len(normalized) >= 2:
            # Find the file path (contains a dot extension) and view mode
            file_idx = -1
            mode_idx = -1
            for i, a in enumerate(normalized[1:], start=1):
                if a in VIEW_MODES:
                    mode_idx = i
                elif "." in a and a not in VIEW_MODES and not a.startswith("-"):
                    if file_idx == -1:
                        file_idx = i

            # Reorder: view <file> <mode> [rest]
            result = ["view"]
            if file_idx >= 0:
                result.append(normalized[file_idx])
            if mode_idx >= 0:
                result.append(normalized[mode_idx])
            elif file_idx >= 0:
                # No mode specified — default to 'text' after the file
                result.append("text")

            # Append remaining flags/elements not already included
            for i, a in enumerate(normalized[1:], start=1):
                if i == file_idx or i == mode_idx:
                    continue
                if a in VIEW_MODES and mode_idx < 0:
                    continue  # already added default 'text'
                if a not in ("view",) and a not in VIEW_MODES:
                    result.append(a)
                elif a != "view" and a not in VIEW_MODES:
                    result.append(a)

            # Remove duplicate consecutive entries
            deduped = [result[0]]
            for i in range(1, len(result)):
                if result[i] != result[i - 1]:
                    deduped.append(result[i])
            return deduped

        # Step 5: Remove duplicate consecutive args (for non-view commands)
        deduped = [normalized[0]]
        for i in range(1, len(normalized)):
            if normalized[i] != normalized[i - 1] or normalized[i].startswith("-"):
                deduped.append(normalized[i])
        normalized = deduped

        return normalized

    def _resolve_file_path(self, args: list[str]) -> list[str]:
        """Resolve bare filenames to full paths in the uploads directory."""
        from wca.config import settings

        resolved = list(args)
        upload_dir = str(settings.upload_path)

        # Look for file path arguments (those containing a doc extension or no slashes)
        for i, arg in enumerate(resolved):
            # Skip flags, format names, verbs, view types, and DOM paths
            if arg.startswith("-"):
                continue
            if arg in {"docx", "xlsx", "pptx", "word", "excel", "ppt", "powerpoint"}:
                continue
            if arg in {"view", "get", "set", "add", "remove",
                       "text", "html", "annotated", "outline", "stats", "issues",
                       "validate", "raw", "help", "open", "close", "watch"}:
                continue
            if arg.startswith("/"):  # DOM path like /document/paragraph[1]
                continue

            # If it looks like a filename (has extension, no dir separators)
            if "." in arg and "/" not in arg and "\\" not in arg:
                full_path = f"{upload_dir}/{arg}"
                import os
                if os.path.exists(full_path):
                    resolved[i] = full_path
                    logger.info("Resolved path: %s -> %s", arg, full_path)
                else:
                    # Try to find any file matching the name in uploads
                    for fname in os.listdir(upload_dir):
                        if fname.endswith("_" + arg):
                            resolved[i] = f"{upload_dir}/{fname}"
                            logger.info("Resolved via suffix: %s -> %s", arg, resolved[i])
                            break

        return resolved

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

        # Normalize commands (fix common LLM mistakes)
        args_list = self._normalize_args(args_list)
        # Resolve bare filenames to full upload paths
        args_list = self._resolve_file_path(args_list)

        logger.info("Executing officecli: %s", " ".join(args_list))

        result: OCliResult = await self.ocli.run(*args_list)
        output = result.stdout or result.stderr
        if not result.ok and not output:
            output = result.error

        # If the command failed, include helpful hint
        if not result.ok and output:
            output = (
                f"Command failed (exit {result.returncode}):\n{output}\n\n"
                f"Hint: Use 'officecli help' to see available commands. "
                f"For viewing documents, try: docx view text <file>"
            )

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
                f'  {doc_type_from_filename(orig)}: {path}   (original: {orig})'
                for orig, path in session_files.items()
            )
            system += (
                f"\n\n## Session Files\n"
                f"Use these EXACT file paths in officecli commands:\n"
                f"{files_list}\n"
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
                    # Build tool call summaries for frontend display
                    tool_summaries: list[str] = []
                    for tc in collected_tool_calls.values():
                        fn_name = str(tc["function"]["name"])  # type: ignore[index]
                        try:
                            args_parsed = json.loads(str(tc["function"]["arguments"]))  # type: ignore[index]
                            args_list = args_parsed.get("args", [])
                            # Join args into a readable command (skip --json flag for display)
                            display_args = " ".join(a for a in args_list if a != "--json")
                            cmd_summary = f"officecli {display_args}"[:80]
                        except Exception:
                            cmd_summary = fn_name
                        tool_summaries.append(cmd_summary)

                    yield f"event: tool_call\ndata: {json.dumps({'count': len(tool_summaries), 'commands': tool_summaries})}\n\n"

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
        """Non-streaming chat with tool calling support (max 5 rounds)."""
        system = SYSTEM_PROMPT
        if session_files:
            files_list = "\n".join(
                f'  {doc_type_from_filename(orig)}: {path}   (original: {orig})'
                for orig, path in session_files.items()
            )
            system += (
                f"\n\n## Session Files\n"
                f"Use these EXACT file paths in officecli commands:\n"
                f"{files_list}\n"
            )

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
                response = await self.client.chat.completions.create(
                    model=self.model,
                    messages=api_messages,
                    max_tokens=self.max_tokens,
                    tools=OFFICE_TOOLS,
                )
                choice = response.choices[0] if response.choices else None
                if choice is None:
                    return "No response."

                msg = choice.message

                # If the model wants to call tools
                if msg.tool_calls:
                    # Add assistant message with tool_calls
                    tool_call_entries = [
                        {
                            "id": tc.id,
                            "type": "function",
                            "function": {
                                "name": tc.function.name,
                                "arguments": tc.function.arguments,
                            },
                        }
                        for tc in msg.tool_calls
                    ]
                    api_messages.append({  # type: ignore[arg-type]
                        "role": "assistant",
                        "content": msg.content or None,
                        "tool_calls": tool_call_entries,
                    })

                    # Execute each tool call
                    for tc in msg.tool_calls:
                        tool_result = await self._execute_tool_call(
                            tc.id, tc.function.name, tc.function.arguments,
                        )
                        api_messages.append({  # type: ignore[arg-type]
                            "role": "tool",
                            "tool_call_id": tc.id,
                            "content": str(tool_result["content"]),
                        })

                    # Continue loop — model processes results next round
                    continue

                # Final text response
                if msg.content:
                    return msg.content
                return "No response text."

            return "Reached maximum tool call rounds without final response."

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
