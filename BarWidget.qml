import QtQuick
import Quickshell.Io
import qs.Commons
import qs.Commons as Commons
import qs.Ui

// Garnet Caps Guard — Omarchy v4.5+/v4.6+ Bar Widget
// Idle by default: starts ZERO background polling timers or startup processes.
// Refreshes strictly on explicit user click or the panel Refresh button.
BarWidget {
  id: root
  moduleName: "io.github.island-dev-crew.garnet-caps-guard"
  implicitWidth: button.implicitWidth
  implicitHeight: button.implicitHeight

  // Named guardStatus (never `state`) to avoid colliding with Item.state.
  property string guardStatus: "U"
  property bool hasProbed: false
  property bool popupOpen: false
  property bool probing: false

  // User-configurable inspection target (override via shell plugin settings).
  property string repoPath: ""
  property string baseRef: "HEAD"
  property string garnetBin: "garnet"

  property var probeReport: null
  property string probeError: ""

  readonly property string probeScriptPath: {
    var url = String(Qt.resolvedUrl("scripts/garnet-caps-guard-probe.py"))
    return url.indexOf("file://") === 0 ? url.slice(7) : url
  }

  Commons.Translations {
    id: strings
    directory: Qt.resolvedUrl("i18n")
  }

  function close() {
    popupOpen = false
  }

  // Neutralize markup characters before passing any dynamic string to shared
  // Omarchy components whose internal Text.textFormat cannot be set directly.
  function sanitizePlainText(value) {
    return String(value === undefined || value === null ? "" : value)
      .replace(/[\u0000-\u001f\u007f]/g, " ")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .trim()
      .slice(0, 240)
  }

  function isSafeArg(value, pattern) {
    return typeof value === "string" && value.length > 0 && value.length <= 256 && pattern.test(value)
  }

  function shellQuote(value) {
    return "'" + String(value).replace(/'/g, "'\\''") + "'"
  }

  function resolvedRepoPath() {
    var trimmed = String(root.repoPath || "").trim()
    if (trimmed.length > 0) return trimmed
    return "."
  }

  function resolvedBaseRef() {
    var trimmed = String(root.baseRef || "").trim()
    return isSafeArg(trimmed, /^[A-Za-z0-9._\/~^-]+$/) ? trimmed : "HEAD"
  }

  function resolvedGarnetBin() {
    var trimmed = String(root.garnetBin || "").trim()
    return isSafeArg(trimmed, /^[A-Za-z0-9._\/-]+$/) ? trimmed : "garnet"
  }

  function badgeGlyph() {
    if (root.guardStatus === "G") return "G"
    if (root.guardStatus === "R") return "R"
    if (root.guardStatus === "NA") return "\u2014"
    return "U"
  }

  function currentTooltip() {
    if (!root.hasProbed) return sanitizePlainText(strings.t("tooltip.idle"))
    if (root.guardStatus === "G") return sanitizePlainText(strings.t("tooltip.G"))
    if (root.guardStatus === "R") return sanitizePlainText(strings.t("tooltip.R"))
    if (root.guardStatus === "NA") return sanitizePlainText(strings.t("tooltip.NA"))
    return sanitizePlainText(strings.t("tooltip.U"))
  }

  // Fail-closed post-validation in QML: never trust a green status unless
  // skipped_path_count is present, integer, and strictly zero.
  function applyProbePayload(rawText, exitCode) {
    root.probing = false
    root.hasProbed = true
    if (exitCode !== 0) {
      root.guardStatus = "U"
      root.probeReport = null
      root.probeError = "Probe process exited with code " + String(exitCode)
      return
    }
    var parsed = null
    try {
      parsed = JSON.parse(rawText)
    } catch (err) {
      root.guardStatus = "U"
      root.probeReport = null
      root.probeError = "Malformed JSON from probe"
      return
    }
    if (!parsed || typeof parsed !== "object") {
      root.guardStatus = "U"
      root.probeReport = null
      root.probeError = "Empty probe response"
      return
    }
    var status = String(parsed.status || "U")
    if (status !== "G" && status !== "R" && status !== "U" && status !== "NA") {
      status = "U"
    }
    if (status === "G") {
      var diffObj = parsed.diff_caps
      var skipVal = diffObj && typeof diffObj === "object" ? diffObj.skipped_path_count : null
      if (typeof skipVal !== "number" || !isFinite(skipVal) || Math.floor(skipVal) !== skipVal || skipVal !== 0) {
        status = "U"
        parsed.status = "U"
        parsed.badge = "U"
        parsed.fail_closed_reason = "skipped_path_count missing or nonzero"
      }
    }
    root.guardStatus = status
    root.probeReport = parsed
    root.probeError = parsed.error ? String(parsed.error) : ""
  }

  function runProbe() {
    if (root.probing) return
    root.probing = true
    root.probeError = ""
    probeProcess.command = [
      "python3", "-I", root.probeScriptPath,
      "--repo", root.resolvedRepoPath(),
      "--base", root.resolvedBaseRef(),
      "--bin", root.resolvedGarnetBin(),
      "--json"
    ]
    probeProcess.running = true
  }

  function launchTui() {
    var repo = root.resolvedRepoPath()
    var base = root.resolvedBaseRef()
    var bin = root.resolvedGarnetBin()
    if (!isSafeArg(repo, /^[A-Za-z0-9._\/~ -]+$/)) {
      root.probeError = "Repository path contains unsafe characters for TUI launch"
      return
    }
    var cmd = "omarchy-launch-tui python3 -I "
      + shellQuote(root.probeScriptPath)
      + " --repo " + shellQuote(repo)
      + " --base " + shellQuote(base)
      + " --bin " + shellQuote(bin)
      + " --tui"
    root.bar.run(cmd)
  }

  Process {
    id: probeProcess
    running: false
    stdout: StdioCollector {
      id: probeStdout
      onStreamFinished: {}
    }
    onExited: function(exitCode, exitStatus) {
      root.applyProbePayload(probeStdout.text, exitCode)
    }
  }

  WidgetButton {
    id: button
    anchors.fill: parent
    bar: root.bar
    text: root.vertical ? root.badgeGlyph() : ("\u25C6 " + root.badgeGlyph())
    active: root.guardStatus === "R"
    tooltipText: root.currentTooltip()
    onPressed: function(mouseButton) {
      if (mouseButton === Qt.RightButton) {
        root.runProbe()
        return
      }
      root.popupOpen = !root.popupOpen
      if (root.popupOpen && !root.probing) {
        root.runProbe()
      }
    }
  }

  Panel {
    id: detailsPanel
    anchorItem: root
    bar: root.bar
    owner: root
    open: root.popupOpen
    barForeground: root.barForeground
    guardStatus: root.guardStatus
    probing: root.probing
    probeReport: root.probeReport
    probeError: root.probeError
    strings: strings
    onRefreshRequested: root.runProbe()
    onInspectTuiRequested: root.launchTui()
  }
}
