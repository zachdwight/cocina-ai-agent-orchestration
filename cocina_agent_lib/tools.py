"""Tool definitions and handlers for Cocina agents."""

import os
import json
import subprocess
from pathlib import Path

WORKSPACE = Path(os.environ.get("AGENT_WORKSPACE", "/tmp/agent_workspace"))
WORKSPACE.mkdir(parents=True, exist_ok=True)


def _safe_path(path: str) -> Path:
    """Resolve path inside workspace; raise if it escapes."""
    full = (WORKSPACE / path).resolve()
    if not str(full).startswith(str(WORKSPACE.resolve())):
        raise PermissionError("Path outside workspace")
    return full


def run_code(code: str, language: str = "python") -> str:
    if language != "python":
        return "Only python is supported"
    try:
        result = subprocess.run(
            ["python", "-c", code],
            capture_output=True,
            text=True,
            timeout=30,
            cwd=str(WORKSPACE),
        )
        output = result.stdout
        if result.stderr:
            output += f"\nSTDERR:\n{result.stderr}"
        return output.strip() or "(no output)"
    except subprocess.TimeoutExpired:
        return "Execution timed out"
    except Exception as e:
        return f"Error: {e}"


def read_file(path: str) -> str:
    try:
        return _safe_path(path).read_text()
    except Exception as e:
        return f"Error: {e}"


def write_file(path: str, content: str) -> str:
    try:
        p = _safe_path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content)
        return f"Wrote {len(content)} bytes to {path}"
    except Exception as e:
        return f"Error: {e}"


def list_files(path: str = ".") -> str:
    try:
        items = sorted(p.name for p in _safe_path(path).iterdir())
        return json.dumps(items)
    except Exception as e:
        return f"Error: {e}"


TOOLS = [
    {
        "name": "run_code",
        "description": "Execute Python code in the agent's workspace and return stdout/stderr.",
        "input_schema": {
            "type": "object",
            "properties": {
                "code": {"type": "string", "description": "Python code to execute"},
                "language": {"type": "string", "enum": ["python"], "default": "python"},
            },
            "required": ["code"],
        },
    },
    {
        "name": "read_file",
        "description": "Read a file from the agent's workspace.",
        "input_schema": {
            "type": "object",
            "properties": {"path": {"type": "string"}},
            "required": ["path"],
        },
    },
    {
        "name": "write_file",
        "description": "Write content to a file in the agent's workspace.",
        "input_schema": {
            "type": "object",
            "properties": {
                "path": {"type": "string"},
                "content": {"type": "string"},
            },
            "required": ["path", "content"],
        },
    },
    {
        "name": "list_files",
        "description": "List files in a directory inside the agent's workspace.",
        "input_schema": {
            "type": "object",
            "properties": {"path": {"type": "string", "default": "."}},
        },
    },
]

TOOL_HANDLERS = {
    "run_code": lambda args: run_code(args["code"], args.get("language", "python")),
    "read_file": lambda args: read_file(args["path"]),
    "write_file": lambda args: write_file(args["path"], args["content"]),
    "list_files": lambda args: list_files(args.get("path", ".")),
}
