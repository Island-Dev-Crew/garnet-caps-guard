#!/usr/bin/env python3
"""Deterministic, fail-closed probe for io.github.island-dev-crew.garnet-caps-guard.

Invoked strictly on explicit user click/refresh from BarWidget.qml or via
`omarchy-launch-tui`. Uses Python standard library only (run with `python3 -I`).
Zero network access, zero shell=True, zero background polling, zero symlinks.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

PROBE_SCHEMA = "garnet.caps-guard.probe/1"
DIFF_CAPS_SCHEMAS = ("garnet.diff-caps.machine/1", "garnet.diff-caps/2")
SCOPE_NOTE = (
    "Declared capability surface inspection only (garnet.diff-caps.machine/1). "
    "Does not prove absence of undeclared authority. On v0.8.5, garnet sandbox "
    "emits policy JSON with enforced: false (policy generation only). "
    "Quickshell plugins run unsandboxed inside omarchy-shell."
)
SUBPROCESS_TIMEOUT_S = 15
MAX_FILE_BYTES = 16 * 1024 * 1024
SHA256_RE = re.compile(r"^[0-9a-fA-F]{64}$")
BAND_RE = re.compile(r"^(\d+)/(\d+)$")


def sanitize_plain_text(value: Any, max_len: int = 240) -> str:
    """Neutralize control chars and markup tokens for shared UI text sinks."""
    text = "" if value is None else str(value)
    text = re.sub(r"[\x00-\x1f\x7f]", " ", text)
    text = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return text.strip()[:max_len]


def _run_cmd(
    argv: list[str],
    cwd: Path | None = None,
    timeout: int = SUBPROCESS_TIMEOUT_S,
) -> tuple[int, str, str]:
    try:
        proc = subprocess.run(
            argv,
            cwd=str(cwd) if cwd is not None else None,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            shell=False,
        )
        return proc.returncode, proc.stdout, proc.stderr
    except FileNotFoundError:
        return 127, "", f"executable not found: {argv[0]}"
    except subprocess.TimeoutExpired:
        return 124, "", f"command timed out after {timeout}s"
    except OSError as exc:
        return 126, "", str(exc)


def resolve_garnet_bin(bin_arg: str) -> str | None:
    if not bin_arg or not bin_arg.strip():
        return None
    candidate = bin_arg.strip()
    if os.path.sep in candidate or (os.path.altsep and os.path.altsep in candidate):
        p = Path(candidate)
        if p.is_file() and os.access(p, os.X_OK):
            return str(p)
        return None
    return shutil.which(candidate)


def _git_clean_env() -> dict[str, str]:
    env = {}
    for k in ("PATH", "HOME", "LANG", "LC_ALL", "TMPDIR", "XDG_CONFIG_HOME"):
        if k in os.environ:
            env[k] = os.environ[k]
    return env


def _run_git(repo: Path, args: list[str]) -> tuple[int, bytes, str]:
    try:
        proc = subprocess.run(
            ["git", "-C", str(repo), *args],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=SUBPROCESS_TIMEOUT_S,
            shell=False,
            env=_git_clean_env(),
        )
        return proc.returncode, proc.stdout, proc.stderr.decode("utf-8", errors="replace")
    except (OSError, subprocess.TimeoutExpired) as exc:
        return 126, b"", str(exc)


def _extract_version_line(garnet_bin: str) -> str:
    rc, out, _ = _run_cmd([garnet_bin, "--version"])
    if rc != 0:
        return "unknown"
    for line in out.splitlines():
        s = line.strip()
        if s.startswith("garnet "):
            return s.split("(")[0].strip()
    return "unknown"


def _parse_band_rank(band: str) -> tuple[int, int]:
    m = BAND_RE.match(band.strip())
    if not m:
        return (0, 5)
    return (int(m.group(1)), int(m.group(2)))


def evaluate_diff_caps_payload(
    payload: Any,
    exit_code: int,
) -> dict[str, Any]:
    """Validate a single `garnet diff-caps --machine` payload fail-closed.

    Returns a normalized dict with `status` in {"G", "R", "U"} plus verbatim
    fields. Missing, non-integer, or nonzero `skipped_path_count` NEVER passes
    as green (`G`); it forces fail-closed `U` (unless an explicit expansion `R`
    was already reported, in which case `R` stands with `skipped_fail_closed=True`).
    """
    if not isinstance(payload, dict):
        return {
            "status": "U",
            "reason": "diff-caps output is not a JSON object",
            "skipped_fail_closed": True,
        }

    schema = payload.get("schema")
    if schema not in DIFF_CAPS_SCHEMAS:
        return {
            "status": "U",
            "reason": f"unexpected diff-caps schema: {schema!r}",
            "skipped_fail_closed": True,
        }

    if exit_code not in (0, 1):
        return {
            "status": "U",
            "reason": f"diff-caps exited with unexpected code {exit_code}",
            "skipped_fail_closed": True,
        }

    has_skip = "skipped_path_count" in payload
    skip_val = payload.get("skipped_path_count")
    skip_valid = (
        has_skip
        and isinstance(skip_val, int)
        and not isinstance(skip_val, bool)
        and skip_val == 0
    )

    expanded_flag = bool(
        payload.get("authority_expanded")
        or payload.get("wildcard_introduced")
        or exit_code == 1
    )

    verdict = payload.get("verdict")
    if not isinstance(verdict, str) or not verdict:
        return {
            "status": "U",
            "reason": "diff-caps payload missing verdict",
            "skipped_fail_closed": True,
        }

    if expanded_flag:
        status = "R"
        reason = "declared authority expanded"
    elif not skip_valid:
        status = "U"
        reason = (
            "skipped_path_count missing or non-integer"
            if (not has_skip or not isinstance(skip_val, int) or isinstance(skip_val, bool))
            else f"skipped_path_count is nonzero ({skip_val})"
        )
    else:
        status = "G"
        reason = "no declared authority expansion"

    gained = payload.get("aggregate_gained")
    if not isinstance(gained, list):
        gained = []
    funcs_exp = payload.get("functions_caps_expanded")
    if not isinstance(funcs_exp, list):
        funcs_exp = []

    return {
        "status": status,
        "reason": reason,
        "skipped_fail_closed": not skip_valid,
        "schema": schema,
        "verdict": verdict,
        "authority_expanded": bool(payload.get("authority_expanded", False)),
        "capability_band": str(payload.get("capability_band", "unknown")),
        "aggregate_gained": [str(x) for x in gained],
        "functions_caps_expanded": funcs_exp,
        "skipped_path_count": skip_val if (isinstance(skip_val, int) and not isinstance(skip_val, bool)) else None,
        "scope": str(payload.get("scope", "")),
        "exit_code": exit_code,
    }


def find_latest_evidence_packet(repo: Path, evidence_dir: Path | None) -> dict[str, Any] | None:
    root = evidence_dir if evidence_dir is not None else (repo / "evidence")
    if not root.exists() or not root.is_dir() or root.is_symlink():
        return None
    candidates: list[tuple[float, Path]] = []
    try:
        for entry in root.iterdir():
            if entry.is_symlink() or not entry.is_dir():
                continue
            sha_file = entry / "packet.sha256"
            if sha_file.is_symlink() or not sha_file.is_file():
                continue
            candidates.append((sha_file.stat().st_mtime, sha_file))
    except OSError:
        return None
    if not candidates:
        return None
    candidates.sort(key=lambda pair: pair[0], reverse=True)
    latest_sha_file = candidates[0][1]
    try:
        raw = latest_sha_file.read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        return None
    if not SHA256_RE.match(raw):
        return None

    totals_line = ""
    ladder = latest_sha_file.parent / "ladder.md"
    if ladder.is_file() and not ladder.is_symlink():
        try:
            for line in ladder.read_text(encoding="utf-8", errors="replace").splitlines():
                if "totals:" in line:
                    totals_line = line.strip()
                    break
        except OSError:
            pass

    return {
        "packet_dir": str(latest_sha_file.parent.relative_to(repo)) if latest_sha_file.is_relative_to(repo) else str(latest_sha_file.parent),
        "packet_sha256": raw.lower(),
        "totals": totals_line,
    }


def _collect_changed_garnet_files(repo: Path, base_oid: str) -> tuple[list[tuple[str, str]], str | None]:
    """Return list of (git_status, rel_path) for changed/untracked .garnet files."""
    rc, out, err = _run_git(
        repo,
        ["diff", "--name-status", "-z", "--no-renames", base_oid, "--", "*.garnet"],
    )
    if rc != 0:
        return [], f"git diff failed: {err.strip()}"

    tokens = [t for t in out.split(b"\x00") if t]
    seen: dict[str, str] = {}
    i = 0
    while i + 1 < len(tokens):
        st = tokens[i].decode("utf-8", errors="replace")
        rel = tokens[i + 1].decode("utf-8", errors="replace")
        seen[rel] = st
        i += 2

    rc_u, out_u, err_u = _run_git(
        repo,
        ["ls-files", "--others", "--exclude-standard", "-z", "--", "*.garnet"],
    )
    if rc_u != 0:
        return [], f"git ls-files failed: {err_u.strip()}"
    for raw_rel in out_u.split(b"\x00"):
        if not raw_rel:
            continue
        rel = raw_rel.decode("utf-8", errors="replace")
        seen.setdefault(rel, "A")

    return sorted(((st, rel) for rel, st in seen.items()), key=lambda x: x[1]), None


def _base_report(
    repo: str,
    base_ref: str,
    status: str,
    error: str | None = None,
    head_short: str = "",
    garnet_version: str = "",
) -> dict[str, Any]:
    badge = "\u2014" if status == "NA" else status
    return {
        "schema": PROBE_SCHEMA,
        "status": status,
        "badge": badge,
        "repo": repo,
        "head_short": head_short,
        "base_ref": base_ref,
        "garnet_version": garnet_version,
        "changed_files": [],
        "diff_caps": None,
        "check": {"files_checked": 0, "errors": 0, "warnings": 0, "ok": status in ("G", "NA")},
        "evidence_packet": None,
        "sandbox_human": None,
        "scope_note": SCOPE_NOTE,
        "error": error,
    }


def probe_repository(
    repo_path: Path,
    base_ref: str = "HEAD",
    bin_arg: str = "garnet",
    evidence_dir: Path | None = None,
    include_sandbox: bool = False,
) -> dict[str, Any]:
    repo_str = str(repo_path)

    # 1. Fail closed to U if garnet binary cannot be resolved.
    garnet_bin = resolve_garnet_bin(bin_arg)
    if not garnet_bin:
        return _base_report(
            repo_str,
            base_ref,
            "U",
            error=f"garnet binary not found: {bin_arg}",
        )
    garnet_ver = _extract_version_line(garnet_bin)

    # 2. Verify repository and git refs.
    if not repo_path.exists() or not repo_path.is_dir() or repo_path.is_symlink():
        return _base_report(
            repo_str,
            base_ref,
            "U",
            error="repository path is missing, not a directory, or a symlink",
            garnet_version=garnet_ver,
        )

    rc_head, out_head, err_head = _run_git(repo_path, ["rev-parse", "--short=8", "HEAD"])
    if rc_head != 0:
        return _base_report(
            repo_str,
            base_ref,
            "U",
            error=f"not a git repository with HEAD: {err_head.strip()}",
            garnet_version=garnet_ver,
        )
    head_short = out_head.decode("utf-8", errors="replace").strip()

    rc_base, out_base, err_base = _run_git(
        repo_path,
        ["rev-parse", "--verify", "--end-of-options", f"{base_ref}^{{commit}}"],
    )
    if rc_base != 0:
        return _base_report(
            repo_str,
            base_ref,
            "U",
            error=f"unable to resolve base ref '{base_ref}': {err_base.strip()}",
            head_short=head_short,
            garnet_version=garnet_ver,
        )
    base_oid = out_base.decode("utf-8", errors="replace").strip()

    packet = find_latest_evidence_packet(repo_path, evidence_dir)

    # 3. Collect changed/untracked .garnet files.
    changed, ch_err = _collect_changed_garnet_files(repo_path, base_oid)
    if ch_err is not None:
        rep = _base_report(repo_str, base_ref, "U", error=ch_err, head_short=head_short, garnet_version=garnet_ver)
        rep["evidence_packet"] = packet
        return rep

    if not changed:
        rep = _base_report(repo_str, base_ref, "NA", head_short=head_short, garnet_version=garnet_ver)
        rep["evidence_packet"] = packet
        return rep

    # 4. Run garnet check + garnet diff-caps across every changed .garnet file.
    agg_gained: set[str] = set()
    agg_funcs: list[dict[str, Any]] = []
    skipped_total: int | None = 0
    lowest_band = "5/5"
    last_scope = ""
    any_expanded = False
    any_unverified = False
    unverified_reasons: list[str] = []
    check_files = 0
    check_errors = 0
    check_warnings = 0
    check_ok = True
    first_live_file: Path | None = None
    per_file_records: list[dict[str, Any]] = []

    with tempfile.TemporaryDirectory(prefix="garnet-caps-guard-") as tmp_str:
        tmp_dir = Path(tmp_str)
        empty_base = tmp_dir / "_empty_base.garnet"
        empty_base.write_text("", encoding="utf-8")

        for idx, (git_st, rel_path) in enumerate(changed):
            if Path(rel_path).is_absolute() or ".." in Path(rel_path).parts:
                any_unverified = True
                unverified_reasons.append(f"unsafe relative path: {rel_path}")
                continue

            live_file = repo_path / rel_path
            if git_st.startswith("D") or not live_file.exists():
                # Deleted file cannot expand capability surface; record cleanly.
                per_file_records.append({"path": rel_path, "git_status": git_st, "status": "G"})
                continue

            if live_file.is_symlink() or not live_file.is_file():
                any_unverified = True
                unverified_reasons.append(f"symlink or non-regular file refused: {rel_path}")
                per_file_records.append({"path": rel_path, "git_status": git_st, "status": "U"})
                continue

            try:
                if live_file.stat().st_size > MAX_FILE_BYTES:
                    any_unverified = True
                    unverified_reasons.append(f"file exceeds size limit: {rel_path}")
                    continue
            except OSError as exc:
                any_unverified = True
                unverified_reasons.append(str(exc))
                continue

            if first_live_file is None:
                first_live_file = live_file

            # 4a. garnet check --format json
            rc_chk, out_chk, err_chk = _run_cmd([garnet_bin, "check", "--format", "json", str(live_file)])
            check_files += 1
            try:
                chk_json = json.loads(out_chk)
                summary = chk_json.get("summary")
                if not isinstance(summary, dict) or not isinstance(summary.get("errors"), int):
                    raise ValueError("missing summary.errors")
                errs_n = int(summary["errors"])
                warns_n = int(summary.get("warnings", 0))
                ok_flag = bool(summary.get("ok", False))
                check_errors += errs_n
                check_warnings += warns_n
                if errs_n > 0 or not ok_flag or rc_chk != 0:
                    check_ok = False
            except (ValueError, TypeError, json.JSONDecodeError):
                any_unverified = True
                check_ok = False
                unverified_reasons.append(
                    f"malformed garnet check JSON for {rel_path} (exit {rc_chk}): {err_chk.strip()[:120]}"
                )

            # 4b. Materialize base file (or empty base for newly added .garnet file)
            if git_st.startswith("A"):
                base_file = empty_base
            else:
                rc_show, base_bytes, err_show = _run_git(repo_path, ["show", f"{base_oid}:{rel_path}"])
                if rc_show != 0:
                    any_unverified = True
                    unverified_reasons.append(f"git show failed for {rel_path}: {err_show.strip()[:120]}")
                    continue
                base_file = tmp_dir / f"base_{idx}.garnet"
                base_file.write_bytes(base_bytes)

            # 4c. garnet diff-caps --machine
            rc_dc, out_dc, err_dc = _run_cmd([garnet_bin, "diff-caps", "--machine", str(base_file), str(live_file)])
            try:
                dc_payload = json.loads(out_dc)
            except json.JSONDecodeError:
                any_unverified = True
                skipped_total = None
                unverified_reasons.append(
                    f"malformed diff-caps JSON for {rel_path} (exit {rc_dc}): {err_dc.strip()[:120]}"
                )
                per_file_records.append({"path": rel_path, "git_status": git_st, "status": "U"})
                continue

            ev = evaluate_diff_caps_payload(dc_payload, rc_dc)
            per_file_records.append({"path": rel_path, "git_status": git_st, "status": ev["status"]})

            if ev["status"] == "R":
                any_expanded = True
            if ev["status"] == "U" or ev.get("skipped_fail_closed"):
                any_unverified = True
                unverified_reasons.append(f"{rel_path}: {ev['reason']}")

            for cap in ev.get("aggregate_gained", []):
                agg_gained.add(cap)
            for fn in ev.get("functions_caps_expanded", []):
                if isinstance(fn, dict):
                    agg_funcs.append({"file": rel_path, **fn})

            sk = ev.get("skipped_path_count")
            if sk is None:
                skipped_total = None
            elif skipped_total is not None:
                skipped_total += sk

            band = ev.get("capability_band")
            if isinstance(band, str) and BAND_RE.match(band):
                if _parse_band_rank(band) < _parse_band_rank(lowest_band):
                    lowest_band = band
            if ev.get("scope"):
                last_scope = ev["scope"]

    if any_expanded or (not check_ok and check_errors > 0):
        overall = "R"
        verdict = "authority-expanded" if any_expanded else "check-error"
    elif any_unverified or skipped_total is None or skipped_total != 0:
        overall = "U"
        verdict = "unverified"
    else:
        overall = "G"
        verdict = "no-authority-expansion"

    sandbox_text = None
    if include_sandbox and first_live_file is not None:
        rc_sb, out_sb, err_sb = _run_cmd([garnet_bin, "sandbox", "--format", "human", str(first_live_file)])
        sandbox_text = out_sb.strip() if rc_sb == 0 else f"(sandbox unavailable: {err_sb.strip()})"

    return {
        "schema": PROBE_SCHEMA,
        "status": overall,
        "badge": overall,
        "repo": repo_str,
        "head_short": head_short,
        "base_ref": base_ref,
        "garnet_version": garnet_ver,
        "changed_files": per_file_records,
        "diff_caps": {
            "schema": "garnet.diff-caps.machine/1",
            "verdict": verdict,
            "authority_expanded": any_expanded,
            "capability_band": lowest_band,
            "aggregate_gained": sorted(agg_gained),
            "functions_caps_expanded": agg_funcs,
            "skipped_path_count": skipped_total,
            "scope": last_scope,
        },
        "check": {
            "files_checked": check_files,
            "errors": check_errors,
            "warnings": check_warnings,
            "ok": check_ok,
        },
        "evidence_packet": packet,
        "sandbox_human": sandbox_text,
        "scope_note": SCOPE_NOTE,
        "error": "; ".join(unverified_reasons) if unverified_reasons else None,
    }


def format_tui_report(report: dict[str, Any]) -> str:
    lines = [
        "========================================================================",
        f"  GARNET CAPS GUARD  [{report['badge']}]  status={report['status']}",
        "========================================================================",
        f"  Repository : {report['repo']}",
        f"  HEAD / Base: {report['head_short'] or '-'} / {report['base_ref']}",
        f"  Toolchain  : {report['garnet_version'] or 'unavailable'}",
    ]
    dc = report.get("diff_caps")
    if isinstance(dc, dict):
        lines.extend([
            "------------------------------------------------------------------------",
            "  garnet.diff-caps.machine/1",
            f"  verdict                 : {dc.get('verdict')}",
            f"  capability_band         : {dc.get('capability_band')}",
            f"  aggregate_gained        : {', '.join(dc.get('aggregate_gained') or []) or 'none'}",
            f"  functions_caps_expanded : {json.dumps(dc.get('functions_caps_expanded') or [])}",
            f"  skipped_path_count      : {dc.get('skipped_path_count')}",
        ])
    chk = report.get("check") or {}
    lines.extend([
        "------------------------------------------------------------------------",
        f"  garnet check : files={chk.get('files_checked', 0)} errors={chk.get('errors', 0)} "
        f"warnings={chk.get('warnings', 0)} ok={chk.get('ok')}",
    ])
    pkt = report.get("evidence_packet")
    if isinstance(pkt, dict) and pkt.get("packet_sha256"):
        lines.append(f"  packet.sha256: {pkt['packet_sha256']} ({pkt.get('packet_dir', '')})")
        if pkt.get("totals"):
            lines.append(f"  packet totals: {pkt['totals']}")
    else:
        lines.append("  packet.sha256: none found")

    if report.get("sandbox_human"):
        lines.extend([
            "------------------------------------------------------------------------",
            "  garnet sandbox --format human (first changed .garnet file):",
            *[f"    {ln}" for ln in str(report["sandbox_human"]).splitlines()],
        ])
    if report.get("error"):
        lines.extend([
            "------------------------------------------------------------------------",
            f"  fail-closed note: {report['error']}",
        ])
    lines.extend([
        "------------------------------------------------------------------------",
        f"  {report['scope_note']}",
        "========================================================================",
    ])
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Deterministic, fail-closed probe for Garnet Caps Guard (Omarchy Quickshell plugin)."
    )
    parser.add_argument("--repo", default=".", help="Path to git repository to inspect")
    parser.add_argument("--base", default="HEAD", help="Git base ref to diff against (default: HEAD)")
    parser.add_argument("--bin", dest="garnet_bin", default="garnet", help="Garnet binary name or path")
    parser.add_argument("--evidence-dir", default="", help="Optional evidence packet directory")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--json", action="store_true", help="Emit single JSON payload (default)")
    mode.add_argument("--tui", action="store_true", help="Render human-readable TUI report")
    args = parser.parse_args(argv)

    ev_dir = Path(args.evidence_dir) if args.evidence_dir else None
    report = probe_repository(
        repo_path=Path(args.repo),
        base_ref=args.base,
        bin_arg=args.garnet_bin,
        evidence_dir=ev_dir,
        include_sandbox=bool(args.tui),
    )

    if args.tui:
        print(format_tui_report(report))
    else:
        print(json.dumps(report, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
