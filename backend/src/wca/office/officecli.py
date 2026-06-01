"""Thin wrapper around the OfficeCLI binary via subprocess.

OfficeCLI reference: https://github.com/iOfficeAI/OfficeCLI
Architecture:
  L1 — semantic views (view text / annotated / outline / stats / issues / html)
  L2 — DOM CRUD    (get / query / set / add / remove / move / swap)
  L3 — raw XML     (raw / raw-set / add-part / validate)

Every command supports --json for deterministic structured output.
"""

from __future__ import annotations

import asyncio
import json
import logging
from dataclasses import dataclass, field
from pathlib import Path

from wca.config import settings

logger = logging.getLogger(__name__)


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


@dataclass
class OCliResult:
    """Result from an OfficeCLI command execution."""
    command: str
    returncode: int
    stdout: str
    stderr: str
    json_data: dict | list | None = None

    @property
    def ok(self) -> bool:
        return self.returncode == 0

    @property
    def error(self) -> str:
        return self.stderr.strip() or ("" if self.ok else f"exit code {self.returncode}")


class OfficeCLI:
    """Async subprocess wrapper for OfficeCLI commands."""

    def __init__(self, binary: str | None = None) -> None:
        self.binary = binary or settings.officecli_path

    async def run(self, *args: str, timeout: float = 60.0) -> OCliResult:
        """Execute an officecli command and return the parsed result.

        Example:
            result = await ocli.run("docx", "view", "text", "report.docx", "--json")
        """
        cmd = [self.binary, *args]
        cmd_str = " ".join(cmd)
        logger.info("Running: %s", cmd_str)

        try:
            proc = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            stdout_bytes, stderr_bytes = await asyncio.wait_for(
                proc.communicate(), timeout=timeout
            )
        except asyncio.TimeoutError:
            logger.error("Command timed out after %.0fs: %s", timeout, cmd_str)
            return OCliResult(
                command=cmd_str, returncode=-1,
                stdout="", stderr=f"Timeout after {timeout}s",
            )
        except FileNotFoundError:
            logger.error("OfficeCLI binary not found: %s", self.binary)
            return OCliResult(
                command=cmd_str, returncode=-1,
                stdout="", stderr=f"Binary not found: {self.binary}",
            )

        stdout = stdout_bytes.decode("utf-8", errors="replace")
        stderr = stderr_bytes.decode("utf-8", errors="replace")

        # Try to parse JSON output
        json_data = None
        if stdout.strip():
            try:
                json_data = json.loads(stdout)
            except json.JSONDecodeError:
                pass  # not JSON — treat as plain text

        return OCliResult(
            command=cmd_str,
            returncode=proc.returncode or 0,
            stdout=stdout,
            stderr=stderr,
            json_data=json_data,
        )

    # ------------------------------------------------------------------
    # Convenience wrappers for common operations
    # ------------------------------------------------------------------

    async def view(
        self, doc_type: str, filepath: str | Path, view_type: str = "html"
    ) -> OCliResult:
        """L1 view: semantic rendering of the document."""
        return await self.run(doc_type, "view", view_type, str(filepath), "--json")

    async def get(
        self, doc_type: str, filepath: str | Path, path: str
    ) -> OCliResult:
        """L2 DOM get: read a specific element by path."""
        return await self.run(doc_type, "get", str(filepath), path, "--json")

    async def set(
        self, doc_type: str, filepath: str | Path, path: str, value: str
    ) -> OCliResult:
        """L2 DOM set: modify a specific element's value."""
        return await self.run(doc_type, "set", str(filepath), path, value, "--json")

    async def add(
        self, doc_type: str, filepath: str | Path, parent_path: str, element_json: str
    ) -> OCliResult:
        """L2 DOM add: insert a new element."""
        return await self.run(
            doc_type, "add", str(filepath), parent_path, element_json, "--json"
        )

    async def remove(
        self, doc_type: str, filepath: str | Path, path: str
    ) -> OCliResult:
        """L2 DOM remove: delete an element by path."""
        return await self.run(doc_type, "remove", str(filepath), path, "--json")

    async def watch(
        self, doc_type: str, filepath: str | Path, port: int,
        host: str | None = None, background: bool = True,
    ) -> asyncio.subprocess.Process | None:
        """Start OfficeCLI watch mode (live HTML preview server).

        Returns the subprocess handle so the caller can .terminate() it later.
        Pass background=False when you want to await it directly.
        """
        host = host or settings.officecli_watch_host
        cmd = [
            self.binary, doc_type, "watch", str(filepath),
            "--port", str(port),
            "--host", host,
        ]
        cmd_str = " ".join(cmd)
        logger.info("Starting watch: %s", cmd_str)

        try:
            proc = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.PIPE,
            )
            # Give it a moment to start
            await asyncio.sleep(1.5)
            return proc
        except FileNotFoundError:
            logger.error("OfficeCLI binary not found: %s", self.binary)
            return None

    async def validate(self, doc_type: str, filepath: str | Path) -> OCliResult:
        """Validate document structure and report issues."""
        return await self.run(doc_type, "validate", str(filepath), "--json")

    async def issues(self, doc_type: str, filepath: str | Path) -> OCliResult:
        """View document issues / warnings."""
        return await self.run(doc_type, "view", "issues", str(filepath), "--json")


# Module-level singleton
_ocli: OfficeCLI | None = None


def get_ocli() -> OfficeCLI:
    global _ocli
    if _ocli is None:
        _ocli = OfficeCLI()
    return _ocli
