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

Install Garnet `v0.8.5` (Linux `x86_64` or Apple Silicon `aarch64`, `GLIBC_2.34` floor) from the signed GitHub Release (no shell-piped remote installer):

1. Download `garnet-0.8.5-<arch>-unknown-linux-gnu.tar.gz`, `SHA256SUMS`, and `SHA256SUMS.asc` from [Island-Dev-Crew/garnet v0.8.5](https://github.com/Island-Dev-Crew/garnet/releases/tag/v0.8.5) (signing key `7431F1BFAC2A395DE8975A3C3DB8CC713A6BCD50` at `https://garnet-lang.org/garnet-release-keys.asc`).
2. Verify the Ed25519 signature and SHA-256 checksum, then extract `bin/garnet` onto your `PATH` (for example `~/.local/bin/garnet`):

```bash
gpg --verify SHA256SUMS.asc SHA256SUMS
sha256sum -c --ignore-missing SHA256SUMS
tar -xzf garnet-0.8.5-x86_64-unknown-linux-gnu.tar.gz
mkdir -p ~/.local/bin && cp bin/garnet ~/.local/bin/garnet
```

*(For Apple Silicon Omarchy hosts, substitute `garnet-0.8.5-aarch64-unknown-linux-gnu.tar.gz`.)*

**Arch Linux `PKGBUILD` mirror (live today):** A matching GPG-verified Arch `PKGBUILD` and `.SRCINFO` are maintained at [Island-Dev-Crew/garnet-lang-bin](https://github.com/Island-Dev-Crew/garnet-lang-bin) and queued for the Arch User Repository (`garnet-lang-bin`) once Arch Linux reopens new AUR account registration.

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
- Configure `garnetBin` to `"garnet-nightly"` when a Garnet Nightly binary is installed side-by-side; both Production `v0.8.5` and Nightly speak `garnet.diff-caps.machine/1`.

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
