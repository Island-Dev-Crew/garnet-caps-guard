import QtQuick
import qs.Commons
import qs.Commons as Commons
import qs.Ui

// Garnet Caps Guard — Inspection Panel (loaded internally from BarWidget.qml)
// Every Text element explicitly sets `textFormat: Text.PlainText` to prevent
// markup injection from untrusted repository paths, branch names, or CLI output.
PopupCard {
  id: panel

  property color barForeground: Commons.Color.popups.text
  property string guardStatus: "U"
  property bool probing: false
  property var probeReport: null
  property string probeError: ""
  property var strings: null

  signal refreshRequested()
  signal inspectTuiRequested()

  contentWidth: panel.fittedContentWidth(Style.space(360))
  contentHeight: panel.fittedContentHeight(contentColumn.implicitHeight)

  function tr(key, fallback) {
    return panel.strings ? panel.strings.t(key) : fallback
  }

  function statusBannerText() {
    if (panel.probing) return tr("state.probing", "Running on-demand probe...")
    if (panel.guardStatus === "G") return tr("status.G", "G · No capability expansion")
    if (panel.guardStatus === "R") return tr("status.R", "R · Authority expanded or check error")
    if (panel.guardStatus === "NA") return tr("status.NA", "\u2014 · No .garnet changes")
    return tr("status.U", "U · Unverified (fail-closed)")
  }

  function fieldOrDash(obj, key) {
    if (!obj || obj[key] === undefined || obj[key] === null || obj[key] === "") return "\u2014"
    return String(obj[key])
  }

  function joinArray(arr) {
    if (!Array.isArray(arr) || arr.length === 0) return "none"
    return arr.map(function(v) { return String(v) }).join(", ")
  }

  function expandedFunctionsSummary(diffObj) {
    if (!diffObj || !Array.isArray(diffObj.functions_caps_expanded) || diffObj.functions_caps_expanded.length === 0) {
      return "none"
    }
    return diffObj.functions_caps_expanded.map(function(entry) {
      var name = entry && entry.name ? String(entry.name) : "unknown"
      var gained = entry && Array.isArray(entry.gained) ? entry.gained.join(",") : ""
      return name + (gained ? " (+" + gained + ")" : "")
    }).join("; ")
  }

  function skippedIsFailClosed(diffObj) {
    if (!diffObj) return false
    var s = diffObj.skipped_path_count
    return s === undefined || s === null || typeof s !== "number" || s !== 0
  }

  function checkSummaryLine(rep) {
    if (!rep || !rep.check) return "\u2014"
    var c = rep.check
    var errs = c.errors !== undefined ? Commons.I18n.formatNumber(c.errors) : "?"
    var warns = c.warnings !== undefined ? Commons.I18n.formatNumber(c.warnings) : "?"
    var files = c.files_checked !== undefined ? Commons.I18n.formatNumber(c.files_checked) : "0"
    return "files=" + files + " errors=" + errs + " warnings=" + warns + " ok=" + String(Boolean(c.ok))
  }

  Column {
    id: contentColumn
    width: parent.width
    spacing: Style.space(8)

    Row {
      width: parent.width
      spacing: Style.space(8)

      Text {
        textFormat: Text.PlainText
        text: panel.tr("title", "Garnet Caps Guard")
        color: panel.barForeground
        font.family: Style.font.family
        font.pixelSize: Style.font.subtitle
        font.bold: true
      }

      Text {
        textFormat: Text.PlainText
        text: "[" + panel.guardStatus + "]"
        color: Commons.Color.popups.text
        font.family: Style.font.family
        font.pixelSize: Style.font.body
        font.bold: true
      }
    }

    Text {
      width: parent.width
      wrapMode: Text.WordWrap
      textFormat: Text.PlainText
      text: panel.statusBannerText()
      color: Commons.Color.popups.text
      font.family: Style.font.family
      font.pixelSize: Style.font.body
      font.bold: true
    }

    Text {
      visible: panel.probeError.length > 0
      width: parent.width
      wrapMode: Text.WordWrap
      textFormat: Text.PlainText
      text: panel.probeError
      color: Commons.Color.popups.text
      font.family: Style.font.family
      font.pixelSize: Style.font.small
    }

    Text {
      visible: panel.probeReport !== null && panel.skippedIsFailClosed(panel.probeReport.diff_caps)
      width: parent.width
      wrapMode: Text.WordWrap
      textFormat: Text.PlainText
      text: panel.tr("warn.skipped", "Fail-closed: skipped_path_count missing or nonzero; green verdict refused.")
      color: Commons.Color.popups.text
      font.family: Style.font.family
      font.pixelSize: Style.font.small
      font.bold: true
    }

    Column {
      width: parent.width
      spacing: Style.space(4)

      Text {
        width: parent.width
        wrapMode: Text.WrapAnywhere
        textFormat: Text.PlainText
        text: panel.tr("label.repo", "Repository") + ": " + panel.fieldOrDash(panel.probeReport, "repo")
        color: Commons.Color.popups.text
        font.family: Style.font.family
        font.pixelSize: Style.font.small
      }

      Text {
        width: parent.width
        wrapMode: Text.WrapAnywhere
        textFormat: Text.PlainText
        text: panel.tr("label.refs", "HEAD / Base") + ": "
          + panel.fieldOrDash(panel.probeReport, "head_short") + " / "
          + panel.fieldOrDash(panel.probeReport, "base_ref")
          + " (" + panel.fieldOrDash(panel.probeReport, "garnet_version") + ")"
        color: Commons.Color.popups.text
        font.family: Style.font.family
        font.pixelSize: Style.font.small
      }

      Text {
        width: parent.width
        wrapMode: Text.WordWrap
        textFormat: Text.PlainText
        text: panel.tr("label.verdict", "diff-caps verdict") + ": "
          + (panel.probeReport && panel.probeReport.diff_caps ? panel.fieldOrDash(panel.probeReport.diff_caps, "verdict") : "\u2014")
          + " | " + panel.tr("label.band", "Capability band") + ": "
          + (panel.probeReport && panel.probeReport.diff_caps ? panel.fieldOrDash(panel.probeReport.diff_caps, "capability_band") : "\u2014")
        color: Commons.Color.popups.text
        font.family: Style.font.family
        font.pixelSize: Style.font.small
      }

      Text {
        width: parent.width
        wrapMode: Text.WordWrap
        textFormat: Text.PlainText
        text: panel.tr("label.gained", "Aggregate gained") + ": "
          + (panel.probeReport && panel.probeReport.diff_caps ? panel.joinArray(panel.probeReport.diff_caps.aggregate_gained) : "\u2014")
        color: Commons.Color.popups.text
        font.family: Style.font.family
        font.pixelSize: Style.font.small
      }

      Text {
        width: parent.width
        wrapMode: Text.WordWrap
        textFormat: Text.PlainText
        text: panel.tr("label.functions", "Functions expanded") + ": "
          + (panel.probeReport && panel.probeReport.diff_caps ? panel.expandedFunctionsSummary(panel.probeReport.diff_caps) : "\u2014")
        color: Commons.Color.popups.text
        font.family: Style.font.family
        font.pixelSize: Style.font.small
      }

      Text {
        width: parent.width
        wrapMode: Text.WordWrap
        textFormat: Text.PlainText
        text: panel.tr("label.skipped", "Skipped paths") + ": "
          + (panel.probeReport && panel.probeReport.diff_caps && panel.probeReport.diff_caps.skipped_path_count !== undefined && panel.probeReport.diff_caps.skipped_path_count !== null
            ? String(panel.probeReport.diff_caps.skipped_path_count)
            : "missing")
        color: Commons.Color.popups.text
        font.family: Style.font.family
        font.pixelSize: Style.font.small
      }

      Text {
        width: parent.width
        wrapMode: Text.WordWrap
        textFormat: Text.PlainText
        text: panel.tr("label.check", "garnet check") + ": " + panel.checkSummaryLine(panel.probeReport)
        color: Commons.Color.popups.text
        font.family: Style.font.family
        font.pixelSize: Style.font.small
      }

      Text {
        width: parent.width
        wrapMode: Text.WrapAnywhere
        textFormat: Text.PlainText
        text: panel.tr("label.packet", "Evidence packet") + ": "
          + (panel.probeReport && panel.probeReport.evidence_packet && panel.probeReport.evidence_packet.packet_sha256
            ? String(panel.probeReport.evidence_packet.packet_sha256)
            : "none found")
        color: Commons.Color.popups.text
        font.family: Style.font.family
        font.pixelSize: Style.font.small
      }
    }

    Row {
      width: parent.width
      spacing: Style.space(8)

      Button {
        text: panel.tr("action.refresh", "Refresh")
        enabled: !panel.probing
        onClicked: panel.refreshRequested()
      }

      Button {
        text: panel.tr("action.tui", "Inspect in TUI")
        onClicked: panel.inspectTuiRequested()
      }
    }

    Text {
      width: parent.width
      wrapMode: Text.WordWrap
      textFormat: Text.PlainText
      text: panel.tr("note.scope", "Scope: declared capability surface only (garnet.diff-caps.machine/1). On v0.8.5, garnet sandbox emits policy JSON with enforced: false. Quickshell plugins run unsandboxed inside omarchy-shell.")
      color: Commons.Color.popups.text
      font.family: Style.font.family
      font.pixelSize: Style.font.caption
      opacity: 0.78
    }
  }
}
