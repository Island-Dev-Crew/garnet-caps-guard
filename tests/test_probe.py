#!/usr/bin/env python3
"""Unit and live integration tests for scripts/garnet-caps-guard-probe.py.

Exercises all four evidence states (G, R, U, NA) against the live installed
garnet v0.8.5 binary plus fail-closed edge cases (missing binary, missing or
nonzero skipped_path_count, malformed JSON, symlinks, TUI output, and markup
sanitization for shared QML sinks).
"""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PLUGIN_DIR = Path(__file__).resolve().parent.parent
PROBE_SCRIPT = PLUGIN_DIR / "scripts" / "garnet-caps-guard-probe.py"
DEFAULT_GARNET_BIN = os.environ.get("GARNET_BIN", "/Users/IDC2.5/.local/bin/garnet")


def load_probe_module():
    spec = importlib.util.spec_from_file_location("garnet_caps_guard_probe", PROBE_SCRIPT)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


probe = load_probe_module()


def _git(repo: Path, *args: str) -> None:
    proc = subprocess.run(
        ["git", "-C", str(repo), *args],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        check=True,
    )
    _ = proc.stdout


def _init_repo(repo: Path, initial_garnet: str) -> None:
    _git(repo, "init", "-b", "main")
    _git(repo, "config", "user.name", "Garnet Test")
    _git(repo, "config", "user.email", "hello@garnet-lang.org")
    (repo / "app.garnet").write_text(initial_garnet, encoding="utf-8")
    _git(repo, "add", "app.garnet")
    _git(repo, "commit", "-m", "initial commit")


class ProbeUnitTests(unittest.TestCase):
    def test_evaluate_missing_skipped_path_count_fails_closed(self) -> None:
        payload = {
            "schema": "garnet.diff-caps.machine/1",
            "verdict": "no-authority-expansion",
            "authority_expanded": False,
            "capability_band": "5/5",
            "aggregate_gained": [],
            "functions_caps_expanded": [],
            "scope": "declared-surface-only",
        }
        ev = probe.evaluate_diff_caps_payload(payload, exit_code=0)
        self.assertEqual(ev["status"], "U")
        self.assertTrue(ev["skipped_fail_closed"])

    def test_evaluate_nonzero_skipped_path_count_fails_closed(self) -> None:
        payload = {
            "schema": "garnet.diff-caps.machine/1",
            "verdict": "no-authority-expansion",
            "authority_expanded": False,
            "capability_band": "5/5",
            "aggregate_gained": [],
            "functions_caps_expanded": [],
            "skipped_path_count": 2,
            "scope": "declared-surface-only",
        }
        ev = probe.evaluate_diff_caps_payload(payload, exit_code=0)
        self.assertEqual(ev["status"], "U")
        self.assertTrue(ev["skipped_fail_closed"])
        self.assertEqual(ev["skipped_path_count"], 2)

    def test_evaluate_boolean_skipped_path_count_fails_closed(self) -> None:
        payload = {
            "schema": "garnet.diff-caps.machine/1",
            "verdict": "no-authority-expansion",
            "authority_expanded": False,
            "capability_band": "5/5",
            "aggregate_gained": [],
            "functions_caps_expanded": [],
            "skipped_path_count": False,
            "scope": "declared-surface-only",
        }
        ev = probe.evaluate_diff_caps_payload(payload, exit_code=0)
        self.assertEqual(ev["status"], "U")
        self.assertTrue(ev["skipped_fail_closed"])

    def test_evaluate_unexpected_exit_code_fails_closed(self) -> None:
        payload = {
            "schema": "garnet.diff-caps.machine/1",
            "verdict": "no-authority-expansion",
            "authority_expanded": False,
            "capability_band": "5/5",
            "aggregate_gained": [],
            "functions_caps_expanded": [],
            "skipped_path_count": 0,
            "scope": "declared-surface-only",
        }
        ev = probe.evaluate_diff_caps_payload(payload, exit_code=2)
        self.assertEqual(ev["status"], "U")

    def test_sanitize_plain_text_neutralizes_markup(self) -> None:
        raw = '<img src="https://example.invalid/tracker"> & <b>bold</b>\nline'
        cleaned = probe.sanitize_plain_text(raw)
        self.assertNotIn("<", cleaned)
        self.assertNotIn(">", cleaned)
        self.assertNotIn("\n", cleaned)
        self.assertIn("&lt;img", cleaned)


@unittest.skipUnless(
    Path(DEFAULT_GARNET_BIN).is_file(),
    f"garnet binary not found at {DEFAULT_GARNET_BIN}",
)
class ProbeLiveIntegrationTests(unittest.TestCase):
    BASE_PURE = "@caps()\ndef main() {\n    let x = 1 + 2\n    x\n}\n"
    SAME_CAPS_EDIT = "@caps()\ndef main() {\n    let x = 3 + 4\n    x\n}\n"
    WIDENED_FS = '@caps(fs)\ndef main() {\n    fs::read_file("/etc/hosts")\n}\n'
    CHECK_ERROR = '@caps()\ndef main() {\n    fs::read_file("/etc/hosts")\n}\n'

    def test_state_na_no_garnet_changes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            repo.mkdir()
            _init_repo(repo, self.BASE_PURE)
            rep = probe.probe_repository(repo, base_ref="HEAD", bin_arg=DEFAULT_GARNET_BIN)
            self.assertEqual(rep["status"], "NA")
            self.assertEqual(rep["badge"], "\u2014")
            self.assertEqual(rep["changed_files"], [])
            self.assertIn("enforced: false", rep["scope_note"])

    def test_state_g_no_authority_expansion(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            repo.mkdir()
            _init_repo(repo, self.BASE_PURE)
            (repo / "app.garnet").write_text(self.SAME_CAPS_EDIT, encoding="utf-8")

            # Add an evidence packet to verify discovery
            pkt_dir = repo / "evidence" / "smoke"
            pkt_dir.mkdir(parents=True)
            fake_sha = "a" * 64
            (pkt_dir / "packet.sha256").write_text(fake_sha + "\n", encoding="utf-8")
            (pkt_dir / "ladder.md").write_text("- totals: green=4 red=0 unverified=0 n/a=0\n", encoding="utf-8")

            rep = probe.probe_repository(repo, base_ref="HEAD", bin_arg=DEFAULT_GARNET_BIN)
            self.assertEqual(rep["status"], "G")
            self.assertEqual(rep["badge"], "G")
            self.assertEqual(rep["diff_caps"]["verdict"], "no-authority-expansion")
            self.assertEqual(rep["diff_caps"]["skipped_path_count"], 0)
            self.assertEqual(rep["diff_caps"]["aggregate_gained"], [])
            self.assertTrue(rep["check"]["ok"])
            self.assertEqual(rep["check"]["errors"], 0)
            self.assertEqual(rep["evidence_packet"]["packet_sha256"], fake_sha)

    def test_state_r_authority_expanded(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            repo.mkdir()
            _init_repo(repo, self.BASE_PURE)
            (repo / "app.garnet").write_text(self.WIDENED_FS, encoding="utf-8")

            rep = probe.probe_repository(repo, base_ref="HEAD", bin_arg=DEFAULT_GARNET_BIN)
            self.assertEqual(rep["status"], "R")
            self.assertEqual(rep["badge"], "R")
            self.assertEqual(rep["diff_caps"]["verdict"], "authority-expanded")
            self.assertTrue(rep["diff_caps"]["authority_expanded"])
            self.assertIn("fs", rep["diff_caps"]["aggregate_gained"])
            self.assertEqual(rep["diff_caps"]["skipped_path_count"], 0)
            self.assertTrue(any(f.get("name") == "main" for f in rep["diff_caps"]["functions_caps_expanded"]))

    def test_state_r_undeclared_check_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            repo.mkdir()
            _init_repo(repo, self.BASE_PURE)
            (repo / "app.garnet").write_text(self.CHECK_ERROR, encoding="utf-8")

            rep = probe.probe_repository(repo, base_ref="HEAD", bin_arg=DEFAULT_GARNET_BIN)
            self.assertEqual(rep["status"], "R")
            self.assertGreater(rep["check"]["errors"], 0)
            self.assertFalse(rep["check"]["ok"])

    def test_state_u_missing_binary_fails_closed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            repo.mkdir()
            _init_repo(repo, self.BASE_PURE)
            rep = probe.probe_repository(repo, base_ref="HEAD", bin_arg="/nonexistent/garnet-missing")
            self.assertEqual(rep["status"], "U")
            self.assertEqual(rep["badge"], "U")
            self.assertIn("not found", rep["error"])

    def test_state_u_malformed_or_missing_skip_from_fake_cli(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            repo.mkdir()
            _init_repo(repo, self.BASE_PURE)
            (repo / "app.garnet").write_text(self.SAME_CAPS_EDIT, encoding="utf-8")

            fake_bin = Path(tmp) / "fake-garnet"
            fake_bin.write_text(
                "#!/bin/sh\n"
                'if [ "$1" = "--version" ]; then echo "garnet 0.8.5 (fake)"; exit 0; fi\n'
                'if [ "$1" = "check" ]; then echo \'{"diagnostics":[],"summary":{"errors":0,"warnings":0,"infos":0,"ok":true}}\'; exit 0; fi\n'
                'if [ "$1" = "diff-caps" ]; then echo \'{"schema":"garnet.diff-caps.machine/1","verdict":"no-authority-expansion","authority_expanded":false,"capability_band":"5/5","aggregate_gained":[],"functions_caps_expanded":[],"scope":"declared-surface-only"}\'; exit 0; fi\n'
                "exit 2\n",
                encoding="utf-8",
            )
            fake_bin.chmod(0o755)

            rep = probe.probe_repository(repo, base_ref="HEAD", bin_arg=str(fake_bin))
            self.assertEqual(rep["status"], "U")
            self.assertIsNone(rep["diff_caps"]["skipped_path_count"])
            self.assertIn("skipped_path_count", rep["error"])

    def test_state_u_symlink_garnet_file_refused(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            repo.mkdir()
            _init_repo(repo, self.BASE_PURE)
            outside = Path(tmp) / "outside.garnet"
            outside.write_text(self.SAME_CAPS_EDIT, encoding="utf-8")
            (repo / "link.garnet").symlink_to(outside)

            rep = probe.probe_repository(repo, base_ref="HEAD", bin_arg=DEFAULT_GARNET_BIN)
            self.assertEqual(rep["status"], "U")
            self.assertIn("symlink", rep["error"])

    def test_cli_json_and_tui_modes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            repo.mkdir()
            _init_repo(repo, self.BASE_PURE)
            (repo / "app.garnet").write_text(self.WIDENED_FS, encoding="utf-8")

            proc_json = subprocess.run(
                [sys.executable, "-I", str(PROBE_SCRIPT), "--repo", str(repo), "--base", "HEAD", "--bin", DEFAULT_GARNET_BIN, "--json"],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                check=True,
            )
            parsed = json.loads(proc_json.stdout)
            self.assertEqual(parsed["status"], "R")
            self.assertEqual(parsed["diff_caps"]["aggregate_gained"], ["fs"])

            proc_tui = subprocess.run(
                [sys.executable, "-I", str(PROBE_SCRIPT), "--repo", str(repo), "--base", "HEAD", "--bin", DEFAULT_GARNET_BIN, "--tui"],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                check=True,
            )
            self.assertIn("GARNET CAPS GUARD  [R]", proc_tui.stdout)
            self.assertIn("authority-expanded", proc_tui.stdout)
            self.assertIn("enforced: false", proc_tui.stdout)
            self.assertIn("garnet sandbox --format human", proc_tui.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=2)
