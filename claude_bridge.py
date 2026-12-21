import json
import os
import shutil
import subprocess
import sys
import tempfile

SCHEMA_LIMIT = 28_000 if sys.platform == "win32" else 120_000
TIMEOUT_SECONDS = 300


class ClaudeBridgeError(RuntimeError):
    def __init__(self, kind: str, message: str):
        super().__init__(f"[{kind}] {message}")
        self.kind = kind


def find_cli() -> str:
    path = shutil.which(os.getenv("CLAUDE_CLI") or "claude")
    if path is None:
        raise ClaudeBridgeError(
            "os_error",
            "`claude` CLI not found on PATH. Claude Code ইনস্টল করে `claude` দিয়ে /login করো, "
            "অথবা .env-এ CLAUDE_CLI=<claude-এর পুরো পাথ> দাও।",
        )
    return path


def ask_claude(system: str, prompt: str, schema: dict | None = None):
    cmd = [
        find_cli(), "-p",
        "--output-format", "json",
        "--tools", "",
        "--strict-mcp-config",
        "--no-session-persistence",
    ]
    if model := os.getenv("CLAUDE_MODEL"):
        cmd += ["--model", model]
    if schema is not None:
        compact = json.dumps(schema, separators=(",", ":"), ensure_ascii=False)
        if len(compact) > SCHEMA_LIMIT:
            raise ClaudeBridgeError("os_error", f"schema {len(compact)} chars > limit {SCHEMA_LIMIT}")
        cmd += ["--json-schema", compact]

    workdir = "/tmp" if os.path.isdir("/tmp") else tempfile.gettempdir()
    fd, sys_file = tempfile.mkstemp(prefix="claude-system-", suffix=".txt")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(system)
        cmd += ["--system-prompt-file", sys_file]
        try:
            proc = subprocess.run(
                cmd, input=prompt, capture_output=True, text=True,
                encoding="utf-8", cwd=workdir, timeout=TIMEOUT_SECONDS,
            )
        except OSError as e:
            raise ClaudeBridgeError("os_error", f"claude-code OS error: {e}") from e
        except subprocess.TimeoutExpired as e:
            raise ClaudeBridgeError("cli_error", f"timeout after {TIMEOUT_SECONDS}s") from e
    finally:
        os.remove(sys_file)

    try:
        out = json.loads(proc.stdout)
    except json.JSONDecodeError:
        raise ClaudeBridgeError("cli_error", (proc.stderr or proc.stdout).strip()[:500])
    if proc.returncode != 0 or out.get("is_error"):
        raise ClaudeBridgeError("cli_error", str(out.get("result") or proc.stderr)[:500])

    if schema is None:
        return out["result"]
    if out.get("structured_output") is None:
        raise ClaudeBridgeError("cli_error", "structured output missing")
    return out["structured_output"]
