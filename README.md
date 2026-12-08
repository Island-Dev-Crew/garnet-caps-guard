# Garnet Caps Guard — Omarchy Shell Plugin

`io.github.island-dev-crew.garnet-caps-guard` is a lightweight Omarchy `v4.5+` / `v4.6+` Quickshell bar widget and inspection panel that surfaces Garnet's declared capability-diff verdict (`garnet.diff-caps.machine/1`) on demand.

An independent project by Island Development Crew. Not affiliated with, sponsored by, or endorsed by Omarchy, 37signals, or DHH.

## Four Evidence States

The bar indicator renders all four Garnet evidence states explicitly and never collapses an unchecked or incomplete run into green:

- **`G`** — `garnet check` passed and `garnet diff-caps --machine` reported no declared capability expansion (`skipped_path_count == 0`).
- **`R`** — Declared capability surface expanded (`authority_expanded: true`), wildcard introduced, or `garnet check` emitted errors.
- **`U`** — Unverified (fail-closed): `garnet` binary missing, invalid repository/ref, unexpected exit code, malformed JSON, symlink refused, or `skipped_path_count` missing or nonzero.
- **`—`** — Not applicable: no `.garnet` files changed against the configured base ref.

## External Dependencies

Install Garnet via the Arch User Repository (`garnet-lang-bin`, providing `/usr/bin/garnet` with GPG-verified `v0.8.5` Linux binaries for both `x86_64` and Apple Silicon `aarch64`):

```bash
omarchy pkg aur add garnet-lang-bin
```

Python 3 standard library (`python3 -I`) and `git` are used locally by `scripts/garnet-caps-guard-probe.py` on explicit user click or refresh.

## Installation & Placement

```bash
omarchy plugin add https://github.com/Island-Dev-Crew/garnet-caps-guard
omarchy bar put io.github.island-dev-crew.garnet-caps-guard --section right
```

Local validation during development:

```bash
omarchy plugin validate ~/.config/omarchy/plugins/io.github.island-dev-crew.garnet-caps-guard
qmllint -I "$OMARCHY_PATH/shell" ~/.config/omarchy/plugins/io.github.island-dev-crew.garnet-caps-guard/*.qml
omarchy-shell shell rescanPlugins
```

## Usage

- **Idle by default:** starts zero background polling timers and runs zero processes until clicked.
- **Left click** toggles the inspection panel (`Panel.qml`) and runs an on-demand probe of the configured repository.
- **Right click** refreshes the four-state badge directly.
- **Inspect in TUI** opens a Ghostty terminal via `omarchy-launch-tui` showing verbatim `garnet.diff-caps.machine/1`, `garnet check`, latest `garnet-evidence` `packet.sha256`, and `garnet sandbox --format human` output.
- Configure `garnetBin` to `"garnet-nightly"` once `garnet-lang-nightly-bin` is installed side-by-side; both Production `v0.8.5` and Nightly speak `garnet.diff-caps.machine/1`.

## Security & Scope Notice

- **Unsandboxed shell runtime:** As documented by Omarchy, Quickshell plugins run unsandboxed inside the user's `omarchy-shell` process.
- **Declared surface only:** `garnet diff-caps --machine` inspects declared `@caps(...)` capability surfaces and does not prove absence of undeclared authority. On Garnet `v0.8.5`, `garnet sandbox` performs policy generation (`enforced: false`) rather than self-applying Linux seccomp.
- **Minimal attack surface:** This plugin does not use sudo or pkexec. It ships zero bundled executable binaries, zero symlinks, zero network requests, and sets `textFormat: Text.PlainText` on every panel `Text` element while sanitizing tooltip strings.

## Removal

```bash
omarchy plugin remove io.github.island-dev-crew.garnet-caps-guard
```

## License

Dual-licensed under MIT (`LICENSE-MIT`) or Apache-2.0 (`LICENSE-APACHE`), matching `Island-Dev-Crew/garnet`.
