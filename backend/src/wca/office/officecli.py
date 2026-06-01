"""Thin wrapper around the OfficeCLI binary via subprocess.

OfficeCLI v1.0.102 reference: https://github.com/iOfficeAI/OfficeCLI
Command format: officecli <verb> <file> [args...]
OfficeCLI auto-detects format from file extension (no docx/xlsx/pptx prefix).
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
from dataclasses import dataclass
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
    """Async subprocess wrapper for OfficeCLI commands.

    All commands use the OfficeCLI v1.0.102 format:
      officecli <verb> <file> [args...]
    """

    # Track running watch processes: file_path -> (process, port)
    _watches: dict[str, tuple[asyncio.subprocess.Process, int]] = {}

    def __init__(self, binary: str | None = None) -> None:
        self.binary = binary or settings.officecli_path

    async def run(self, *args: str, timeout: float = 60.0) -> OCliResult:
        """Execute an officecli command and return the parsed result.

        Example:
            result = await ocli.run("view", "report.docx", "text", "--json")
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

        json_data = None
        if stdout.strip():
            try:
                json_data = json.loads(stdout)
            except json.JSONDecodeError:
                pass

        return OCliResult(
            command=cmd_str,
            returncode=proc.returncode or 0,
            stdout=stdout,
            stderr=stderr,
            json_data=json_data,
        )

    # ------------------------------------------------------------------
    # Convenience wrappers — OfficeCLI v1.0.102 format
    # ------------------------------------------------------------------

    async def view(self, filepath: str | Path, mode: str = "text") -> OCliResult:
        """View document content: officecli view <file> <mode>"""
        return await self.run("view", str(filepath), mode, "--json")

    async def get(self, filepath: str | Path, path: str) -> OCliResult:
        """Read DOM element: officecli get <file> <path>"""
        return await self.run("get", str(filepath), path, "--json")

    async def set(self, filepath: str | Path, path: str, value: str) -> OCliResult:
        """Modify DOM element: officecli set <file> <path> <value>"""
        return await self.run("set", str(filepath), path, value, "--json")

    async def add(self, filepath: str | Path, parent_path: str, element_json: str) -> OCliResult:
        """Insert element: officecli add <file> <parent-path> <json>"""
        return await self.run("add", str(filepath), parent_path, element_json, "--json")

    async def remove(self, filepath: str | Path, path: str) -> OCliResult:
        """Delete element: officecli remove <file> <path>"""
        return await self.run("remove", str(filepath), path, "--json")

    async def validate(self, filepath: str | Path) -> OCliResult:
        """Validate document: officecli validate <file>"""
        return await self.run("validate", str(filepath), "--json")

    async def watch(
        self, filepath: str | Path, port: int | None = None,
    ) -> tuple[asyncio.subprocess.Process, int] | None:
        """Start OfficeCLI watch mode (live HTML preview server).

        Returns (process, port) or None on failure.
        Reuses an existing watch process for the same file if already running.
        """
        fpath = str(filepath)

        # Reuse existing watch
        if fpath in self._watches:
            proc, existing_port = self._watches[fpath]
            if proc.returncode is None:  # still running
                logger.info("Reusing existing watch on port %d", existing_port)
                return proc, existing_port
            # Dead process — remove
            del self._watches[fpath]

        # Allocate port
        if port is None:
            base = settings.officecli_watch_port_base
            # Stable port from file path hash
            h = int(hashlib.md5(fpath.encode()).hexdigest()[:8], 16)
            port = base + (h % 1000)

        # Avoid port conflicts
        used_ports = {p for _, (_, p) in self._watches.items()}
        while port in used_ports:
            port += 1

        cmd = [self.binary, "watch", fpath, "--port", str(port)]
        cmd_str = " ".join(cmd)
        logger.info("Starting watch: %s", cmd_str)

        try:
            proc = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.PIPE,
            )
            await asyncio.sleep(2.0)  # Give it time to start

            if proc.returncode is not None:
                # Died immediately
                stderr = (await proc.stderr.read()).decode() if proc.stderr else ""  # type: ignore[union-attr]
                logger.error("Watch process died immediately: %s", stderr)
                return None

            self._watches[fpath] = (proc, port)
            return proc, port
        except FileNotFoundError:
            logger.error("OfficeCLI binary not found: %s", self.binary)
            return None

    @staticmethod
    def get_watch_port(filepath: str | Path) -> int | None:
        """Get the port for an already-running watch process, or None."""
        entry = OfficeCLI._watches.get(str(filepath))
        return entry[1] if entry else None


# Module-level singleton
_ocli: OfficeCLI | None = None


def get_ocli() -> OfficeCLI:
    global _ocli
    if _ocli is None:
        _ocli = OfficeCLI()
    return _ocli
