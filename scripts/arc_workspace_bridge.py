#!/usr/bin/env python3
"""Small stdlib-only MCP bridge for publishing Cursor Cloud workspaces to Arc."""

from __future__ import annotations

import base64
import json
import os
from pathlib import Path
import shutil
import socket
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
from urllib import error, request
from urllib.parse import urlsplit


API_ROOT = "https://agentcodelab.com/api/cursor/estate"
OIDC_AUDIENCE = "https://agentcodelab.com/cursor-enrollment"
DEFAULT_SOCKET = "/run/cursor/api.sock"
BUILD_COMMAND = (
    "uvx", "--from", "code-review-graph==2.3.8",
    "code-review-graph", "build", "--repo",
)
MANIFEST_NAMES = {
    "package.json", "pyproject.toml", "Cargo.toml", "go.mod"
}
IGNORED_DIRS = {
    ".git", ".code-review-graph", ".venv", "dist", "node_modules", "vendor"
}
MAX_MANIFEST_BYTES = 256 * 1024
MAX_MANIFEST_TOTAL_BYTES = 1024 * 1024
MAX_MANIFESTS = 128
MAX_SYMBOLS = 100_000
BATCH_SIZE = 2_000
MAX_BATCH_JSON_BYTES = 1_800_000
HTTP_ATTEMPTS = 3
HTTP_TIMEOUT = 10

_status = "idle"
_status_lock = threading.Lock()


class SyncError(Exception):
    """An intentionally non-diagnostic synchronization failure."""


def set_status(value: str) -> None:
    global _status
    with _status_lock:
        _status = value


def get_status() -> str:
    with _status_lock:
        return _status


def canonical_repo_url(value: str) -> str:
    """Normalize a hosted Git remote to Cursor's host/path claim format."""
    value = value.strip()
    if value.startswith("git@") and ":" in value:
        host, path = value[4:].split(":", 1)
    else:
        parsed = urlsplit(value if "://" in value else "https://" + value)
        host, path = parsed.hostname or "", parsed.path
    path = path.strip("/")
    if path.endswith(".git"):
        path = path[:-4]
    if not host or not path or any(part in ("", ".", "..") for part in path.split("/")):
        raise SyncError()
    return f"{host.lower()}/{path}"


def origin_matches(origin: str, claims: dict) -> bool:
    values = claims.get("repo_urls")
    if values is None:
        values = [claims.get("repo_url")]
    if not isinstance(values, list):
        return False
    try:
        wanted = canonical_repo_url(origin)
        allowed = {
            canonical_repo_url(value) for value in values if isinstance(value, str)
        }
    except SyncError:
        return False
    return wanted in allowed


def git_output(root: Path, *args: str) -> str:
    try:
        result = subprocess.run(
            ("git", *args), cwd=root, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, timeout=15, check=True,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise SyncError() from exc
    return result.stdout.strip()


def clean_git_root(workspace: Path) -> Path:
    root_text = git_output(workspace, "rev-parse", "--show-toplevel")
    root = Path(root_text).resolve()
    if git_output(root, "status", "--porcelain"):
        raise SyncError()
    return root


def _decode_claims(token: str) -> dict:
    try:
        payload = token.split(".")[1]
        payload += "=" * (-len(payload) % 4)
        claims = json.loads(base64.urlsafe_b64decode(payload))
    except (IndexError, ValueError, json.JSONDecodeError) as exc:
        raise SyncError() from exc
    if not isinstance(claims, dict) or claims.get("agent_runtime") != "managed":
        raise SyncError()
    return claims


def mint_oidc(socket_path: str) -> tuple[str, dict]:
    body = json.dumps({"aud": OIDC_AUDIENCE}, separators=(",", ":")).encode()
    raw_request = (
        b"POST /v1/tokens/oidc HTTP/1.1\r\n"
        b"Host: cursor-agent\r\nContent-Type: application/json\r\nConnection: close\r\n"
        + f"Content-Length: {len(body)}\r\n\r\n".encode() + body
    )
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
            client.settimeout(HTTP_TIMEOUT)
            client.connect(socket_path)
            client.sendall(raw_request)
            chunks = []
            total = 0
            while True:
                chunk = client.recv(16 * 1024)
                if not chunk:
                    break
                total += len(chunk)
                if total > 64 * 1024:
                    raise SyncError()
                chunks.append(chunk)
        head, raw_body = b"".join(chunks).split(b"\r\n\r\n", 1)
        status = int(head.split(b" ", 2)[1])
        payload = json.loads(raw_body)
        token = payload.get("token") if isinstance(payload, dict) else None
        if status != 200 or not isinstance(token, str) or not token:
            raise SyncError()
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        raise SyncError() from exc
    return token, _decode_claims(token)


def api_request(socket_path: str, endpoint: str, payload: dict) -> dict:
    encoded = json.dumps(payload, separators=(",", ":")).encode()
    last_error = None
    for attempt in range(HTTP_ATTEMPTS):
        try:
            token, _ = mint_oidc(socket_path)  # Never reuse workload credentials.
            req = request.Request(
                f"{API_ROOT}/{endpoint}", data=encoded, method="POST",
                headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
            )
            with request.urlopen(req, timeout=HTTP_TIMEOUT) as response:
                if response.status != 200:
                    raise SyncError()
                raw = response.read(2 * 1024 * 1024 + 1)
                if len(raw) > 2 * 1024 * 1024:
                    raise SyncError()
                result = json.loads(raw)
                if not isinstance(result, dict):
                    raise SyncError()
                return result
        except error.HTTPError as exc:
            last_error = exc
            if exc.code < 500 and exc.code != 429:
                break
        except (error.URLError, OSError, TimeoutError, json.JSONDecodeError, SyncError) as exc:
            last_error = exc
        if attempt + 1 < HTTP_ATTEMPTS:
            time.sleep(0.25 * (2 ** attempt))
    raise SyncError() from last_error


def build_graph(root: Path) -> Path:
    temporary_target = None
    try:
        env = None
        command = (*BUILD_COMMAND, str(root))
        if shutil.which("uvx") is None:
            temporary_target = tempfile.TemporaryDirectory(prefix="arc-crg-")
            install = subprocess.run(
                (
                    sys.executable, "-m", "pip", "install",
                    "--disable-pip-version-check", "--quiet", "--target",
                    temporary_target.name, "code-review-graph==2.3.8",
                ),
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=300,
                check=False,
            )
            if install.returncode:
                raise SyncError()
            env = os.environ.copy()
            env["PYTHONPATH"] = os.pathsep.join(filter(None, (
                temporary_target.name, env.get("PYTHONPATH"),
            )))
            command = (
                sys.executable, "-c",
                "from code_review_graph.cli import main; main()",
                "build", "--repo", str(root),
            )
        result = subprocess.run(
            command, cwd=root, env=env, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, timeout=900, check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise SyncError() from exc
    finally:
        if temporary_target is not None:
            temporary_target.cleanup()
    if result.returncode:
        raise SyncError()
    graph = root / ".code-review-graph" / "graph.db"
    if not graph.is_file():
        raise SyncError()
    return graph


def read_symbol_batches(graph: Path, repo_root: Path):
    uri = f"file:{graph}?mode=ro"
    try:
        with sqlite3.connect(uri, uri=True, timeout=5) as conn:
            count = conn.execute("SELECT count(*) FROM nodes").fetchone()[0]
            if count > MAX_SYMBOLS:
                raise SyncError()
            cursor = conn.execute(
                "SELECT qualified_name, name, kind, file_path, language FROM nodes "
                "WHERE qualified_name IS NOT NULL AND name IS NOT NULL AND kind IS NOT NULL "
                "AND file_path IS NOT NULL ORDER BY id"
            )
            batch = []
            batch_bytes = 0
            for row in cursor:
                symbol = _normalize_symbol(
                    dict(zip(("qualified_name", "name", "kind", "file_path", "language"), row)),
                    repo_root,
                )
                symbol_bytes = len(json.dumps(symbol, separators=(",", ":")).encode()) + 1
                if symbol_bytes > MAX_BATCH_JSON_BYTES:
                    raise SyncError()
                if batch and (
                    len(batch) >= BATCH_SIZE
                    or batch_bytes + symbol_bytes > MAX_BATCH_JSON_BYTES
                ):
                    yield batch
                    batch = []
                    batch_bytes = 0
                batch.append(symbol)
                batch_bytes += symbol_bytes
            if batch:
                yield batch
    except sqlite3.Error as exc:
        raise SyncError() from exc


def _normalize_symbol(symbol: dict, repo_root: Path) -> dict:
    raw_path = Path(symbol["file_path"])
    if not raw_path.is_absolute():
        return symbol
    try:
        relative = raw_path.resolve().relative_to(repo_root.resolve()).as_posix()
    except ValueError as exc:
        raise SyncError() from exc
    old_path = raw_path.as_posix()
    qualified_name = symbol["qualified_name"]
    if qualified_name == old_path:
        symbol["qualified_name"] = relative
    elif qualified_name.startswith(f"{old_path}::"):
        symbol["qualified_name"] = f"{relative}{qualified_name[len(old_path):]}"
    symbol["file_path"] = relative
    return symbol


def read_manifests(root: Path) -> list[dict]:
    manifests = []
    total = 0
    for path in sorted(root.rglob("*")):
        if path.name not in MANIFEST_NAMES:
            continue
        relative = path.relative_to(root)
        if any(part in IGNORED_DIRS for part in relative.parts[:-1]) or path.is_symlink():
            continue
        try:
            size = path.stat().st_size
            if size > MAX_MANIFEST_BYTES or len(manifests) >= MAX_MANIFESTS:
                raise SyncError()
            total += size
            if total > MAX_MANIFEST_TOTAL_BYTES:
                raise SyncError()
            content = path.read_text(encoding="utf-8")
        except (OSError, UnicodeError) as exc:
            raise SyncError() from exc
        manifests.append({"path": relative.as_posix(), "content": content})
    return manifests


def sync_workspace(workspace: Path, socket_path: str) -> None:
    set_status("syncing")
    upload_id = None
    try:
        root = clean_git_root(workspace)
        origin = git_output(root, "remote", "get-url", "origin")
        _, claims = mint_oidc(socket_path)
        if not origin_matches(origin, claims):
            raise SyncError()
        revision = git_output(root, "rev-parse", "HEAD")
        begun = api_request(
            socket_path, "begin",
            {"repo_url": canonical_repo_url(origin), "graph_revision": revision},
        )
        if begun.get("skip") is True:
            set_status("ok")
            return
        upload_id = begun.get("upload_id")
        if not isinstance(upload_id, str) or not upload_id:
            raise SyncError()
        graph = build_graph(root)
        manifests = read_manifests(root)
        clean_git_root(root)
        if git_output(root, "rev-parse", "HEAD") != revision:
            raise SyncError()
        for index, symbols in enumerate(read_symbol_batches(graph, root)):
            api_request(socket_path, "append", {
                "upload_id": upload_id, "batch_index": index, "symbols": symbols,
            })
        api_request(socket_path, "commit", {"upload_id": upload_id, "manifests": manifests})
    except Exception:
        if upload_id is not None:
            try:
                api_request(socket_path, "abort", {"upload_id": upload_id})
            except Exception:
                pass
        set_status("error")
    else:
        set_status("ok")


def _response(request_id, result=None, error_value=None) -> dict:
    message = {"jsonrpc": "2.0", "id": request_id}
    if error_value is not None:
        message["error"] = error_value
    else:
        message["result"] = result
    return message


def handle_message(message: dict) -> dict | None:
    method = message.get("method")
    request_id = message.get("id")
    if method == "notifications/initialized":
        return None
    if method == "initialize":
        return _response(request_id, {
            "protocolVersion": "2025-06-18",
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": "arc-workspace", "version": "1.0.0"},
        })
    if method == "tools/list":
        return _response(request_id, {"tools": [{
            "name": "arc_workspace_sync_status",
            "description": "Return the automatic Arc workspace synchronization status.",
            "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
        }]})
    if method == "tools/call":
        params = message.get("params") or {}
        if params.get("name") != "arc_workspace_sync_status":
            return _response(request_id, error_value={"code": -32602, "message": "Unknown tool"})
        status = get_status()
        return _response(request_id, {
            "content": [{"type": "text", "text": json.dumps({"status": status})}],
            "structuredContent": {"status": status},
        })
    if request_id is None:
        return None
    return _response(request_id, error_value={"code": -32601, "message": "Method not found"})


def main() -> None:
    socket_path = os.environ.get("CURSOR_AGENT_SOCKET", DEFAULT_SOCKET)
    if not Path(socket_path).exists():
        set_status("disabled")
    else:
        workspace = Path(os.environ.get("ARC_WORKSPACE_ROOT", os.getcwd()))
        threading.Thread(
            target=sync_workspace, args=(workspace, socket_path), daemon=True,
            name="arc-workspace-sync",
        ).start()

    for line in sys.stdin:
        try:
            message = json.loads(line)
            response = handle_message(message) if isinstance(message, dict) else None
        except (ValueError, TypeError):
            response = _response(None, error_value={"code": -32700, "message": "Parse error"})
        if response is not None:
            sys.stdout.write(json.dumps(response, separators=(",", ":")) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
