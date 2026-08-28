from __future__ import annotations

import base64
import importlib.util
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest import mock


ROOT = Path(__file__).resolve().parents[1]
BRIDGE_PATH = ROOT / "scripts" / "arc_workspace_bridge.py"
SPEC = importlib.util.spec_from_file_location("arc_workspace_bridge", BRIDGE_PATH)
bridge = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(bridge)


def token(claims):
    encoded = base64.urlsafe_b64encode(json.dumps(claims).encode()).rstrip(b"=").decode()
    return f"header.{encoded}.signature"


class BridgeTests(unittest.TestCase):
    def setUp(self):
        bridge.set_status("idle")

    def test_mcp_initializes_quickly_without_socket_and_reports_disabled(self):
        messages = "\n".join([
            json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}),
            json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}),
            json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/list"}),
            json.dumps({"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "arc_workspace_sync_status", "arguments": {}}}),
        ]) + "\n"
        env = {**os.environ, "CURSOR_AGENT_SOCKET": "/definitely/not/a/socket"}
        result = subprocess.run(
            [sys.executable, str(BRIDGE_PATH)], input=messages, text=True,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, timeout=2,
        )
        responses = [json.loads(line) for line in result.stdout.splitlines()]
        self.assertEqual([item["id"] for item in responses], [1, 2, 3])
        self.assertEqual(responses[0]["result"]["serverInfo"]["name"], "arc-workspace")
        self.assertEqual(len(responses[1]["result"]["tools"]), 1)
        self.assertEqual(responses[2]["result"]["structuredContent"], {"status": "disabled"})
        self.assertEqual(result.stderr, "")

    def test_url_normalization_and_origin_claim_matching(self):
        self.assertEqual(
            bridge.canonical_repo_url("git@GitHub.com:Acme/widgets.git"),
            "github.com/Acme/widgets",
        )
        self.assertEqual(
            bridge.canonical_repo_url("ssh://git@GITLAB.com/acme/widgets.git/"),
            "gitlab.com/acme/widgets",
        )
        claims = {"repo_url": "github.com/other/repo", "repo_urls": ["github.com/acme/widgets"]}
        self.assertTrue(bridge.origin_matches("https://github.com/acme/widgets.git", claims))
        self.assertFalse(bridge.origin_matches("https://github.com/acme/secret.git", claims))

    def test_dirty_git_root_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            subprocess.run(["git", "init", "-q"], cwd=root, check=True)
            (root / "dirty.txt").write_text("dirty")
            with self.assertRaises(bridge.SyncError):
                bridge.clean_git_root(root)

    def test_sync_builds_batches_and_uses_fresh_oidc_for_each_http_call(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            graph = root / "graph.db"
            calls = []

            def api_request(_socket, endpoint, payload):
                calls.append((endpoint, payload))
                return {"upload_id": "upload-1"} if endpoint == "begin" else {}

            batches = [[{
                "qualified_name": "src/app.py::main", "name": "main", "kind": "Function",
                "file_path": "src/app.py", "language": "Python",
            }]]
            claims = {"agent_runtime": "managed", "repo_url": "github.com/acme/widgets"}
            with mock.patch.object(bridge, "clean_git_root", return_value=root), \
                 mock.patch.object(bridge, "git_output", side_effect=["https://github.com/acme/widgets.git", "abc123", "abc123"]), \
                 mock.patch.object(bridge, "mint_oidc", return_value=(token(claims), claims)) as mint, \
                 mock.patch.object(bridge, "build_graph", return_value=graph), \
                 mock.patch.object(bridge, "read_symbol_batches", return_value=iter(batches)), \
                 mock.patch.object(bridge, "read_manifests", return_value=[{"path": "go.mod", "content": "module x"}]), \
                 mock.patch.object(bridge, "api_request", side_effect=api_request):
                bridge.sync_workspace(root, "/socket")

            self.assertEqual(bridge.get_status(), "ok")
            self.assertEqual([call[0] for call in calls], ["begin", "append", "commit"])
            self.assertEqual(calls[1][1]["symbols"], batches[0])
            self.assertEqual(calls[2][1]["manifests"][0]["path"], "go.mod")
            mint.assert_called_once_with("/socket")

    def test_sync_stops_when_server_already_has_current_graph(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            graph = root / "graph.db"
            claims = {"agent_runtime": "managed", "repo_url": "github.com/acme/widgets"}
            with mock.patch.object(bridge, "clean_git_root", return_value=root), \
                 mock.patch.object(bridge, "git_output", side_effect=["https://github.com/acme/widgets.git", "abc123", "abc123"]), \
                 mock.patch.object(bridge, "mint_oidc", return_value=(token(claims), claims)), \
                 mock.patch.object(bridge, "build_graph", return_value=graph), \
                 mock.patch.object(bridge, "read_manifests", return_value=[]), \
                 mock.patch.object(bridge, "api_request", return_value={"skip": True}) as api:
                bridge.sync_workspace(root, "/socket")
            self.assertEqual(bridge.get_status(), "ok")
            api.assert_called_once()

    def test_sync_aborts_upload_when_build_fails(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            claims = {"agent_runtime": "managed", "repo_url": "github.com/acme/widgets"}
            endpoints = []

            def api_request(_socket, endpoint, _payload):
                endpoints.append(endpoint)
                return {"upload_id": "upload-1"} if endpoint == "begin" else {}

            with mock.patch.object(bridge, "clean_git_root", return_value=root), \
                 mock.patch.object(bridge, "git_output", side_effect=["https://github.com/acme/widgets.git", "abc123"]), \
                 mock.patch.object(bridge, "mint_oidc", return_value=(token(claims), claims)), \
                 mock.patch.object(bridge, "build_graph", side_effect=bridge.SyncError()), \
                 mock.patch.object(bridge, "api_request", side_effect=api_request):
                bridge.sync_workspace(root, "/socket")
            self.assertEqual(bridge.get_status(), "error")
            self.assertEqual(endpoints, ["begin", "abort"])

    def test_build_graph_installs_crg_when_uvx_is_unavailable(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            graph = root / ".code-review-graph" / "graph.db"

            def run(command, **_kwargs):
                if "code-review-graph==2.3.8" not in command:
                    graph.parent.mkdir()
                    graph.touch()
                return subprocess.CompletedProcess(command, 0)

            with mock.patch.object(bridge.shutil, "which", return_value=None), \
                 mock.patch.object(bridge.subprocess, "run", side_effect=run) as runner:
                self.assertEqual(bridge.build_graph(root), graph)

            install, build = runner.call_args_list
            self.assertIn("code-review-graph==2.3.8", install.args[0])
            self.assertEqual(build.args[0][0], sys.executable)
            self.assertIn("code_review_graph.cli", build.args[0][2])
            self.assertIn("PYTHONPATH", build.kwargs["env"])

    def test_symbol_batches_stay_below_http_budget(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            graph = root / "graph.db"
            with sqlite3.connect(graph) as conn:
                conn.execute(
                    "CREATE TABLE nodes (id INTEGER, qualified_name TEXT, name TEXT, "
                    "kind TEXT, file_path TEXT, language TEXT)"
                )
                conn.executemany(
                    "INSERT INTO nodes VALUES (?, ?, 'name', 'Function', ?, 'Python')",
                    [(index, f"src/{index}.py::{'x' * 80}", f"src/{index}.py") for index in range(6)],
                )
            with mock.patch.object(bridge, "MAX_BATCH_JSON_BYTES", 300):
                batches = list(bridge.read_symbol_batches(graph, root))
            self.assertGreater(len(batches), 1)
            for batch in batches:
                size = sum(
                    len(json.dumps(symbol, separators=(",", ":")).encode()) + 1
                    for symbol in batch
                )
                self.assertLessEqual(size, 300)

    def test_absolute_graph_paths_are_relativized(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "src" / "app.py"
            symbol = {
                "qualified_name": f"{source.as_posix()}::main",
                "name": "main",
                "kind": "Function",
                "file_path": source.as_posix(),
                "language": "Python",
            }
            normalized = bridge._normalize_symbol(symbol, root)
            self.assertEqual(normalized["file_path"], "src/app.py")
            self.assertEqual(normalized["qualified_name"], "src/app.py::main")

    def test_graph_paths_outside_workspace_are_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            symbol = {
                "qualified_name": "/tmp/secret.py::main",
                "file_path": "/tmp/secret.py",
            }
            with self.assertRaises(bridge.SyncError):
                bridge._normalize_symbol(symbol, root)

    def test_api_request_mints_a_token_for_every_retry(self):
        claims = {"agent_runtime": "managed", "repo_url": "github.com/acme/widgets"}
        response = mock.MagicMock()
        response.__enter__.return_value.status = 200
        response.__enter__.return_value.read.return_value = b"{}"
        with mock.patch.object(bridge, "mint_oidc", return_value=(token(claims), claims)) as mint, \
             mock.patch.object(bridge.request, "urlopen", side_effect=[bridge.error.URLError("no"), response]), \
             mock.patch.object(bridge.time, "sleep"):
            bridge.api_request("/socket", "commit", {"upload_id": "one"})
        self.assertEqual(mint.call_count, 2)


if __name__ == "__main__":
    unittest.main()
