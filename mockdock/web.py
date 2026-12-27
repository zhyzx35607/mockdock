"""Browser UI served by the local mock API."""


def index_html():
    """Return the self-contained route browser and request playground."""
    return r'''<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Mockdock · 本地接口</title>
  <link rel="icon" href="data:,">
  <style>
    :root { color-scheme: light; font-family: Inter, "Noto Sans SC", "Microsoft YaHei", sans-serif; color: #202b37; background: #f4f6f8; }
    * { box-sizing: border-box; }
    body { margin: 0; }
    header { display: flex; align-items: center; gap: 14px; padding: 14px 28px; color: #f8fafc; background: #172a3a; }
    header strong { font-size: 19px; letter-spacing: .02em; }
    header span { color: #bfd0dc; font-size: 13px; }
    .tabs { display: flex; gap: 6px; margin-left: auto; }
    .tab { padding: 9px 13px; border: 1px solid transparent; border-radius: 6px; color: #dbe6eb; background: transparent; font: inherit; cursor: pointer; }
    .tab:hover, .tab.active { border-color: #526675; color: #fff; background: #263c4c; }
    main { display: grid; grid-template-columns: minmax(245px, 310px) minmax(0, 1fr); gap: 20px; max-width: 1440px; margin: 0 auto; padding: 22px; }
    main.import-page { display: block; }
    [hidden] { display: none !important; }
    aside, article { background: #fff; border: 1px solid #e2e7eb; border-radius: 10px; box-shadow: 0 3px 12px #10203008; }
    aside { overflow: hidden; align-self: start; }
    .side-title { padding: 16px 18px; border-bottom: 1px solid #edf0f2; font-weight: 650; }
    .global-scenario-panel { grid-column: 1 / -1; padding: 18px 22px; border: 1px solid #e2e7eb; border-radius: 10px; background: #fff; box-shadow: 0 3px 12px #10203008; }
    .global-scenario-panel h2 { margin: 0 0 7px; font-size: 17px; }
    .global-scenario-help { margin: 0 0 14px; color: #70808e; font-size: 13px; line-height: 1.7; }
    .global-scenario-controls { display: flex; align-items: end; gap: 12px; }
    .global-scenario-control { display: grid; flex: 1; gap: 7px; min-width: 0; }
    .global-scenario-control select { min-width: 0; }
    .global-scenario-controls button { flex: 0 0 auto; }
    .global-scenario-current { margin: 12px 0 5px; color: #315548; font-size: 13px; overflow-wrap: anywhere; }
    .global-scenario-status { min-height: 18px; color: #71808c; font-size: 12px; }
    #routes { max-height: calc(100vh - 130px); overflow: auto; padding: 8px; }
    .route-export-toolbar { padding: 10px 16px; border-bottom: 1px solid #edf0f2; }
    .route-export-toolbar > button { width: 100%; }
    #postman-export-panel { margin-top: 9px; }
    #openapi-export-status { display: block; margin-top: 8px; color: #71808c; font-size: 12px; line-height: 1.5; overflow-wrap: anywhere; }
    #openapi-export-status.warning { color: #8a5b12; }
    .route { display: flex; gap: 10px; width: 100%; padding: 11px 10px; border: 0; border-radius: 7px; text-align: left; color: inherit; background: transparent; cursor: pointer; }
    .route:hover, .route.active { background: #f0f5f7; }
    .route-path { overflow-wrap: anywhere; font: 13px/1.5 "IBM Plex Mono", monospace; }
    .method { flex: 0 0 48px; padding-top: 1px; color: #14765b; font: 700 11px/1.7 "IBM Plex Mono", monospace; }
    article { min-width: 0; padding: 24px; }
    h1 { margin: 0 0 5px; font-size: 21px; font-weight: 650; }
    .subtitle { margin: 0 0 24px; color: #70808e; font-size: 13px; }
    .field { display: grid; gap: 7px; margin: 16px 0; }
    .postman-export { margin: 12px 0; padding: 12px 14px; border: 1px solid #dfe6ea; border-radius: 7px; background: #fbfcfc; }
    .postman-export summary { color: #344754; font-size: 13px; font-weight: 650; cursor: pointer; }
    .postman-export-option { display: flex; align-items: center; gap: 8px; margin: 8px 0; color: #445563; font-size: 13px; font-weight: 500; }
    .postman-export-option input { width: 16px; min-height: 16px; margin: 0; accent-color: #167b60; }
    label, .label { color: #445563; font-size: 13px; font-weight: 600; }
    .hint { color: #82909a; font-weight: 400; }
    .section-title { margin: 24px 0 4px; font-size: 15px; font-weight: 650; }
    .variant-panel { margin: 20px 0; padding: 16px; border: 1px solid #dfe6ea; border-radius: 8px; background: #fbfcfc; }
    .variant-panel .section-title { margin-top: 0; }
    .variant-toolbar { display: flex; align-items: end; gap: 10px; }
    .variant-toolbar-control { display: grid; flex: 1; gap: 5px; min-width: 0; }
    .variant-toolbar-control select { min-width: 0; }
    .variant-toolbar button { flex: 0 0 auto; }
    .variant-editor { margin-top: 12px; padding-top: 4px; border-top: 1px solid #e5eaed; }
    .variant-fields { display: grid; grid-template-columns: 1fr 150px; gap: 0 12px; }
    .variant-fields .wide { grid-column: 1 / -1; }
    .variant-fields textarea { min-height: 105px; }
    .variant-flag { display: flex; align-items: center; gap: 8px; min-height: 40px; color: #445563; font-size: 13px; }
    .variant-flag input { width: auto; min-height: auto; margin: 0; accent-color: #167b60; }
    .variant-actions { display: flex; align-items: center; flex-wrap: wrap; gap: 8px; margin-top: 10px; }
    .variant-actions .error, .variant-status.error { color: #ae3434; }
    .variant-status { color: #71808c; font-size: 12px; }
    .template-variables { display: flex; flex-wrap: wrap; align-items: center; gap: 7px; margin: 9px 0 13px; }
    .template-variables strong { margin-right: 3px; color: #445563; font-size: 12px; }
    .template-variables button { padding: 5px 8px; border: 1px solid #d4dde2; border-radius: 5px; color: #28516a; background: #fff; font: 11px "IBM Plex Mono", monospace; cursor: pointer; }
    .template-variables button:hover { background: #eff5f7; }
    .template-actions { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 10px; }
    .template-panel { margin: 20px 0; padding: 16px; border: 1px solid #dfe6ea; border-radius: 8px; background: #fbfcfc; }
    .template-panel .section-title { margin-top: 0; }
    .template-panel textarea { min-height: 150px; font-family: "IBM Plex Mono", monospace; font-size: 12px; }
    .template-preview { max-height: 300px; overflow: auto; padding: 12px; border: 1px solid #e1e7ea; border-radius: 6px; background: #fff; white-space: pre-wrap; overflow-wrap: anywhere; }
    .playback-toolbar, .playback-actions, .playback-step-controls { display: flex; align-items: center; flex-wrap: wrap; gap: 8px; }
    .playback-toolbar { margin: 12px 0; }
    .playback-toolbar label { min-width: 90px; }
    .playback-toolbar select { flex: 1; min-width: 180px; }
    .playback-progress { margin: 10px 0; padding: 10px 12px; border-radius: 6px; color: #315548; background: #eaf4ef; font-size: 13px; }
    .playback-steps { display: grid; gap: 8px; margin: 12px 0; }
    .playback-step { display: grid; grid-template-columns: minmax(0, 1fr) 110px auto; align-items: end; gap: 8px; padding: 10px; border: 1px solid #dfe6ea; border-radius: 7px; background: #fff; }
    .playback-step label { display: grid; gap: 6px; }
    .playback-step input, .playback-step select { min-width: 0; }
    .playback-step-controls button { min-height: 36px; padding: 0 9px; }
    .playback-actions { margin-top: 12px; }
    .playback-help { margin: 0 0 10px; color: #70808e; font-size: 13px; }
    .rule-list { display: grid; gap: 10px; margin-top: 12px; }
    .rule-card { padding: 13px; border: 1px solid #dfe6ea; border-radius: 7px; background: #fff; }
    .rule-head, .rule-controls, .condition-head { display: flex; align-items: center; flex-wrap: wrap; gap: 8px; }
    .rule-head input[type="text"] { flex: 1; min-width: 140px; }
    .rule-head .rule-enabled { display: flex; align-items: center; gap: 5px; white-space: nowrap; }
    .rule-enabled input, .rule-condition input[type="checkbox"] { width: auto; min-height: auto; }
    .rule-controls { margin-top: 9px; }
    .rule-controls select { flex: 1; min-width: 150px; }
    .rule-card button { min-height: 34px; padding: 0 10px; border: 1px solid #cfd7dd; border-radius: 6px; color: #344754; background: #fff; cursor: pointer; }
    .rule-card button:hover { background: #f4f7f8; }
    .rule-condition { display: grid; grid-template-columns: minmax(105px, .75fr) minmax(120px, 1fr) minmax(100px, .7fr) minmax(120px, 1fr) auto; align-items: center; gap: 7px; margin-top: 8px; }
    .rule-condition select, .rule-condition input { min-width: 0; min-height: 36px; padding: 7px 8px; }
    .rule-actions { display: flex; flex-wrap: wrap; gap: 7px; margin-top: 10px; }
    .rule-status { min-height: 18px; margin: 10px 0 0; color: #71808c; font-size: 12px; }
    .rule-status.error { color: #ae3434; }
    .response-rule-info { padding: 9px 14px; border-top: 1px solid #e1e7eb; color: #445563; background: #fff; font-size: 12px; }
    .scenario-description { min-height: 20px; margin: -5px 0 16px; color: #70808e; font-size: 13px; }
    .scenario-summary { padding: 1px 14px 10px; border: 1px solid #e5eaed; border-radius: 7px; background: #fbfcfc; }
    .scenario-hint { margin: -8px 0 16px; color: #71808c; font-size: 12px; }
    .code-examples { margin: 22px 0 8px; padding: 15px; border: 1px solid #dfe6ea; border-radius: 8px; background: #fbfcfc; }
    .code-example-toolbar, .code-example-actions { display: flex; align-items: center; flex-wrap: wrap; gap: 8px; }
    .code-example-toolbar { justify-content: space-between; margin-bottom: 10px; }
    .code-example-toolbar .section-title { margin: 0; }
    .code-example-toolbar select { width: auto; min-width: 150px; }
    .code-example-actions { margin-top: 10px; }
    .code-example-actions .status { margin-left: auto; color: #71808c; font-size: 12px; }
    .code-example-actions .status.error { color: #ae3434; }
    .code-example-preview { min-height: 70px; max-height: 340px; overflow: auto; padding: 12px; border: 1px solid #dfe6ea; border-radius: 6px; background: #fff; white-space: pre-wrap; overflow-wrap: anywhere; font: 12px/1.55 "IBM Plex Mono", monospace; }
    input, select, textarea { width: 100%; min-height: 40px; padding: 9px 11px; border: 1px solid #cfd7dd; border-radius: 6px; color: #263642; background: #fff; font: 13px/1.5 inherit; }
    textarea { min-height: 150px; resize: vertical; font-family: "IBM Plex Mono", monospace; }
    .request-fields { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 0 16px; }
    .actions { display: flex; align-items: center; gap: 12px; margin-top: 21px; }
    button.send { min-height: 40px; padding: 0 18px; border: 0; border-radius: 6px; color: #fff; background: #167b60; font-weight: 650; cursor: pointer; }
    button.send:hover { background: #10664f; }
    button.secondary { min-height: 40px; padding: 0 14px; border: 1px solid #cfd7dd; border-radius: 6px; color: #344754; background: #fff; font-weight: 600; cursor: pointer; }
    button.secondary:hover { background: #f4f7f8; }
    button:disabled { opacity: .6; cursor: wait; }
    #status { color: #71808c; font-size: 13px; }
    .response { margin-top: 25px; border: 1px solid #e1e7eb; border-radius: 7px; overflow: hidden; }
    .response-head { display: flex; gap: 14px; align-items: center; padding: 11px 14px; background: #f7f9fa; font-size: 13px; }
    #response-status { font: 700 13px "IBM Plex Mono", monospace; }
    pre { min-height: 70px; max-height: 440px; overflow: auto; margin: 0; padding: 15px; color: #dce9ee; background: #172a3a; font: 12px/1.65 "IBM Plex Mono", monospace; white-space: pre-wrap; overflow-wrap: anywhere; }
    #webhook-panel { grid-column: 1 / -1; padding: 22px; }
    .webhook-grid { display: grid; grid-template-columns: minmax(220px, .8fr) minmax(280px, 1.2fr); gap: 20px; }
    .webhook-title { margin: 0 0 5px; font-size: 18px; }
    .webhook-help { margin: 0 0 15px; color: #70808e; font-size: 13px; }
    .webhook-config { display: flex; gap: 8px; }
    .webhook-config input { min-width: 0; }
    .webhook-config button, .event-actions button { min-height: 38px; padding: 0 13px; border: 1px solid #cfd7dd; border-radius: 6px; color: #263642; background: #fff; font-weight: 600; cursor: pointer; white-space: nowrap; }
    .webhook-config button:hover, .event-actions button:hover { background: #f2f6f7; }
    .event-list { max-height: 250px; overflow: auto; border: 1px solid #e1e7eb; border-radius: 7px; }
    .event-item { display: grid; grid-template-columns: 1fr auto; gap: 3px 12px; width: 100%; padding: 10px 12px; border: 0; border-bottom: 1px solid #edf0f2; text-align: left; color: inherit; background: #fff; cursor: pointer; }
    .event-item:last-child { border-bottom: 0; }
    .event-item:hover, .event-item.active { background: #f0f5f7; }
    .event-route { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font: 12px "IBM Plex Mono", monospace; }
    .event-time, .event-meta { color: #778692; font-size: 11px; }
    .event-status { grid-row: span 2; align-self: center; color: #14765b; font-size: 12px; font-weight: 650; }
    .event-status.failed { color: #ae3434; }
    .event-detail { margin-top: 12px; border: 1px solid #e1e7eb; border-radius: 7px; overflow: hidden; }
    .event-actions { display: flex; align-items: center; gap: 8px; padding: 10px 12px; background: #f7f9fa; }
    .event-actions strong { margin-right: auto; font-size: 13px; }
    .event-section { border-top: 1px solid #e1e7eb; }
    .event-section summary { padding: 10px 12px; color: #445563; font-size: 12px; font-weight: 650; cursor: pointer; }
    .event-section pre { max-height: 260px; }
    .empty { padding: 18px; color: #778692; font-size: 13px; }
    .error { color: #ae3434 !important; }
    .workspace-switch { display: flex; gap: 8px; max-width: 1440px; margin: 18px auto 0; padding: 0 22px; }
    .workspace-switch button { padding: 9px 14px; border: 1px solid #d5dde2; border-radius: 6px; color: #415260; background: #fff; font: inherit; cursor: pointer; }
    .workspace-switch button.active { border-color: #167b60; color: #fff; background: #167b60; }
    main.request-log-page { grid-template-columns: minmax(230px, 300px) minmax(0, 1fr); }
    .request-log-routes { max-height: calc(100vh - 150px); overflow: auto; padding: 8px; }
    .request-log-route { display: flex; gap: 9px; width: 100%; padding: 10px; border: 0; border-radius: 6px; text-align: left; color: inherit; background: transparent; cursor: pointer; }
    .request-log-route:hover, .request-log-route.active { background: #f0f5f7; }
    .request-log-route strong { flex: 0 0 48px; color: #14765b; font: 700 11px/1.7 "IBM Plex Mono", monospace; }
    .request-log-route span { min-width: 0; overflow-wrap: anywhere; font: 12px/1.6 "IBM Plex Mono", monospace; }
    .request-log-toolbar { display: flex; align-items: center; gap: 10px; margin: 0 0 16px; }
    .request-log-toolbar h1 { margin-right: auto; }
    .request-log-filter { display: flex; align-items: center; gap: 6px; color: #52616d; font-size: 12px; }
    .request-log-filter select { min-width: 130px; }
    .request-log-status { color: #71808c; font-size: 12px; }
    .request-log-compare-toolbar { display: flex; align-items: center; flex-wrap: wrap; gap: 10px; margin: 0 0 14px; }
    .request-log-compare-toolbar p { flex: 1; min-width: 200px; margin: 0; color: #71808c; font-size: 12px; }
    .request-log-compare-toolbar button, .request-log-compare-select { min-height: 32px; padding: 0 10px; border: 1px solid #cfd7dd; border-radius: 5px; color: #344754; background: #fff; font: 12px inherit; cursor: pointer; }
    .request-log-compare-toolbar button:disabled, .request-log-compare-select:disabled { color: #89959d; background: #f3f5f6; cursor: not-allowed; }
    .request-log-compare-toolbar button.primary { border-color: #167b60; color: #fff; background: #167b60; }
    .request-log-export-toolbar { display: flex; align-items: center; flex-wrap: wrap; gap: 8px; margin: 0 0 14px; }
    .request-log-export-toolbar button { min-height: 32px; padding: 0 10px; border: 1px solid #cfd7dd; border-radius: 5px; color: #344754; background: #fff; font: 12px inherit; cursor: pointer; }
    .request-log-export-toolbar button.primary { border-color: #167b60; color: #fff; background: #167b60; }
    .request-log-export-toolbar button:disabled { color: #89959d; background: #f3f5f6; cursor: not-allowed; }
    .request-log-export-status { flex: 1; min-width: 180px; color: #71808c; font-size: 12px; }
    .request-log-export-status.error { color: #ae3434; }
    .request-log-compare-view { margin: 0 0 16px; }
    .request-log-compare-view-toolbar { display: flex; align-items: center; gap: 10px; margin: 0 0 14px; }
    .request-log-compare-view-toolbar h2 { margin: 0 auto 0 0; color: #344754; font-size: 16px; }
    .request-log-compare-back-button { min-height: 32px; padding: 0 10px; border: 1px solid #cfd7dd; border-radius: 5px; color: #344754; background: #fff; font: 12px inherit; cursor: pointer; }
    .request-log-compare-results { margin: 0 0 16px; }
    .request-log-compare-columns { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; }
    .request-log-compare-column { min-width: 0; padding: 12px; border: 1px solid #dfe6ea; border-radius: 7px; background: #fbfcfd; }
    .request-log-compare-side { margin: 0 0 6px; color: #14765b; font-size: 11px; font-weight: 700; letter-spacing: .04em; }
    .request-log-compare-column h2 { margin: 0 0 8px; overflow-wrap: anywhere; color: #344754; font-size: 13px; }
    .request-log-compare-column h3 { margin: 12px 0 6px; color: #52616d; font-size: 12px; }
    .request-log-compare-column p { margin: 5px 0; color: #52616d; font-size: 12px; }
    .request-log-compare-column pre { min-height: 36px; max-height: 360px; padding: 10px; border-radius: 5px; }
    .request-log-compare-line { display: block; min-height: 1.65em; white-space: pre-wrap; overflow-wrap: anywhere; }
    .request-log-compare-line.added { color: #c4f5d3; background: #17623c; }
    .request-log-compare-line.removed { color: #ffd0d0; background: #803737; }
    .request-log-compare-note { margin: 0 0 8px; color: #71808c; font-size: 12px; }
    .request-log-list { display: grid; gap: 9px; }
    .request-record-row { display: grid; grid-template-columns: auto minmax(0, 1fr); align-items: start; gap: 8px; }
    .request-record-actions { display: grid; gap: 6px; }
    .request-record-export-label { display: flex; align-items: center; justify-content: center; gap: 5px; min-height: 34px; padding: 0 7px; border: 1px solid #cfd7dd; border-radius: 5px; color: #344754; background: #fff; font-size: 11px; cursor: pointer; }
    .request-record-export-select { width: auto; min-height: auto; margin: 0; accent-color: #167b60; }
    .request-record-compare-select { min-height: 34px; padding: 0 10px; border: 1px solid #cfd7dd; border-radius: 5px; color: #344754; background: #fff; font: 12px inherit; cursor: pointer; }
    .request-record-compare-select[aria-pressed="true"] { border-color: #167b60; color: #12664f; background: #eaf5f1; }
    .request-record-compare-select:disabled { color: #89959d; background: #f3f5f6; cursor: not-allowed; }
    .request-record { border: 1px solid #e1e7eb; border-radius: 7px; overflow: hidden; }
    .request-record summary { display: flex; align-items: center; gap: 12px; padding: 12px 14px; cursor: pointer; background: #f7f9fa; }
    .request-record summary:hover { background: #f0f5f7; }
    .request-record .method { flex-basis: 54px; }
    .request-record-path { min-width: 0; overflow-wrap: anywhere; font: 12px/1.6 "IBM Plex Mono", monospace; }
    .request-record-time { margin-left: auto; color: #778692; font-size: 11px; white-space: nowrap; }
    .request-record-response-status { padding: 2px 7px; border-radius: 10px; color: #236548; background: #e7f5ec; font: 700 11px/1.5 "IBM Plex Mono", monospace; white-space: nowrap; }
    .request-record-response-status.error { color: #9d3434; background: #fbeaea; }
    .request-record-response-duration { color: #52616d; font-size: 11px; white-space: nowrap; }
    .request-record-content { padding: 3px 14px 14px; }
    .request-log-detail { padding-top: 11px; }
    .request-log-detail h3 { margin: 0 0 6px; color: #445563; font-size: 12px; }
    .request-log-response-duration { margin: 0 0 6px; color: #52616d; font-size: 12px; }
    .request-log-detail pre { min-height: 0; max-height: 260px; border-radius: 5px; }
    .request-log-copy { margin-top: 12px; }
    .request-log-replay, .request-log-curl-copy, .request-log-rule-capture { margin: 12px 8px 0 0; }
    .request-log-curl-warning { margin: 6px 0 0; color: #8a5c1a; font-size: 12px; line-height: 1.5; }
    .request-log-editor { margin-top: 14px; padding: 12px; border: 1px solid #dce5e9; border-radius: 6px; background: #fbfcfd; }
    .request-log-editor h3 { margin-bottom: 10px; }
    .request-log-editor-grid { display: grid; grid-template-columns: minmax(120px, .3fr) minmax(0, 1fr); gap: 9px 12px; }
    .request-log-editor-field { display: grid; gap: 5px; color: #52616d; font-size: 12px; }
    .request-log-editor-field input, .request-log-editor-field textarea { width: 100%; min-width: 0; margin: 0; font: 12px/1.5 "IBM Plex Mono", monospace; }
    .request-log-editor-field textarea { min-height: 72px; resize: vertical; }
    .request-log-editor-field-wide { grid-column: 1 / -1; }
    .request-log-editor-status { display: inline-block; margin-left: 8px; color: #52616d; font-size: 12px; }
    .request-log-editor-status.error { color: #ae3434; }
    .request-log-editor-result { margin-top: 10px; }
    .request-log-direct-replay { margin-top: 14px; padding: 12px; border: 1px solid #dce5e9; border-radius: 6px; background: #fbfcfd; }
    .request-log-direct-replay h3 { margin-bottom: 10px; }
    .request-log-direct-replay-result { margin-top: 10px; }
    .request-log-replay-comparison { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; }
    .request-log-editor-hint { margin: 8px 0 0; color: #8a5c1a; font-size: 12px; line-height: 1.5; }
    .route-request-history { margin: 18px 0; padding: 16px; border: 1px solid #e1e7eb; border-radius: 7px; background: #fff; }
    .route-request-history h2 { margin: 0 0 10px; }
    .route-request-history .request-record { margin-top: 8px; }
    .first-request-guide { margin: 14px 0 18px; padding: 14px 16px; border: 1px solid #d5e9e2; border-radius: 7px; background: #f3faf7; }
    .first-request-guide h3 { margin: 0 0 6px; color: #315548; font-size: 14px; }
    .first-request-guide p { margin: 6px 0; color: #52616d; font-size: 13px; line-height: 1.6; }
    .first-request-endpoint { display: inline-block; margin: 3px 0; padding: 5px 8px; border-radius: 4px; color: #24543f; background: #e4f1ec; font: 12px/1.5 "IBM Plex Mono", monospace; overflow-wrap: anywhere; }
    .first-request-actions { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 10px; }
    .request-target-url { width: 100%; }
    .sequence-view { max-width: 1440px; margin: 0 auto; padding: 22px; }
    .sequence-panel { padding: 24px; border: 1px solid #e2e7eb; border-radius: 10px; background: #fff; box-shadow: 0 3px 12px #10203008; }
    .sequence-top { display: grid; grid-template-columns: minmax(180px, 1fr) auto; align-items: end; gap: 16px; }
    .sequence-top .field { margin: 8px 0 0; }
    .sequence-top input { max-width: 520px; }
    .sequence-controls { display: flex; flex-wrap: wrap; gap: 8px; }
    .sequence-controls button, .step-actions button { min-height: 38px; padding: 0 13px; border: 1px solid #cfd7dd; border-radius: 6px; color: #344957; background: #fff; font: inherit; cursor: pointer; }
    .sequence-controls button.primary { border-color: #167b60; color: #fff; background: #167b60; }
    .sequence-controls button.primary:hover { background: #10664f; }
    .sequence-controls input[type=file] { display: none; }
    .sequence-toolbar { display: flex; align-items: center; gap: 12px; margin: 12px 0 4px; }
    .sequence-toolbar select { max-width: 360px; }
    .sequence-hint { margin: 8px 0 18px; color: #778692; font-size: 13px; line-height: 1.6; }
    .step-card { margin: 14px 0; padding: 17px; border: 1px solid #dfe6ea; border-radius: 8px; background: #fbfcfc; }
    .step-title { display: flex; align-items: center; justify-content: space-between; gap: 12px; margin-bottom: 12px; font-weight: 650; }
    .step-fields { display: grid; grid-template-columns: 150px minmax(0, 1fr); gap: 0 14px; }
    .step-fields .wide { grid-column: 1 / -1; }
    .step-fields textarea { min-height: 90px; }
    .step-actions { display: flex; gap: 6px; }
    .step-actions button { min-height: 30px; padding: 0 9px; font-size: 12px; }
    .sequence-results { margin-top: 20px; }
    .sequence-result { margin: 12px 0; border: 1px solid #dfe6ea; border-radius: 8px; overflow: hidden; }
    .sequence-result > summary { padding: 12px 15px; color: #344957; background: #f6f8f9; cursor: pointer; font-weight: 650; }
    .sequence-result-content { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; padding: 12px; }
    .sequence-result-content pre { max-height: 280px; min-height: 50px; border-radius: 5px; }
    .result-label { margin: 0 0 6px; color: #687985; font-size: 12px; font-weight: 650; }
    main.diff-view { display: block; max-width: 1440px; margin: 0 auto; padding: 22px; }
    .diff-panel { padding: 24px; border: 1px solid #e2e7eb; border-radius: 10px; background: #fff; box-shadow: 0 3px 12px #10203008; }
    .diff-files, .diff-filters { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 0 16px; }
    .diff-files input { min-height: auto; padding: 8px; }
    .diff-actions { display: flex; align-items: center; flex-wrap: wrap; gap: 10px; }
    .diff-actions button, .diff-change button { min-height: 38px; padding: 0 13px; border: 1px solid #cfd7dd; border-radius: 6px; color: #344957; background: #fff; font: inherit; cursor: pointer; }
    .diff-actions button.primary { border-color: #167b60; color: #fff; background: #167b60; }
    .diff-actions button:disabled { opacity: .55; cursor: wait; }
    .diff-filters { grid-template-columns: minmax(220px, 1fr) minmax(150px, 220px); margin-top: 18px; }
    .diff-filters input, .diff-filters select { min-width: 0; }
    .diff-summary { margin: 17px 0 0; color: #526371; font-size: 13px; }
    .diff-changes { display: grid; gap: 10px; margin-top: 12px; }
    .diff-change { padding: 14px; border: 1px solid #dfe6ea; border-radius: 8px; }
    .diff-change-head { display: flex; align-items: center; flex-wrap: wrap; gap: 8px; }
    .diff-change-head strong { font: 650 13px "IBM Plex Mono", monospace; }
    .diff-badge { padding: 3px 7px; border-radius: 5px; color: #35634f; background: #edf8f2; font-size: 11px; }
    .diff-badge.deleted { color: #974545; background: #fff1ef; }
    .diff-badge.changed { color: #785a18; background: #fff8e7; }
    .diff-change p { margin: 8px 0; color: #526371; font-size: 13px; }
    .diff-change details { margin: 8px 0; color: #61717c; font-size: 12px; }
    .diff-change details pre { min-height: 30px; max-height: 260px; margin-top: 7px; border-radius: 5px; }
    .diff-change button { min-height: 32px; padding: 0 10px; font-size: 12px; }
    .diff-file { display: grid; gap: 7px; margin: 16px 0; color: #445563; font-size: 13px; font-weight: 600; }
    .diff-file input { margin-top: 2px; color: #526371; font-weight: 400; }
    .diff-status { min-height: 20px; margin: 14px 0 0; color: #71808c; font-size: 13px; }
    .diff-status.error { color: #ae3434; }
    .diff-empty { padding: 20px; border: 1px dashed #d5dde2; border-radius: 7px; color: #778692; text-align: center; }
    .state-view { display: block; max-width: 1440px; margin: 0 auto; padding: 22px; }
    .state-panel { padding: 24px; border: 1px solid #e2e7eb; border-radius: 10px; background: #fff; box-shadow: 0 3px 12px #10203008; }
    .state-toolbar { display: flex; align-items: center; flex-wrap: wrap; gap: 9px; }
    .state-toolbar h1 { margin: 0 auto 0 0; }
    .state-toolbar button, .state-actions button { min-height: 38px; padding: 0 13px; border: 1px solid #cfd7dd; border-radius: 6px; color: #344957; background: #fff; font: inherit; cursor: pointer; }
    .state-toolbar button.primary, .state-actions button.primary { border-color: #167b60; color: #fff; background: #167b60; }
    .state-json { width: 100%; min-height: 340px; font: 13px/1.6 "IBM Plex Mono", monospace; }
    .state-actions { display: flex; flex-wrap: wrap; gap: 9px; margin-top: 12px; }
    .state-status, .state-scenario-status { min-height: 20px; margin: 12px 0; color: #71808c; font-size: 13px; }
    .state-status.error, .state-scenario-status.error { color: #ae3434; }
    .state-scenario-panel { margin-top: 14px; padding: 18px; border: 1px solid #dfe6ea; border-radius: 8px; background: #fbfcfc; }
    .state-scenario-panel h2 { margin: 0 0 7px; color: #263642; font-size: 15px; }
    .state-scenario-panel .scenario-description { margin: 0 0 12px; }
    .state-mappings { display: grid; gap: 8px; }
    .state-mapping { display: grid; grid-template-columns: minmax(120px, .8fr) minmax(160px, 1.2fr) auto; gap: 8px; align-items: center; }
    .state-mapping input { min-height: 36px; }
    .state-mapping button { min-height: 34px; }
    .state-mapping-label { margin: 12px 0 6px; color: #445563; font-size: 12px; font-weight: 650; }
    .state-scenario-actions { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 12px; }
    .state-scenario-actions button { min-height: 34px; padding: 0 10px; }
    .collection-view { display: block; max-width: 1440px; margin: 0 auto; padding: 22px; }
    .collection-panel { padding: 24px; border: 1px solid #e2e7eb; border-radius: 10px; background: #fff; box-shadow: 0 3px 12px #10203008; }
    .collection-toolbar { display: flex; align-items: center; flex-wrap: wrap; gap: 9px; }
    .collection-toolbar h1 { margin: 0 auto 0 0; }
    .collection-layout { display: grid; grid-template-columns: minmax(260px, .75fr) minmax(0, 1.25fr); gap: 18px; }
    .collection-create, .collection-detail { min-width: 0; padding: 16px; border: 1px solid #dfe6ea; border-radius: 8px; background: #fbfcfc; }
    .collection-create h2, .collection-detail h2 { margin: 0 0 8px; font-size: 15px; }
    .collection-create textarea { min-height: 130px; }
    .collection-list { display: grid; gap: 6px; max-height: 350px; overflow: auto; margin-top: 12px; }
    .collection-option { display: grid; gap: 3px; width: 100%; padding: 10px; border: 1px solid #e1e7eb; border-radius: 6px; text-align: left; color: #263642; background: #fff; cursor: pointer; }
    .collection-option.active, .collection-option:hover { border-color: #8ab6a7; background: #eff7f3; }
    .collection-option span { color: #71808c; font: 11px/1.5 "IBM Plex Mono", monospace; overflow-wrap: anywhere; }
    .collection-detail-meta { margin: 0 0 12px; color: #71808c; font: 12px/1.6 "IBM Plex Mono", monospace; overflow-wrap: anywhere; }
    .collection-records { min-height: 280px; font: 12px/1.6 "IBM Plex Mono", monospace; }
    .collection-actions { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 10px; }
    .collection-status { min-height: 20px; margin: 10px 0 0; color: #71808c; font-size: 13px; }
    .collection-status.error { color: #ae3434; }
    @media (max-width: 760px) { .collection-view { padding: 12px; } .collection-panel { padding: 18px; } .collection-toolbar h1 { width: 100%; } .collection-layout { grid-template-columns: 1fr; } }
    .acceptance-view { display: block; max-width: 1440px; margin: 0 auto; padding: 22px; }
    .acceptance-panel { padding: 24px; border: 1px solid #e2e7eb; border-radius: 10px; background: #fff; box-shadow: 0 3px 12px #10203008; }
    .acceptance-toolbar, .acceptance-actions { display: flex; align-items: center; flex-wrap: wrap; gap: 9px; }
    .acceptance-toolbar h1 { margin: 0 auto 0 0; }
    .acceptance-toolbar button, .acceptance-actions button { min-height: 38px; padding: 0 13px; border: 1px solid #cfd7dd; border-radius: 6px; color: #344754; background: #fff; font: inherit; cursor: pointer; }
    .acceptance-actions button.primary { border-color: #167b60; color: #fff; background: #167b60; }
    .acceptance-toolbar button:disabled, .acceptance-actions button:disabled { opacity: .55; cursor: wait; }
    .acceptance-json { width: 100%; min-height: 300px; font: 13px/1.6 "IBM Plex Mono", monospace; }
    .acceptance-status { min-height: 20px; margin: 12px 0; color: #71808c; font-size: 13px; }
    .acceptance-status.error { color: #ae3434; }
    .acceptance-results { display: grid; gap: 12px; margin-top: 18px; }
    .acceptance-result { overflow: hidden; border: 1px solid #dfe6ea; border-radius: 8px; }
    .acceptance-result-head { display: flex; align-items: center; flex-wrap: wrap; gap: 8px; padding: 12px 14px; background: #f6f8f9; }
    .acceptance-result-head strong { margin-right: auto; color: #344754; }
    .acceptance-result-badge { padding: 3px 7px; border-radius: 5px; color: #35634f; background: #edf8f2; font-size: 11px; }
    .acceptance-result-badge.failed { color: #974545; background: #fff1ef; }
    .acceptance-result-meta { color: #61717c; font: 12px "IBM Plex Mono", monospace; }
    .acceptance-result-content { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; padding: 12px; }
    .acceptance-result-content pre, .acceptance-difference pre { min-height: 36px; max-height: 280px; margin: 0; border-radius: 5px; }
    .acceptance-result-label { margin: 0 0 6px; color: #687985; font-size: 12px; font-weight: 650; }
    .acceptance-differences { padding: 0 12px 12px; }
    .acceptance-differences h2 { margin: 0 0 8px; font-size: 13px; }
    .acceptance-difference { display: grid; grid-template-columns: minmax(120px, .8fr) minmax(0, 1fr) minmax(0, 1fr); gap: 10px; padding: 9px; border: 1px solid #e3e8eb; border-bottom: 0; }
    .acceptance-difference:first-of-type { border-radius: 6px 6px 0 0; }
    .acceptance-difference:last-child { border-bottom: 1px solid #e3e8eb; border-radius: 0 0 6px 6px; }
    .acceptance-difference-path { padding-top: 2px; color: #455764; font: 12px/1.5 "IBM Plex Mono", monospace; overflow-wrap: anywhere; }
    .acceptance-empty { padding: 18px; border: 1px dashed #d5dde2; border-radius: 7px; color: #778692; text-align: center; }
    @media (max-width: 760px) { .acceptance-view { padding: 12px; } .acceptance-panel { padding: 18px; } .acceptance-toolbar h1 { width: 100%; } .acceptance-result-content, .acceptance-difference { grid-template-columns: 1fr; } }
    @media (max-width: 760px) { .state-view { padding: 12px; } .state-panel { padding: 18px; } .state-toolbar h1 { width: 100%; } .state-mapping { grid-template-columns: 1fr; } }
    @media (max-width: 760px) { .workspace-switch { padding: 0 12px; } .sequence-view, .diff-view { padding: 12px; } .sequence-panel, .diff-panel { padding: 18px; } .sequence-top, .diff-files { grid-template-columns: 1fr; } .step-fields, .diff-filters { grid-template-columns: 1fr; } .step-fields .wide { grid-column: auto; } .sequence-result-content { grid-template-columns: 1fr; } }
    @media (max-width: 760px) { main { grid-template-columns: 1fr; padding: 12px; } #routes { max-height: 220px; } article, #webhook-panel { padding: 18px; } .request-fields, .webhook-grid { grid-template-columns: 1fr; } header { padding: 15px 18px; } .global-scenario-panel { padding: 18px; } .global-scenario-controls { align-items: stretch; flex-direction: column; } }
    @media (max-width: 760px) { main.playground-page { padding: 12px; } .playground-panel { padding: 18px; } .playground-layout { grid-template-columns: 1fr; } .playground-config { grid-template-columns: 1fr; } .playground-config button { justify-self: start; } .saved-payload-controls { grid-template-columns: 1fr 1fr; } .saved-payload-controls .field { grid-column: 1 / -1; } }

    .import-card { padding: 24px; }
    .import-card h1 { margin-bottom: 8px; }
    .import-intro { margin: 0 0 20px; color: #70808e; font-size: 14px; line-height: 1.7; }
    .dropzone { display: grid; justify-items: center; gap: 9px; padding: 26px 18px; border: 1px dashed #aebdc6; border-radius: 8px; color: #536570; background: #f8fafb; text-align: center; }
    .dropzone.dragging { border-color: #167b60; background: #eff8f4; }
    .dropzone strong { color: #263642; }
    .file-button { display: inline-flex; align-items: center; min-height: 38px; padding: 0 14px; border: 1px solid #cfd7dd; border-radius: 6px; color: #263642; background: #fff; font-size: 13px; font-weight: 600; cursor: pointer; }
    .file-name { min-height: 18px; color: #71808c; font-size: 12px; }
    .import-controls { display: flex; align-items: center; flex-wrap: wrap; gap: 12px; margin: 18px 0 12px; }
    .import-controls label { display: inline-flex; align-items: center; gap: 7px; font-weight: 500; }
    .import-controls input[type=checkbox], .har-row input[type=checkbox] { width: 16px; min-height: 16px; margin: 0; accent-color: #167b60; }
    button.import-action { min-height: 40px; padding: 0 17px; border: 0; border-radius: 6px; color: #fff; background: #167b60; font-weight: 650; cursor: pointer; }
    button.import-action:hover { background: #10664f; }
    button.import-action.secondary { border: 1px solid #cfd7dd; color: #263642; background: #fff; }
    #har-status { color: #71808c; font-size: 13px; }
    .har-table-wrap { overflow: auto; border: 1px solid #e1e7eb; border-radius: 7px; }
    .har-table { width: 100%; border-collapse: collapse; font-size: 13px; }
    .har-table th, .har-table td { padding: 11px 10px; border-bottom: 1px solid #edf0f2; text-align: left; vertical-align: top; }
    .har-table th { color: #536570; background: #f7f9fa; font-weight: 650; white-space: nowrap; }
    .har-table tr:last-child td { border-bottom: 0; }
    .har-method { color: #14765b; font: 700 11px/1.6 "IBM Plex Mono", monospace; white-space: nowrap; }
    .har-path { min-width: 180px; overflow-wrap: anywhere; font: 12px/1.6 "IBM Plex Mono", monospace; }
    .har-query { min-width: 150px; max-width: 240px; color: #657682; overflow-wrap: anywhere; font: 11px/1.5 "IBM Plex Mono", monospace; }
    .har-preview { min-width: 220px; max-width: 380px; max-height: 100px; overflow: auto; margin: 0; color: #435561; background: transparent; font: 11px/1.5 "IBM Plex Mono", monospace; white-space: pre-wrap; overflow-wrap: anywhere; }
    .har-reason { color: #ae3434; font-size: 12px; }
    .har-ok { color: #14765b; font-size: 12px; }
    .notice { margin: 15px 0 0; padding: 12px 14px; border-radius: 6px; color: #275844; background: #edf8f2; font-size: 13px; line-height: 1.6; }
    .notice.error { color: #ae3434; background: #fff2f1; }
    .openapi-routes { display: grid; gap: 14px; margin-top: 18px; }
    .openapi-route { padding: 16px; border: 1px solid #e1e7eb; border-radius: 7px; background: #fff; }
    .openapi-route.conflict { border-color: #e8b5b1; background: #fffafa; }
    .openapi-route-head { display: flex; align-items: center; gap: 10px; margin-bottom: 12px; }
    .openapi-route-head strong { color: #14765b; font: 700 12px/1.5 "IBM Plex Mono", monospace; }
    .openapi-route-head span { color: #647580; font-size: 12px; }
    .openapi-route-fields { display: grid; grid-template-columns: 140px minmax(180px, 1fr) 120px; gap: 10px; }
    .openapi-route-fields .wide { grid-column: 1 / -1; }
    .openapi-route textarea { min-height: 90px; font: 12px/1.5 "IBM Plex Mono", monospace; }
    .openapi-route .openapi-parameters { min-height: 120px; }
    .openapi-conflict { min-height: 18px; margin: 9px 0 0; color: #ae3434; font-size: 12px; }
    #openapi-status { color: #71808c; font-size: 13px; }
    @media (max-width: 760px) { main { grid-template-columns: 1fr; padding: 12px; } #routes { max-height: 220px; } article { padding: 18px; } .request-fields, .variant-fields { grid-template-columns: 1fr; } .variant-fields .wide { grid-column: auto; } .playback-step { grid-template-columns: 1fr; } .rule-condition { grid-template-columns: minmax(0, 1fr) minmax(0, 1.2fr); } .rule-condition button { justify-self: start; } header { flex-wrap: wrap; padding: 13px 15px; } header span { display: none; } .tabs { margin-left: 0; } .import-card { padding: 18px; } .har-table th, .har-table td { padding: 8px 7px; } }
    @media (max-width: 760px) { .openapi-route-fields { grid-template-columns: 1fr; } .openapi-route-fields .wide { grid-column: auto; } }
    @media (max-width: 760px) { main.request-log-page { grid-template-columns: 1fr; } .request-log-routes { max-height: 180px; } .request-log-toolbar { flex-wrap: wrap; } .request-log-toolbar h1 { width: 100%; } .request-record summary { align-items: flex-start; flex-wrap: wrap; } .request-record-time { margin-left: 0; } .request-log-replay-comparison, .request-log-compare-columns { grid-template-columns: 1fr; } .request-log-editor-grid { grid-template-columns: 1fr; } .request-log-editor-field-wide { grid-column: auto; } }
    .capture-page { display: block !important; }
    .capture-toolbar { display: flex; align-items: center; flex-wrap: wrap; gap: 10px; margin-bottom: 16px; }
    .capture-toolbar h1 { margin-right: auto; }
    .capture-panel { margin-bottom: 16px; padding: 15px; border: 1px solid #e1e7eb; border-radius: 8px; background: #fbfcfc; }
    .capture-panel h2 { margin: 0 0 8px; font-size: 14px; }
    .capture-address-row { display: flex; align-items: center; gap: 9px; }
    .capture-address { min-width: 0; flex: 1; overflow-wrap: anywhere; color: #263642; font: 12px/1.6 "IBM Plex Mono", monospace; }
    .capture-help { margin: 9px 0 0; color: #70808e; font-size: 12px; line-height: 1.6; }
    .capture-command { max-height: 110px; min-height: 0; margin-top: 8px; border-radius: 5px; }
    .capture-events-grid { display: grid; grid-template-columns: minmax(190px, .7fr) minmax(0, 1.3fr); gap: 14px; }
    .capture-events { max-height: 330px; overflow: auto; border: 1px solid #e1e7eb; border-radius: 7px; }
    .capture-request { display: grid; grid-template-columns: 54px minmax(0, 1fr); gap: 2px 8px; width: 100%; padding: 10px 11px; border: 0; border-bottom: 1px solid #edf0f2; text-align: left; color: inherit; background: #fff; cursor: pointer; }
    .capture-request:last-child { border-bottom: 0; }
    .capture-request:hover, .capture-request.active { background: #f0f5f7; }
    .capture-request strong { color: #14765b; font: 700 11px/1.6 "IBM Plex Mono", monospace; }
    .capture-request span { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font: 11px/1.6 "IBM Plex Mono", monospace; }
    .capture-request time { grid-column: 2; color: #778692; font-size: 10px; }
    .capture-detail { min-width: 0; border: 1px solid #e1e7eb; border-radius: 7px; overflow: hidden; }
    .capture-detail-head { display: flex; align-items: center; flex-wrap: wrap; gap: 8px; padding: 10px 12px; background: #f7f9fa; }
    .capture-detail-head strong { margin-right: auto; font: 700 12px "IBM Plex Mono", monospace; }
    .capture-detail-head button { min-height: 33px; padding: 0 9px; border: 1px solid #cfd7dd; border-radius: 5px; color: #344754; background: #fff; font-size: 12px; cursor: pointer; }
    .capture-detail-section { padding: 10px 12px; border-top: 1px solid #e1e7eb; }
    .capture-detail-section h3 { margin: 0 0 6px; color: #445563; font-size: 12px; }
    .capture-detail-section pre, .capture-draft pre { min-height: 0; max-height: 220px; border-radius: 5px; }
    .capture-draft { padding: 12px; border-top: 1px solid #e1e7eb; }
    .capture-draft h3 { margin: 0 0 8px; font-size: 13px; }
    .capture-endpoint-list { max-height: 220px; overflow: auto; padding: 8px; }
    .capture-endpoint { display: block; width: 100%; padding: 10px; border: 0; border-radius: 6px; text-align: left; color: inherit; background: transparent; cursor: pointer; }
    .capture-endpoint:hover, .capture-endpoint.active { background: #f0f5f7; }
    .capture-endpoint strong, .capture-endpoint span { display: block; overflow-wrap: anywhere; }
    .capture-endpoint strong { margin-bottom: 3px; font-size: 12px; }
    .capture-endpoint span { color: #778692; font: 10px/1.5 "IBM Plex Mono", monospace; }
    @media (max-width: 760px) { .capture-events-grid { grid-template-columns: 1fr; } .capture-events { max-height: 190px; } .capture-address-row { align-items: flex-start; flex-direction: column; } }
    main.workbuddy-page { display: block; }
    .workbuddy-article { max-width: 1080px; margin: 0 auto; }
    .workbuddy-toolbar, .workbuddy-section-toolbar { display: flex; align-items: center; flex-wrap: wrap; gap: 9px; }
    .workbuddy-toolbar { margin-bottom: 18px; }
    .workbuddy-toolbar h1, .workbuddy-section-toolbar h2 { margin-right: auto; }
    .workbuddy-status { color: #71808c; font-size: 12px; }
    .workbuddy-status.error { color: #ae3434; }
    .workbuddy-panel { margin: 16px 0; padding: 16px; border: 1px solid #dfe6ea; border-radius: 8px; background: #fbfcfc; }
    .workbuddy-panel h2 { margin: 0 0 12px; font-size: 15px; }
    .workbuddy-controls { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr) auto; align-items: end; gap: 12px; }
    .workbuddy-controls .field { margin: 0; }
    .workbuddy-current { margin: 12px 0 0; color: #52616d; font-size: 13px; }
    .workbuddy-models { display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 10px; }
    .workbuddy-model { min-width: 0; padding: 13px; border: 1px solid #e1e7eb; border-radius: 7px; background: #fff; }
    .workbuddy-model-head { display: flex; align-items: center; gap: 8px; }
    .workbuddy-model-head strong { min-width: 0; overflow-wrap: anywhere; font: 700 12px/1.5 "IBM Plex Mono", monospace; }
    .workbuddy-model-current { padding: 2px 6px; border-radius: 10px; color: #14765b; background: #e8f4ef; font-size: 10px; white-space: nowrap; }
    .workbuddy-model p { margin: 8px 0; color: #70808e; font-size: 12px; line-height: 1.5; }
    .workbuddy-capability { margin: 0; color: #52616d; font-size: 11px; }
    .workbuddy-replays { display: grid; gap: 8px; }
    .workbuddy-replay { border: 1px solid #e1e7eb; border-radius: 7px; background: #fff; overflow: hidden; }
    .workbuddy-replay summary { display: flex; align-items: center; flex-wrap: wrap; gap: 6px 12px; padding: 11px 12px; cursor: pointer; background: #f7f9fa; }
    .workbuddy-replay summary:hover { background: #f0f5f7; }
    .workbuddy-replay-path { min-width: 0; overflow-wrap: anywhere; font: 12px/1.5 "IBM Plex Mono", monospace; }
    .workbuddy-replay-meta { color: #71808c; font-size: 11px; }
    .workbuddy-replay-status { margin-left: auto; color: #14765b; font-size: 12px; font-weight: 650; }
    .workbuddy-replay-status.failed { color: #ae3434; }
    .workbuddy-replay-content { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; padding: 12px; border-top: 1px solid #e1e7eb; }
    .workbuddy-replay-content h3 { margin: 0 0 6px; color: #445563; font-size: 12px; }
    .workbuddy-replay-content pre { max-height: 260px; min-height: 0; margin: 0; border-radius: 5px; }
    @media (max-width: 760px) { .workbuddy-controls, .workbuddy-replay-content { grid-template-columns: 1fr; } .workbuddy-controls button { width: 100%; } }

  </style>
</head>
<body>
  <header><strong>Mockdock</strong><span>本地模拟接口与请求试跑</span></header>
  <nav class="workspace-switch" aria-label="工作区">
    <button id="routes-tab" class="active" type="button">接口试跑</button>
    <button id="curl-import-tab" type="button">导入 curl</button>
    <button id="sequences-tab" type="button">流程演练</button>
    <button id="comparison-tab" type="button">版本对比</button>
    <button id="openapi-import-tab" type="button">导入 OpenAPI</button>
    <button id="import-tab" type="button">导入 HAR</button>
    <button id="playground-tab" type="button">Webhook 调试</button>
    <button id="request-log-tab" type="button">请求日志</button>
    <button id="webhook-capture-tab" type="button">临时 Webhook</button>
    <button id="workbuddy-tab" type="button">WorkBuddy</button>
    <button id="state-tab" type="button">项目状态</button>
    <button id="collections-tab" type="button">数据集合</button>
    <button id="acceptance-tab" type="button">验收用例</button>
  </nav>
  <main id="request-log-page" class="request-log-page" hidden>
    <aside>
      <div class="side-title">按路由查看</div>
      <nav id="request-log-routes" class="request-log-routes"><div class="empty">正在读取请求记录…</div></nav>
    </aside>
    <article>
      <div class="request-log-toolbar">
        <h1>实际请求日志</h1>
        <label class="request-log-filter" for="request-log-status-filter">响应状态
          <select id="request-log-status-filter" aria-label="按响应状态筛选">
            <option value="all">全部状态</option>
          </select>
        </label>
        <span id="request-log-status" class="request-log-status" role="status">自动更新中</span>
        <button id="clear-request-log" class="secondary" type="button">清空记录</button>
      </div>
      <div class="request-log-compare-toolbar">
        <p id="request-log-compare-status" role="status" aria-live="polite">已选择 0/2 条请求。选择两条历史记录后可进行只读对比。</p>
        <button id="request-log-compare-button" class="primary" type="button" disabled>对比已选请求</button>
        <button id="request-log-compare-clear-button" type="button" disabled>清除选择</button>
      </div>
      <div class="request-log-export-toolbar">
        <span id="request-log-export-status" class="request-log-export-status" role="status" aria-live="polite">已选择 0 条请求。选择请求后可导出 HAR。</span>
        <button id="request-log-export-select-all" type="button">全选当前结果</button>
        <button id="request-log-export-clear" type="button" disabled>清除导出选择</button>
        <button id="export-request-log-har" class="primary" type="button" disabled>导出 HAR</button>
      </div>
      <div id="request-log-compare-view" class="request-log-compare-view" hidden>
        <div class="request-log-compare-view-toolbar">
          <h2>请求响应对比</h2>
          <button id="request-log-compare-back-button" class="request-log-compare-back-button" type="button">返回请求列表</button>
        </div>
        <div id="request-log-compare-results" class="request-log-compare-results" hidden></div>
      </div>
      <div id="request-log-list" class="request-log-list"><div class="empty">正在读取请求记录…</div></div>
    </article>
  </main>
  <main id="webhook-capture-page" class="capture-page" hidden>
    <article>
      <div class="capture-toolbar">
        <h1>临时 Webhook</h1>
        <span id="webhook-capture-status" class="request-log-status" role="status">自动更新中</span>
        <button id="create-webhook-capture" class="send" type="button">创建临时地址</button>
      </div>
      <div class="capture-events-grid">
        <aside>
          <div class="side-title">接收地址</div>
          <nav id="webhook-capture-endpoints" class="capture-endpoint-list"><div class="empty">正在读取临时地址…</div></nav>
        </aside>
        <section>
          <div id="webhook-capture-address-panel" class="capture-panel"><div class="empty">创建一个临时地址后即可接收回调。</div></div>
          <div class="capture-panel">
            <h2>收到的请求</h2>
            <div class="capture-events-grid">
              <nav id="webhook-capture-requests" class="capture-events"><div class="empty">选择临时地址后，收到的请求会显示在这里。</div></nav>
              <div id="webhook-capture-detail" class="capture-detail"><div class="empty">选择一条请求查看详情。</div></div>
            </div>
          </div>
        </section>
      </div>
    </article>
  </main>
  <main id="workbuddy-page" class="workbuddy-page" hidden>
    <article class="workbuddy-article">
      <div class="workbuddy-toolbar">
        <h1>WorkBuddy 本地模型与回放</h1>
        <span id="workbuddy-status" class="workbuddy-status" role="status" aria-live="polite">尚未读取</span>
        <button id="reload-workbuddy" class="secondary" type="button">重新读取</button>
      </div>
      <p class="subtitle">配置本地模型别名和模拟场景，并检查已脱敏的 Chat Completions 请求回放。</p>
      <section class="workbuddy-panel" aria-labelledby="workbuddy-settings-title">
        <h2 id="workbuddy-settings-title">运行设置</h2>
        <div class="workbuddy-controls">
          <label class="field" for="workbuddy-model">模型别名<select id="workbuddy-model"></select></label>
          <label class="field" for="workbuddy-scenario">模拟场景<select id="workbuddy-scenario"></select></label>
          <button id="save-workbuddy-settings" class="send" type="button">保存设置</button>
        </div>
        <p id="workbuddy-current" class="workbuddy-current" role="status">当前设置：读取中</p>
      </section>
      <section class="workbuddy-panel" aria-labelledby="workbuddy-models-title">
        <h2 id="workbuddy-models-title">模型目录与能力</h2>
        <div id="workbuddy-models" class="workbuddy-models"><div class="empty">正在读取模型目录…</div></div>
      </section>
      <section class="workbuddy-panel" aria-labelledby="workbuddy-replays-title">
        <div class="workbuddy-section-toolbar">
          <h2 id="workbuddy-replays-title">请求回放</h2>
          <button id="export-workbuddy-replays" class="secondary" type="button">导出 JSON</button>
        </div>
        <div id="workbuddy-replays" class="workbuddy-replays"><div class="empty">正在读取回放…</div></div>
      </section>
    </article>
  </main>
  <main id="state-page" class="state-view" hidden>
    <section class="state-panel" aria-labelledby="state-title">
      <div class="state-toolbar">
        <h1 id="state-title">项目状态</h1>
        <button id="reload-project-state" type="button">重新读取</button>
        <button id="reset-project-state" type="button">一键重置</button>
      </div>
      <p class="subtitle">这是当前模拟服务的共享键值状态。路由请求可以写入这些值，后续请求也可以读取它们。</p>
      <label class="field" for="project-state-json">状态 JSON</label>
      <textarea id="project-state-json" class="state-json" spellcheck="false" aria-label="项目状态 JSON"></textarea>
      <div class="state-actions"><button id="save-project-state" class="primary" type="button">保存状态</button></div>
      <p id="project-state-status" class="state-status" role="status" aria-live="polite"></p>
    </section>
  </main>
  <main id="collections-page" class="collection-view" hidden>
    <section class="collection-panel" aria-labelledby="collections-title">
      <div class="collection-toolbar">
        <h1 id="collections-title">临时数据集合</h1>
        <button id="reload-collections" class="secondary" type="button">重新读取</button>
      </div>
      <p class="subtitle">为 Mock 路由配置集合路径和初始 JSON 记录。请求产生的数据保存在当前服务进程中，可随时重置。</p>
      <div class="collection-layout">
        <section class="collection-create" aria-labelledby="collection-create-title">
          <h2 id="collection-create-title">新建集合</h2>
          <label class="field" for="collection-name">集合名称<input id="collection-name" type="text" maxlength="100" placeholder="例如：用户列表"></label>
          <label class="field" for="collection-base-path">路由路径<input id="collection-base-path" type="text" placeholder="例如：/api/users"></label>
          <label class="field" for="collection-id-field">记录 ID 字段<input id="collection-id-field" type="text" value="id"></label>
          <label class="field" for="collection-initial-records">初始记录 JSON 数组<textarea id="collection-initial-records" spellcheck="false">[]</textarea></label>
          <div class="collection-actions"><button id="create-collection" class="send" type="button">创建集合</button></div>
          <p id="collection-create-status" class="collection-status" role="status" aria-live="polite"></p>
          <div id="collection-list" class="collection-list" aria-label="已创建的数据集合"><div class="empty">正在读取数据集合…</div></div>
        </section>
        <section id="collection-detail" class="collection-detail" aria-live="polite"><div class="empty">选择一个集合查看和编辑当前记录。</div></section>
      </div>
    </section>
  </main>
  <main id="acceptance-page" class="acceptance-view" hidden>
    <section class="acceptance-panel" aria-labelledby="acceptance-title">
      <div class="acceptance-toolbar">
        <h1 id="acceptance-title">接口验收用例</h1>
        <button id="reload-acceptance-cases" type="button">重新读取</button>
      </div>
      <p class="subtitle">编辑用例 JSON 后先保存，再运行已保存的用例。结果展示实际状态码、响应体和字段差异。</p>
      <label class="field" for="acceptance-cases-json">验收用例 JSON</label>
      <textarea id="acceptance-cases-json" class="acceptance-json" spellcheck="false" aria-label="验收用例 JSON">[]</textarea>
      <div class="acceptance-actions">
        <button id="save-acceptance-cases" class="primary" type="button">保存用例</button>
        <button id="run-acceptance-cases" type="button">运行用例</button>
      </div>
      <p id="acceptance-cases-status" class="acceptance-status" role="status" aria-live="polite"></p>
      <section id="acceptance-cases-results" class="acceptance-results" aria-label="验收结果">
        <div class="acceptance-empty">运行验收用例后，结果会显示在这里。</div>
      </section>
    </section>
  </main>
  <main id="routes-page">
    <section id="global-scenario-panel" class="global-scenario-panel" aria-labelledby="global-scenario-title">
      <h2 id="global-scenario-title">全局响应场景</h2>
      <p id="global-scenario-help" class="global-scenario-help">切换后影响后续真实 API 请求；未配置同名场景的接口沿用原有响应。不会修改接口默认配置或当前单次试发选择。</p>
      <div class="global-scenario-controls">
        <label class="global-scenario-control" for="global-scenario-select">运行中的全局场景
          <select id="global-scenario-select" aria-describedby="global-scenario-help global-scenario-current" disabled><option value="">不启用全局场景（沿用接口配置）</option></select>
        </label>
        <button id="reload-global-scenarios" class="secondary" type="button">刷新场景</button>
      </div>
      <p id="global-scenario-current" class="global-scenario-current">当前全局场景：正在读取…</p>
      <div id="global-scenario-status" class="global-scenario-status" role="status" aria-live="polite">正在读取全局场景…</div>
    </section>
    <aside>
      <div class="side-title">接口列表</div>
      <div class="route-export-toolbar">
        <button id="export-postman-collection" class="secondary" type="button" aria-expanded="false">导出 Postman 集合</button>
        <div id="postman-export-panel" hidden></div>
        <button id="openapi-export-button" class="secondary" type="button">导出 OpenAPI</button>
        <span id="openapi-export-status" role="status" aria-live="polite"></span>
      </div>
      <nav id="routes"><div class="empty">正在读取 OpenAPI 文档…</div></nav>
    </aside>
    <article id="detail">
      <div class="empty">请选择一个接口</div>
      <div class="field"><label for="scenario-select">响应场景</label><select id="scenario-select" disabled><option>加载接口后选择场景</option></select></div>
    </article>
    <section id="webhook-panel" aria-label="Webhook 回调">
      <h2 class="webhook-title">Webhook 回调</h2>
      <p class="webhook-help">配置接收地址后，每次请求模拟接口都会发送一次回调。失败记录可以在这里查看并重放。</p>
      <div class="webhook-grid">
        <div>
          <div class="field"><label for="webhook-url">回调地址</label><div class="webhook-config"><input id="webhook-url" type="url" placeholder="http://127.0.0.1:9001/webhook"><button id="save-webhook" type="button">保存配置</button></div></div>
          <div id="webhook-config-status" class="hint" role="status">正在读取回调配置…</div>
          <div class="field"><div class="label">事件记录</div><div id="webhook-events" class="event-list"><div class="empty">正在加载记录…</div></div></div>
        </div>
        <div id="webhook-event-detail" class="empty">发送一次模拟请求后，可在此查看回调详情。</div>
      </div>
    </section>
  </main>
  <section id="sequence-view" class="sequence-view" hidden>
    <div class="sequence-panel">
      <h1>多步骤接口流程</h1>
      <p class="subtitle">按顺序发送请求，并在后续步骤中引用前一步的响应字段。</p>
      <div class="sequence-top">
        <div class="field"><label for="sequence-name">流程名称</label><input id="sequence-name" type="text" value="新建流程" maxlength="100"></div>
        <div class="sequence-controls">
          <button id="add-step" type="button">添加步骤</button>
          <button id="import-sequence" type="button">导入 JSON 流程</button>
          <input id="sequence-file" type="file" accept=".json,application/json">
          <button id="save-sequence" type="button">保存流程</button>
          <button id="run-sequence" class="primary" type="button">运行流程</button>
        </div>
      </div>
      <div class="sequence-toolbar"><label for="saved-sequences">已保存流程</label><select id="saved-sequences"><option value="">选择已保存流程</option></select></div>
      <p class="sequence-hint">字段引用语法：<code>{{steps.步骤ID.body.字段路径}}</code>，例如 <code>{{steps.create_user.body.id}}</code>。</p>
      <div id="sequence-steps"></div>
      <div id="sequence-status" class="hint" role="status"></div>
      <section id="sequence-results" class="sequence-results" aria-live="polite"></section>
    </div>
  </section>
  <main id="comparison-page" class="diff-view" hidden>
    <section class="diff-panel" aria-labelledby="comparison-title">
      <h1 id="comparison-title">OpenAPI 版本对比</h1>
      <p class="subtitle">选择较早和较新的 OpenAPI JSON/YAML 文件，查看接口、参数、请求体与响应结构的变化。</p>
      <div class="diff-files">
        <label class="diff-file" for="comparison-before">较早版本<input id="comparison-before" type="file" accept=".json,.yaml,.yml,application/json,text/yaml"></label>
        <label class="diff-file" for="comparison-after">较新版本<input id="comparison-after" type="file" accept=".json,.yaml,.yml,application/json,text/yaml"></label>
      </div>
      <div class="diff-actions">
        <button id="compare-openapi" class="primary" type="button">开始对比</button>
        <button id="download-openapi-diff" type="button" disabled>下载当前差异报告</button>
      </div>
      <p id="comparison-status" class="diff-status" role="status" aria-live="polite">请选择两份 OpenAPI 文件。</p>
      <div class="diff-filters">
        <label class="field" for="comparison-query">筛选接口<input id="comparison-query" type="search" placeholder="输入方法、路径或变化说明" disabled></label>
        <label class="field" for="comparison-type">变化类型<select id="comparison-type" disabled><option value="">全部变化</option><option value="added">新增</option><option value="removed">删除</option><option value="changed">变更</option></select></label>
        <label class="field" for="comparison-kind">契约部分<select id="comparison-kind" disabled><option value="">全部部分</option><option value="operation">接口</option><option value="parameter">参数</option><option value="request_body">请求体</option><option value="response">响应</option></select></label>
      </div>
      <p id="comparison-summary" class="diff-summary"></p>
      <div id="comparison-changes" class="diff-changes" aria-live="polite"><div class="diff-empty">对比后将在此显示变化。</div></div>
    </section>
  </main>
  <main id="openapi-import-page" class="import-page" hidden>
    <section class="import-card" aria-labelledby="openapi-import-title">
      <h1 id="openapi-import-title">从 OpenAPI 生成 Mock 接口</h1>
      <p class="import-intro">上传 OpenAPI 3 JSON 或 YAML 文件，检查并编辑生成的路由、参数和示例响应，再保存到当前 Mock 服务。</p>
      <div class="dropzone">
        <strong>选择 OpenAPI 文件</strong>
        <span>支持 .json、.yaml 和 .yml</span>
        <label class="file-button" for="openapi-file">选择文件</label>
        <input id="openapi-file" type="file" accept=".json,.yaml,.yml,application/json,text/yaml" hidden>
        <span class="file-name" id="openapi-file-name">尚未选择文件</span>
      </div>
      <div class="import-controls">
        <button class="import-action secondary" id="openapi-preview-button" type="button" disabled>解析并预览</button>
        <label><input id="openapi-select-all" type="checkbox" disabled> 全选无冲突接口</label>
        <button class="import-action" id="openapi-save-button" type="button" disabled>保存选中接口</button>
        <span id="openapi-status" role="status" aria-live="polite">选择 OpenAPI 文件后即可预览。</span>
      </div>
      <div id="openapi-route-list" class="openapi-routes" aria-live="polite"></div>
      <div id="openapi-result" aria-live="polite"></div>
    </section>
  </main>
  <main id="import-page" class="import-page" hidden>
    <section class="import-card" aria-labelledby="import-title">
      <h1 id="import-title">从 HAR 生成本地接口</h1>
      <p class="import-intro">拖入浏览器导出的 HAR 文件，预览带响应正文的 HTTP 请求，再选择要保存并立即回放的接口。Cookie、Authorization 和 Set-Cookie 不会导入。</p>
      <div class="dropzone" id="har-dropzone">
        <strong>将 HAR 文件拖到这里</strong>
        <span>也可以从电脑选择 .har 或 .json 文件</span>
        <label class="file-button" for="har-file">选择 HAR 文件</label>
        <input id="har-file" type="file" accept=".har,.json,application/json" hidden>
        <span class="file-name" id="har-file-name">尚未选择文件</span>
      </div>
      <div class="import-controls">
        <button class="import-action secondary" id="har-preview-button" type="button" disabled>读取并预览</button>
        <label><input id="har-select-all" type="checkbox" disabled> 全选可导入接口</label>
        <button class="import-action" id="har-save-button" type="button" disabled>生成并保存路由</button>
        <span id="har-status" role="status" aria-live="polite">选择 HAR 文件后即可预览。</span>
      </div>
      <div class="har-table-wrap">
        <table class="har-table">
          <thead><tr><th>导入</th><th>方法</th><th>路径</th><th>匹配查询参数</th><th>状态</th><th>Content-Type</th><th>响应预览</th><th>结果</th></tr></thead>
          <tbody id="har-entries"><tr><td class="empty" colspan="8">读取 HAR 后显示接口记录。</td></tr></tbody>
        </table>
      </div>
      <div id="har-result" aria-live="polite"></div>
    </section>
  </main>
  <main id="curl-import-page" class="import-page" hidden>
    <section class="import-card" aria-labelledby="curl-import-title">
      <h1 id="curl-import-title">从 curl 创建 Mock 接口</h1>
      <p class="import-intro">粘贴一条 curl 命令，预览解析出的请求方法、路径、查询参数、请求头和请求体，再创建可编辑的本地 Mock 路由。</p>
      <div class="field"><label for="curl-command">curl 命令</label><textarea id="curl-command" placeholder="curl 'https://api.example.com/v1/items?page=2' \\\n  -H 'Content-Type: application/json' \\\n  -H 'X-Client: demo' \\\n  -d '{\"name\":\"sample\"}'"></textarea></div>
      <div class="import-controls">
        <button class="import-action secondary" id="curl-preview-button" type="button">解析并预览</button>
        <button class="import-action" id="curl-create-button" type="button" disabled>创建 Mock 路由</button>
        <span id="curl-status" role="status" aria-live="polite">粘贴 curl 命令后即可解析。</span>
      </div>
      <div id="curl-preview" class="har-table-wrap" hidden></div>
      <div id="curl-result" aria-live="polite"></div>
    </section>
  </main>
  <main id="playground-page" class="playground-page" hidden>
    <section class="playground-panel" aria-labelledby="playground-title">
      <h1 id="playground-title">Webhook 事件调试</h1>
      <p class="subtitle">向本地接收端发送自定义事件，并检查实际响应。</p>
      <div class="playground-config">
        <div class="field"><label for="playground-url">接收地址</label><input id="playground-url" type="url" placeholder="http://127.0.0.1:9000/webhook"></div>
        <button id="save-playground-config" class="secondary" type="button">保存接收地址</button>
      </div>
      <p id="playground-config-status" class="playground-status" role="status"></p>
      <div class="playground-layout">
        <section class="playground-card" aria-labelledby="playground-editor-title">
          <h2 id="playground-editor-title">事件编辑器</h2>
          <div class="field"><label for="playground-event-name">事件名称</label><input id="playground-event-name" type="text" value="order.created" maxlength="200"></div>
          <div class="field"><label for="playground-headers">请求头 JSON</label><textarea id="playground-headers" spellcheck="false">{}</textarea></div>
          <div class="field"><label for="playground-payload">事件载荷 JSON</label><textarea id="playground-payload" spellcheck="false">{
  "order_id": "order-42",
  "status": "created"
}</textarea></div>
          <div class="playground-actions">
            <button id="send-playground-event" class="send" type="button">发送事件</button>
          </div>
          <div class="saved-payload-controls">
            <div class="field"><label for="saved-playground-name">常用载荷名称</label><input id="saved-playground-name" type="text" placeholder="例如：订单创建" maxlength="80"></div>
            <button id="save-playground-payload" class="secondary" type="button">保存载荷</button>
            <button id="delete-playground-payload" class="secondary" type="button">删除已选</button>
          </div>
          <div class="field"><label for="saved-playground-payloads">已保存载荷</label><select id="saved-playground-payloads"><option value="">选择常用载荷</option></select></div>
          <p id="playground-editor-status" class="playground-status" role="status"></p>
        </section>
        <section class="playground-card" aria-labelledby="playground-history-title">
          <h2 id="playground-history-title">发送记录</h2>
          <div id="playground-events" class="playground-history"><div class="empty">正在读取记录…</div></div>
          <div id="playground-event-detail" class="empty">发送或选择一条记录，查看接收端状态码和响应正文。</div>
        </section>
      </div>
    </section>
  </main>
  <script>
    (() => {
      const methods = ['get', 'post', 'put', 'patch', 'delete', 'head', 'options', 'trace'];
      const routeList = document.querySelector('#routes');
      const postmanExportButton = document.querySelector('#export-postman-collection');
      const postmanExportPanel = document.querySelector('#postman-export-panel');
      const openapiExportButton = document.querySelector('#openapi-export-button');
      const openapiExportStatus = document.querySelector('#openapi-export-status');
      const detail = document.querySelector('#detail');
      const sequenceView = document.querySelector('#sequence-view');
      const sequenceSteps = document.querySelector('#sequence-steps');
      const sequenceStatus = document.querySelector('#sequence-status');
      const sequenceResults = document.querySelector('#sequence-results');
      const sequenceName = document.querySelector('#sequence-name');
      const comparisonPage = document.querySelector('#comparison-page');
      const comparisonTab = document.querySelector('#comparison-tab');
      const openapiImportPage = document.querySelector('#openapi-import-page');
      const openapiImportTab = document.querySelector('#openapi-import-tab');
      const openapiFile = document.querySelector('#openapi-file');
      const openapiFileName = document.querySelector('#openapi-file-name');
      const openapiPreviewButton = document.querySelector('#openapi-preview-button');
      const openapiSelectAll = document.querySelector('#openapi-select-all');
      const openapiSaveButton = document.querySelector('#openapi-save-button');
      const openapiStatus = document.querySelector('#openapi-status');
      const openapiRouteList = document.querySelector('#openapi-route-list');
      const openapiResult = document.querySelector('#openapi-result');
      const comparisonBefore = document.querySelector('#comparison-before');
      const comparisonAfter = document.querySelector('#comparison-after');
      const comparisonButton = document.querySelector('#compare-openapi');
      const comparisonStatus = document.querySelector('#comparison-status');
      const comparisonSummary = document.querySelector('#comparison-summary');
      const comparisonChanges = document.querySelector('#comparison-changes');
      const comparisonQuery = document.querySelector('#comparison-query');
      const comparisonType = document.querySelector('#comparison-type');
      const comparisonKind = document.querySelector('#comparison-kind');
      const downloadDiffButton = document.querySelector('#download-openapi-diff');
      let routes = [];
      let documentRoutes = [];
      let activeDocument = null;
      let globalScenarioState = null;
      let globalScenarioInProgress = false;
      let active = -1;
      let contractChanges = [];
      let comparedFileNames = { before: '', after: '' };
      let openapiText = '';
      let openapiFilename = '';
      let openapiPreviewRoutes = [];
      let openapiRouteEditors = [];
      let fieldCounter = 0;
      let webhookConfig = { url: '' };
      let selectedEventId = null;
      let webhookEvents = [];
      let playgroundConfig = { url: '' };
      let selectedPlaygroundEventId = null;
      let playgroundEvents = [];
      let sequenceDraft = [];
      let savedSequences = [];
      let responseVariants = new Map();
      let routeDelays = new Map();
      let responseTemplates = new Map();
      let orderedPlaybackRoutes = new Map();
      const orderedPlaybackDrafts = new Map();
      let activeScenarioSelectionSync = null;
      let requestRules = new Map();
      const requestRuleDrafts = new Map();
      let statefulScenarios = new Map();
      let statefulScenarioLoadError = '';
      const creatingVariantFor = new Set();
      const responseVariantEditSelections = new Map();
      let responseVariantLoadError = '';
      let routeDelayLoadError = '';
      let responseTemplateLoadError = '';
      let orderedPlaybackLoadError = '';
      let requestRuleLoadError = '';
      const routesPage = document.querySelector('#routes-page');
      const globalScenarioPanel = document.querySelector('#global-scenario-panel');
      const globalScenarioSelect = document.querySelector('#global-scenario-select');
      const globalScenarioCurrent = document.querySelector('#global-scenario-current');
      const globalScenarioStatus = document.querySelector('#global-scenario-status');
      const reloadGlobalScenariosButton = document.querySelector('#reload-global-scenarios');
      const statePage = document.querySelector('#state-page');
      const stateTab = document.querySelector('#state-tab');
      const collectionsPage = document.querySelector('#collections-page');
      const collectionsTab = document.querySelector('#collections-tab');
      const acceptancePage = document.querySelector('#acceptance-page');
      const acceptanceTab = document.querySelector('#acceptance-tab');
      const acceptanceCasesJson = document.querySelector('#acceptance-cases-json');
      const acceptanceCasesStatus = document.querySelector('#acceptance-cases-status');
      const acceptanceCasesResults = document.querySelector('#acceptance-cases-results');
      const reloadAcceptanceCasesButton = document.querySelector('#reload-acceptance-cases');
      const saveAcceptanceCasesButton = document.querySelector('#save-acceptance-cases');
      const runAcceptanceCasesButton = document.querySelector('#run-acceptance-cases');
      const collectionList = document.querySelector('#collection-list');
      const collectionCreateStatus = document.querySelector('#collection-create-status');
      let statefulCollections = [];
      let selectedCollectionId = '';
      let collectionLoadSequence = 0;
      let acceptanceCasesLoaded = false;
      let acceptanceCasesLoadInProgress = false;
      let acceptanceCasesSavedJson = null;
      const projectStateJson = document.querySelector('#project-state-json');
      const projectStateStatus = document.querySelector('#project-state-status');
      const sequencesTab = document.querySelector('#sequences-tab');
      const importPage = document.querySelector('#import-page');
      const curlImportPage = document.querySelector('#curl-import-page');
      const routesTab = document.querySelector('#routes-tab');
      const importTab = document.querySelector('#import-tab');
      const curlImportTab = document.querySelector('#curl-import-tab');
      const curlCommand = document.querySelector('#curl-command');
      const curlPreviewButton = document.querySelector('#curl-preview-button');
      const curlCreateButton = document.querySelector('#curl-create-button');
      const curlStatus = document.querySelector('#curl-status');
      const curlPreview = document.querySelector('#curl-preview');
      const curlResult = document.querySelector('#curl-result');
      const playgroundTab = document.querySelector('#playground-tab');
      const playgroundPage = document.querySelector('#playground-page');
      const requestLogTab = document.querySelector('#request-log-tab');
      const requestLogPage = document.querySelector('#request-log-page');
      const requestLogRoutes = document.querySelector('#request-log-routes');
      const requestLogList = document.querySelector('#request-log-list');
      const requestLogStatus = document.querySelector('#request-log-status');
      const requestLogStatusFilter = document.querySelector('#request-log-status-filter');
      const requestLogCompareStatus = document.querySelector('#request-log-compare-status');
      const requestLogCompareButton = document.querySelector('#request-log-compare-button');
      const requestLogCompareClearButton = document.querySelector('#request-log-compare-clear-button');
      const requestLogCompareView = document.querySelector('#request-log-compare-view');
      const requestLogCompareBackButton = document.querySelector('#request-log-compare-back-button');
      const requestLogCompareResults = document.querySelector('#request-log-compare-results');
      const requestLogExportStatus = document.querySelector('#request-log-export-status');
      const requestLogExportSelectAllButton = document.querySelector('#request-log-export-select-all');
      const requestLogExportClearButton = document.querySelector('#request-log-export-clear');
      const requestLogExportButton = document.querySelector('#export-request-log-har');
      const webhookCaptureTab = document.querySelector('#webhook-capture-tab');
      const webhookCapturePage = document.querySelector('#webhook-capture-page');
      const webhookCaptureStatus = document.querySelector('#webhook-capture-status');
      const webhookCaptureEndpointsList = document.querySelector('#webhook-capture-endpoints');
      const webhookCaptureAddressPanel = document.querySelector('#webhook-capture-address-panel');
      const webhookCaptureRequestsList = document.querySelector('#webhook-capture-requests');
      const webhookCaptureDetail = document.querySelector('#webhook-capture-detail');
      const workbuddyTab = document.querySelector('#workbuddy-tab');
      const workbuddyPage = document.querySelector('#workbuddy-page');
      const workbuddyStatus = document.querySelector('#workbuddy-status');
      const workbuddyModelSelect = document.querySelector('#workbuddy-model');
      const workbuddyScenarioSelect = document.querySelector('#workbuddy-scenario');
      const workbuddyCurrent = document.querySelector('#workbuddy-current');
      const workbuddyModelsContainer = document.querySelector('#workbuddy-models');
      const workbuddyReplaysContainer = document.querySelector('#workbuddy-replays');
      const reloadWorkbuddyButton = document.querySelector('#reload-workbuddy');
      const saveWorkbuddySettingsButton = document.querySelector('#save-workbuddy-settings');
      const exportWorkbuddyReplaysButton = document.querySelector('#export-workbuddy-replays');
      let requestLogRows = [];
      let selectedRequestRoute = '';
      let selectedRequestStatus = 'all';
      let selectedRequestCompareIds = [];
      let requestLogCompareNotice = '';
      const selectedRequestExportIds = new Set();
      let requestLogExportNotice = '';
      let requestLogExportNoticeIsError = false;
      let requestLogExportInProgress = false;
      let activeRequestReplay = null;
      let activeRouteHistoryRefresh = null;
      const requestLogDrafts = new Map();
      const requestLogReplayResults = new Map();
      const requestLogDirectReplayResults = new Map();
      let webhookCaptureEndpoints = [];
      let selectedWebhookCaptureId = '';
      let selectedWebhookCaptureRequestId = '';
      let webhookCaptureRequest = null;
      let webhookCaptureDraft = null;
      let webhookCaptureLoadInProgress = false;
      let workbuddyState = null;
      let workbuddyModelCatalog = [];
      let workbuddyReplays = [];
      let workbuddyLoadInProgress = false;
      const harFile = document.querySelector('#har-file');
      const harDropzone = document.querySelector('#har-dropzone');
      const harFileName = document.querySelector('#har-file-name');
      const harPreviewButton = document.querySelector('#har-preview-button');
      const harSelectAll = document.querySelector('#har-select-all');
      const harSaveButton = document.querySelector('#har-save-button');
      const harStatus = document.querySelector('#har-status');
      const harEntries = document.querySelector('#har-entries');
      const harResult = document.querySelector('#har-result');
      let harText = '';
      let harDocument = null;
      let harPreviewRows = [];
      let chosenHarFile = null;
      let harSelectionGeneration = 0;
      let curlRequest = null;

      postmanExportButton.addEventListener('click', () => {
        if (!postmanExportPanel.firstChild) {
          postmanExportPanel.append(renderPostmanExportActions(null, 'Mockdock 接口集合'));
        }
        postmanExportPanel.hidden = !postmanExportPanel.hidden;
        postmanExportButton.setAttribute('aria-expanded', String(!postmanExportPanel.hidden));
        if (!postmanExportPanel.hidden) {
          const actions = postmanExportPanel.querySelector('details');
          if (actions) actions.open = true;
          postmanExportPanel.querySelector('input[type="text"]')?.focus();
        }
      });

      openapiExportButton.addEventListener('click', async () => {
        openapiExportButton.disabled = true;
        openapiExportStatus.textContent = '正在生成 OpenAPI 文档…';
        openapiExportStatus.className = '';
        try {
          const response = await fetch('/_mockdock/openapi-export', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({})
          });
          let result = null;
          try { result = await response.json(); } catch (_) {}
          if (!response.ok) {
            const message = result && typeof result.error === 'string' ? result.error : 'HTTP ' + response.status;
            throw new Error(message);
          }
          if (!result || typeof result !== 'object' || Array.isArray(result)) {
            throw new Error('服务器未返回有效的 OpenAPI JSON 文档');
          }

          const hasWrappedDocument = Object.prototype.hasOwnProperty.call(result, 'document');
          let openapiDocument = hasWrappedDocument ? result.document : result;
          if (typeof openapiDocument === 'string') {
            try { openapiDocument = JSON.parse(openapiDocument); } catch (_) {
              throw new Error('服务器返回的 OpenAPI 文档不是有效 JSON');
            }
          }
          if (!openapiDocument || typeof openapiDocument !== 'object' || Array.isArray(openapiDocument)) {
            throw new Error('服务器未返回有效的 OpenAPI JSON 文档');
          }
          if (!hasWrappedDocument && Object.prototype.hasOwnProperty.call(openapiDocument, 'warnings')) {
            openapiDocument = { ...openapiDocument };
            delete openapiDocument.warnings;
          }

          const blob = new Blob([JSON.stringify(openapiDocument, null, 2)], { type: 'application/json;charset=utf-8' });
          const downloadUrl = URL.createObjectURL(blob);
          const link = document.createElement('a');
          const suggestedName = openapiDocument.info && typeof openapiDocument.info.title === 'string' ? openapiDocument.info.title : 'mockdock-openapi';
          const fileName = suggestedName.replace(/[\\/:*?"<>|]+/g, '-').replace(/\s+/g, ' ').trim() || 'mockdock-openapi';
          link.href = downloadUrl;
          link.download = fileName + '.openapi.json';
          link.click();
          setTimeout(() => URL.revokeObjectURL(downloadUrl), 1000);

          const warningValues = Array.isArray(result.warnings) ? result.warnings : (result.warnings ? [result.warnings] : []);
          const warnings = warningValues.map(item => {
            if (typeof item === 'string') return item;
            if (item && typeof item.message === 'string') return item.message;
            try { return JSON.stringify(item); } catch (_) { return String(item); }
          }).filter(Boolean);
          if (warnings.length) {
            openapiExportStatus.textContent = 'OpenAPI 文档已下载。导出提示：' + warnings.join('；');
            openapiExportStatus.className = 'warning';
          } else {
            openapiExportStatus.textContent = 'OpenAPI 文档已下载。';
            openapiExportStatus.className = '';
          }
        } catch (error) {
          const message = error instanceof TypeError
            ? '无法连接到 Mock 服务，请确认服务仍在运行。'
            : (error && error.message ? error.message : '请稍后重试。');
          openapiExportStatus.textContent = '导出失败：' + message;
          openapiExportStatus.className = 'error';
        } finally {
          openapiExportButton.disabled = false;
        }
      });

      function el(tag, text, className) {
        const node = document.createElement(tag);
        if (text !== undefined) node.textContent = text;
        if (className) node.className = className;
        return node;
      }

      function setGlobalScenarioBusy(busy) {
        globalScenarioInProgress = busy;
        globalScenarioPanel.setAttribute('aria-busy', String(busy));
        globalScenarioSelect.disabled = busy || !globalScenarioState;
        reloadGlobalScenariosButton.disabled = busy;
      }

      function renderGlobalScenario(state) {
        globalScenarioState = state;
        const current = state.scenario;
        const scenarios = state.scenarios || [];
        const options = [el('option', '不启用全局场景（沿用接口配置）')];
        options[0].value = '';
        scenarios.forEach(scenario => {
          const name = scenario.name === scenario.id ? scenario.id : scenario.name + '（' + scenario.id + '）';
          const coverage = Array.isArray(scenario.routes) ? ' · ' + scenario.routes.length + ' 个接口' : '';
          const option = el('option', name + coverage);
          option.value = scenario.id;
          options.push(option);
        });
        const selected = scenarios.find(scenario => scenario.id === current);
        if (current && !selected) {
          const unavailable = el('option', current + '（当前无可用接口）');
          unavailable.value = current;
          unavailable.disabled = true;
          options.push(unavailable);
        }
        globalScenarioSelect.replaceChildren(...options);
        globalScenarioSelect.value = current || '';
        globalScenarioCurrent.textContent = current
          ? '当前全局场景：' + (selected && selected.name !== current ? selected.name + '（' + current + '）' : current)
          : '当前全局场景：未启用，沿用各接口原有响应。';
        if (activeDocument) activeDocument['x-mockdock-global-scenario'] = current;
      }

      async function globalScenarioApi(options) {
        const response = await fetch('/_mockdock/scenario', options || {});
        let result = {};
        try { result = await response.json(); } catch (_) {}
        if (!response.ok) throw new Error(result.error || ('HTTP ' + response.status));
        return result;
      }

      async function loadGlobalScenario() {
        if (globalScenarioInProgress) return;
        setGlobalScenarioBusy(true);
        globalScenarioStatus.textContent = '正在读取全局场景…';
        globalScenarioStatus.className = 'global-scenario-status';
        try {
          renderGlobalScenario(await globalScenarioApi());
          globalScenarioStatus.textContent = '场景已刷新，选择后立即应用于后续请求。';
        } catch (error) {
          globalScenarioStatus.textContent = '全局场景读取失败：' + error.message + '，请点击“刷新场景”重试。';
          globalScenarioStatus.className = 'global-scenario-status error';
          if (!globalScenarioState) globalScenarioCurrent.textContent = '当前全局场景：读取失败，状态未知。';
        } finally {
          setGlobalScenarioBusy(false);
        }
      }

      globalScenarioSelect.addEventListener('change', async () => {
        if (globalScenarioInProgress || !globalScenarioState) return;
        const scenario = globalScenarioSelect.value || null;
        if (scenario === globalScenarioState.scenario) return;
        const previous = globalScenarioState;
        setGlobalScenarioBusy(true);
        globalScenarioStatus.textContent = '正在切换全局场景…';
        globalScenarioStatus.className = 'global-scenario-status';
        try {
          renderGlobalScenario(await globalScenarioApi({
            method: 'PUT',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ scenario })
          }));
          globalScenarioStatus.textContent = scenario
            ? '全局场景已切换，后续请求立即生效。'
            : '全局场景已清除，后续请求沿用各接口原有响应。';
        } catch (error) {
          renderGlobalScenario(previous);
          globalScenarioStatus.textContent = '全局场景切换失败：' + error.message + '，已恢复原选择。';
          globalScenarioStatus.className = 'global-scenario-status error';
        } finally {
          setGlobalScenarioBusy(false);
        }
      });
      reloadGlobalScenariosButton.addEventListener('click', loadGlobalScenario);

      function formatRequestLogValue(value) {
        if (value === undefined || value === null || value === '') return '（空）';
        return typeof value === 'string' ? value : JSON.stringify(value, null, 2);
      }

      function isSensitiveRequestLogName(value) {
        const normalized = String(value).replace(/([a-z0-9])([A-Z])/g, '$1_$2');
        return /(?:^|[^a-z0-9])(?:auth|authorization|authentication|token|secret|password|passwd|credential|api[-_]?key|access[-_]?key|cookie|session|signature|private[-_]?key)(?:$|[^a-z0-9])/i.test(normalized);
      }

      function redactRequestLogValue(value) {
        if (Array.isArray(value)) return value.map(redactRequestLogValue);
        if (value && typeof value === 'object') {
          return Object.fromEntries(Object.entries(value).map(([name, item]) => [
            name,
            isSensitiveRequestLogName(name) ? '[已脱敏]' : redactRequestLogValue(item)
          ]));
        }
        if (typeof value !== 'string' || !value) return value;
        try {
          const parsed = JSON.parse(value);
          if (parsed && typeof parsed === 'object') return JSON.stringify(redactRequestLogValue(parsed), null, 2);
        } catch (_) {}
        return value.split(/\r?\n/).map(line => {
          const match = line.match(/^(\s*['\"]?([\w.-]+)['\"]?\s*[:=]\s*)(.*)$/);
          return match && isSensitiveRequestLogName(match[2]) ? match[1] + '[已脱敏]' : line;
        }).join('\n');
      }

      function requestHistoryResponse(request) {
        const response = request.original_response || request.logged_response || request.response_details || request.response || {};
        const hasSnapshot = Boolean(response && typeof response === 'object'
          && Object.prototype.hasOwnProperty.call(response, 'status')
          && Object.prototype.hasOwnProperty.call(response, 'headers')
          && Object.prototype.hasOwnProperty.call(response, 'body')
          && Object.prototype.hasOwnProperty.call(response, 'body_exists'));
        const bodyExists = response.body_exists === undefined
          ? Object.prototype.hasOwnProperty.call(response, 'body')
            || Object.prototype.hasOwnProperty.call(request, 'response_body')
          : Boolean(response.body_exists);
        const body = Object.prototype.hasOwnProperty.call(response, 'body') ? response.body : request.response_body;
        const headers = response.headers || request.response_headers;
        const status = response.status ?? request.response_status ?? request.status;
        return {
          status: status === undefined || status === null ? null : status,
          headers: headers && typeof headers === 'object' ? redactRequestLogValue(headers) : null,
          body: bodyExists ? redactRequestLogValue(body) : null,
          bodyExists,
          body_type: response.body_type || request.response_body_type || null,
          name: response.name || request.response_name || null,
          id: response.id || request.response_variant_id || null,
          hasSnapshot
        };
      }

      function normalizedReplayResponse(result, httpStatus) {
        const outer = result && typeof result === 'object' ? result : {};
        const response = outer.response || outer.replayed_response || (outer.result && outer.result.response) || outer;
        const bodyExists = response.body_exists === undefined
          ? Object.prototype.hasOwnProperty.call(response, 'body')
            || Object.prototype.hasOwnProperty.call(response, 'response_body')
          : Boolean(response.body_exists);
        const body = Object.prototype.hasOwnProperty.call(response, 'body')
          ? response.body
          : (Object.prototype.hasOwnProperty.call(response, 'response_body') ? response.response_body : outer.error);
        const status = response.status ?? response.response_status ?? outer.response_status ?? outer.status ?? httpStatus;
        return {
          status: status === undefined || status === null ? null : status,
          headers: redactRequestLogValue(response.headers || response.response_headers || outer.response_headers || outer.headers || null),
          body: bodyExists || outer.error ? redactRequestLogValue(body) : null,
          bodyExists: bodyExists || Boolean(outer.error),
          body_type: response.body_type || outer.body_type || null,
          name: response.name || null,
          id: response.id || response.variant_id || null,
          hasSnapshot: Boolean(response && typeof response === 'object'
            && Object.prototype.hasOwnProperty.call(response, 'status')
            && Object.prototype.hasOwnProperty.call(response, 'headers')
            && Object.prototype.hasOwnProperty.call(response, 'body')
            && Object.prototype.hasOwnProperty.call(response, 'body_exists'))
        };
      }

      function appendRequestHistoryResponse(content, title, response, emptyMessage) {
        const section = el('section', undefined, 'request-log-detail request-log-response-detail');
        const value = {};
        if (response.status !== null && response.status !== undefined) value.status = response.status;
        if (response.body_type) value.body_type = response.body_type;
        if (response.name) value.name = response.name;
        if (response.id) value.variant_id = response.id;
        if (response.headers && typeof response.headers === 'object') value.headers = redactRequestLogValue(response.headers);
        value.body = response.bodyExists ? redactRequestLogValue(response.body) : emptyMessage;
        section.append(
          el('h3', title),
          el('p', '响应耗时：' + requestLogResponseDuration(response), 'request-log-response-duration')
        );
        if (response.hasSnapshot === false) {
          section.append(el('p', '此历史记录没有完整响应快照；以下内容可能缺少响应头或响应体。', 'request-log-editor-hint'));
        }
        section.append(el('pre', formatRequestLogValue(value)));
        content.append(section);
      }

      function requestHistoryBodyText(body) {
        if (body === undefined) return '';
        if (body === null) return 'null';
        return typeof body === 'string' ? body : JSON.stringify(body, null, 2);
      }

      function requestHistoryBodyType(request) {
        const knownType = String(request.body_type || '').toLowerCase();
        if (['json', 'text', 'none'].includes(knownType)) return knownType;
        const headers = request.headers && typeof request.headers === 'object' ? request.headers : {};
        const contentType = Object.entries(headers).find(([name]) => name.toLowerCase() === 'content-type')?.[1] || '';
        const mediaType = String(contentType).split(';', 1)[0].trim().toLowerCase();
        const isJson = mediaType === 'application/json' || mediaType.endsWith('+json');
        if (request.body === undefined) return 'none';
        if (request.body === null) return isJson ? 'json' : 'none';
        if (request.body === '') return 'none';
        if (typeof request.body !== 'string') return 'json';
        return isJson ? 'json' : 'text';
      }

      function requestHistoryDraft(request) {
        const savedDraft = requestLogDrafts.get(String(request.id));
        if (savedDraft) return { ...savedDraft, body_type: savedDraft.body_type || requestHistoryBodyType(request) };
        return {
          method: request.method || 'GET',
          path: request.path || '',
          query: JSON.stringify(request.query || {}, null, 2),
          headers: JSON.stringify(request.headers || {}, null, 2),
          body: requestHistoryBodyText(request.body),
          body_type: requestHistoryBodyType(request)
        };
      }

      function parseRequestHistoryObject(value, label) {
        let parsed;
        try { parsed = JSON.parse(value || '{}'); } catch (_) {
          throw new Error(label + '必须是有效 JSON');
        }
        if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) {
          throw new Error(label + '必须是 JSON 对象');
        }
        return parsed;
      }

      function renderRequestHistoryReplayResult(target, request, result) {
        target.replaceChildren();
        if (result?.replay_request_id !== undefined && result?.replay_request_id !== null) {
          target.append(el('p', '重放请求 ID：' + result.replay_request_id, 'request-log-replay-id'));
        }
        const comparison = el('div', undefined, 'request-log-replay-comparison');
        const original = result?.original_response || requestHistoryResponse(request);
        appendRequestHistoryResponse(comparison, '原始响应', original, '历史记录中没有保存响应体');
        appendRequestHistoryResponse(comparison, '重放响应', result?.replay_response || {}, result ? '服务器未返回响应体' : '尚未重放');
        target.append(comparison);
      }

      function renderRequestHistoryDirectReplayResult(target, request, result) {
        target.replaceChildren();
        if (!result) return;
        if (result.replay_request_id !== undefined && result.replay_request_id !== null) {
          target.append(el('p', '重放请求 ID：' + result.replay_request_id, 'request-log-replay-id'));
        }
        if (result.response) {
          appendRequestHistoryResponse(target, '直接重放响应', result.response, '重放响应没有响应体');
        }
      }

      function appendRequestHistoryDirectReplay(content, request) {
        const section = el('section', undefined, 'request-log-direct-replay');
        section.append(el('h3', '无需编辑，直接重放'));
        if (request.body_replayable === false) {
          section.append(el('p', request.body_replay_reason || '原请求体未保存；如需重放，请在下方编辑并补充请求体。', 'request-log-editor-hint'));
        }
        const replayButton = el('button', '直接重放', 'primary request-log-direct-replay-button');
        replayButton.type = 'button';
        const status = el('span', '', 'request-log-editor-status');
        status.setAttribute('role', 'status');
        const result = el('div', undefined, 'request-log-direct-replay-result');
        const savedResult = requestLogDirectReplayResults.get(String(request.id));
        if (savedResult) {
          status.textContent = savedResult.statusText;
          if (savedResult.failed) status.classList.add('error');
        }
        renderRequestHistoryDirectReplayResult(result, request, savedResult);
        replayButton.addEventListener('click', async () => {
          replayButton.disabled = true;
          status.className = 'request-log-editor-status';
          status.textContent = '正在直接重放…';
          try {
            const response = await fetch('/_mockdock/request-log/' + encodeURIComponent(request.id) + '/replay', {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({})
            });
            const responseText = await response.text();
            let responseBody;
            try { responseBody = responseText ? JSON.parse(responseText) : {}; }
            catch (_) { responseBody = { body: responseText }; }
            const replayResponse = normalizedReplayResponse(
              responseBody.replay_response || responseBody.response || responseBody,
              response.status
            );
            const failed = !response.ok;
            const errorMessage = responseBody && typeof responseBody.error === 'string'
              ? responseBody.error
              : 'HTTP ' + response.status;
            const statusText = failed
              ? '直接重放失败：' + errorMessage
              : replayResponse.status === null
                ? '直接重放完成，响应状态未知'
                : '直接重放完成 · HTTP ' + replayResponse.status;
            const replayResult = {
              replay_request_id: responseBody.replay_request_id,
              response: replayResponse,
              statusText,
              failed
            };
            requestLogDirectReplayResults.set(String(request.id), replayResult);
            status.textContent = statusText;
            if (failed || replayResponse.status >= 400) status.classList.add('error');
            renderRequestHistoryDirectReplayResult(result, request, replayResult);
            if (!response.ok) return;
            await loadRequestLog();
          } catch (error) {
            const replayResult = {
              response: normalizedReplayResponse({ error: error.message }, null),
              statusText: '直接重放失败：' + error.message,
              failed: true
            };
            requestLogDirectReplayResults.set(String(request.id), replayResult);
            status.textContent = replayResult.statusText;
            status.classList.add('error');
            renderRequestHistoryDirectReplayResult(result, request, replayResult);
          } finally {
            replayButton.disabled = false;
          }
        });
        section.append(replayButton, status, result);
        content.append(section);
      }

      function appendRequestHistoryEditor(content, request) {
        const editor = el('section', undefined, 'request-log-editor');
        editor.append(el('h3', '编辑请求并直接重放'));
        const grid = el('div', undefined, 'request-log-editor-grid');
        const draft = requestHistoryDraft(request);
        const fields = {};
        const addField = (label, tag, key, wide = false) => {
          const wrapper = el('label', undefined, 'request-log-editor-field' + (wide ? ' request-log-editor-field-wide' : ''));
          wrapper.append(el('span', label));
          const input = el(tag, undefined, 'request-log-edit-' + key);
          input.setAttribute('aria-label', label);
          if (tag === 'input') input.type = 'text';
          else if (tag === 'textarea') input.spellcheck = false;
          input.value = draft[key];
          wrapper.append(input);
          grid.append(wrapper);
          fields[key] = input;
        };
        addField('方法', 'input', 'method');
        addField('路径', 'input', 'path');
        addField('查询参数 JSON', 'textarea', 'query', true);
        addField('请求头 JSON', 'textarea', 'headers', true);
        addField('请求体（JSON 或文本）', 'textarea', 'body', true);
        const bodyTypeWrapper = el('label', undefined, 'request-log-editor-field');
        bodyTypeWrapper.append(el('span', '请求体类型'));
        const bodyType = el('select', undefined, 'request-log-edit-body_type');
        bodyType.setAttribute('aria-label', '请求体类型');
        [['none', '无请求体'], ['json', 'JSON'], ['text', '文本']].forEach(([value, label]) => {
          const option = el('option', label);
          option.value = value;
          bodyType.append(option);
        });
        bodyType.value = draft.body_type;
        bodyTypeWrapper.append(bodyType);
        grid.append(bodyTypeWrapper);
        fields.body_type = bodyType;
        editor.append(grid);
        if (request.body_replayable === false) {
          editor.append(el('p', request.body_replay_reason || '原请求体未保存，请填写可重放的文本或 JSON 请求体。', 'request-log-editor-hint'));
        }
        const replayButton = el('button', '编辑后重放', 'primary request-log-editor-replay');
        replayButton.type = 'button';
        const status = el('span', '', 'request-log-editor-status');
        status.setAttribute('role', 'status');
        const result = el('div', undefined, 'request-log-editor-result');
        renderRequestHistoryReplayResult(result, request, requestLogReplayResults.get(String(request.id)));
        const saveDraft = () => {
          requestLogDrafts.set(String(request.id), {
            method: fields.method.value,
            path: fields.path.value,
            query: fields.query.value,
            headers: fields.headers.value,
            body: fields.body.value,
            body_type: fields.body_type.value
          });
        };
        Object.values(fields).forEach(input => input.addEventListener('input', saveDraft));
        replayButton.addEventListener('click', async () => {
          replayButton.disabled = true;
          status.className = 'request-log-editor-status';
          status.textContent = '正在重放…';
          try {
            const method = fields.method.value.trim().toUpperCase();
            const path = fields.path.value.trim();
            if (!method) throw new Error('请填写请求方法');
            if (!path.startsWith('/')) throw new Error('路径必须以 / 开头');
            const query = parseRequestHistoryObject(fields.query.value, '查询参数');
            const headers = parseRequestHistoryObject(fields.headers.value, '请求头');
            let bodyType = fields.body_type.value;
            const rawBody = fields.body.value;
            let body = null;
            if (rawBody === '') {
              bodyType = 'none';
            } else if (bodyType === 'json') {
              try { body = JSON.parse(rawBody); } catch (_) {
                throw new Error('JSON 请求体必须是有效 JSON');
              }
            } else if (bodyType === 'text') {
              body = rawBody;
            }
            fields.body_type.value = bodyType;
            const payload = { method, path, query, headers, body_type: bodyType, body };
            requestLogDrafts.set(String(request.id), {
              method, path, query: fields.query.value, headers: fields.headers.value,
              body: fields.body.value, body_type: bodyType
            });
            const response = await fetch('/_mockdock/request-log/' + encodeURIComponent(request.id) + '/replay', {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify(payload)
            });
            let responseBody;
            const responseText = await response.text();
            try { responseBody = responseText ? JSON.parse(responseText) : {}; }
            catch (_) { responseBody = { body: responseText }; }
            const originalResponse = responseBody.original_response
              ? normalizedReplayResponse(responseBody.original_response, null)
              : requestHistoryResponse(request);
            const replayResponse = normalizedReplayResponse(
              responseBody.replay_response || responseBody.response || responseBody,
              response.status
            );
            const replayResult = {
              replay_request_id: responseBody.replay_request_id,
              original_response: originalResponse,
              replay_response: replayResponse
            };
            requestLogReplayResults.set(String(request.id), replayResult);
            renderRequestHistoryReplayResult(result, request, replayResult);
            if (!response.ok) {
              const message = responseBody && typeof responseBody.error === 'string'
                ? responseBody.error
                : 'HTTP ' + response.status;
              throw new Error(message);
            }
            status.textContent = '重放完成';
            await loadRequestLog();
          } catch (error) {
            status.className = 'request-log-editor-status error';
            status.textContent = '重放失败：' + error.message;
          } finally {
            replayButton.disabled = false;
          }
        });
        editor.append(replayButton, status, result);
        content.append(editor);
      }

      function requestRouteKey(request) {
        return request.method + ' ' + (request.route || request.path);
      }

      function requestReplayRouteIndex(request) {
        const method = String(request.method || '').toUpperCase();
        const requestRoute = request.route || request.path;
        return routes.findIndex(route =>
          route.method.toUpperCase() === method && (route.path === requestRoute || route.path === request.path)
        );
      }

      function replayRequestInTryIt(request) {
        const routeIndex = requestReplayRouteIndex(request);
        if (routeIndex < 0) {
          requestLogStatus.textContent = '找不到对应的接口定义';
          return;
        }
        showPage('routes');
        showRoute(routeIndex);
        if (activeRequestReplay) activeRequestReplay(request);
      }

      async function captureRequestRuleFromLog(request, button, status) {
        const routeIndex = requestReplayRouteIndex(request);
        if (routeIndex < 0) {
          status.textContent = '找不到对应的接口定义';
          status.className = 'request-log-editor-status error';
          return;
        }

        const route = routes[routeIndex];
        const routeId = routeIdentity(route);
        const method = String(request.method || route.method).toUpperCase();
        const name = ('请求记录 ' + method + ' ' + route.path).slice(0, 100);
        button.disabled = true;
        status.textContent = '正在保存规则…';
        status.className = 'request-log-editor-status';
        try {
          const response = await fetch('/_mockdock/request-log/' + encodeURIComponent(request.id) + '/capture-rule', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ name })
          });
          let result = {};
          try { result = await response.json(); } catch (_) {}
          if (!response.ok) throw new Error(result.error || 'HTTP ' + response.status);
          if (!result.rule || !result.rule.id) throw new Error('服务器没有返回已创建的规则');

          let refreshError = '';
          try {
            const ruleResult = await requestResponseRuleApi();
            requestRules = new Map((ruleResult.routes || []).map(item => [item.id, item]));
            requestRuleLoadError = '';
          } catch (error) {
            refreshError = error.message;
            requestRuleLoadError = error.message;
            const current = requestRules.get(routeId) || {};
            const rules = (current.rules || []).filter(rule => rule.id !== result.rule.id);
            rules.push(result.rule);
            requestRules.set(routeId, { ...current, configured: true, rules });
          }
          requestRuleDrafts.delete(routeId);
          const notice = refreshError
            ? '规则已创建，可继续编辑。刷新规则列表失败：' + refreshError
            : '规则已创建，可继续编辑条件和响应后保存。';
          showPage('routes');
          showRoute(routeIndex, notice);
          const panel = document.querySelector('#request-response-rules');
          if (panel) panel.scrollIntoView({ behavior: 'smooth', block: 'start' });
        } catch (error) {
          status.textContent = '保存规则失败：' + error.message;
          status.className = 'request-log-editor-status error';
          button.disabled = false;
        }
      }

      function appendRequestRuleCapture(content, request) {
        const routeAvailable = requestReplayRouteIndex(request) >= 0;
        const button = el('button', routeAvailable ? '保存为模拟规则' : '无对应接口', 'secondary request-log-rule-capture');
        button.type = 'button';
        button.disabled = !routeAvailable;
        if (!routeAvailable) button.title = '没有相同方法和路径的接口定义';
        const status = el('span', '', 'request-log-editor-status');
        status.setAttribute('role', 'status');
        status.setAttribute('aria-live', 'polite');
        button.addEventListener('click', () => captureRequestRuleFromLog(request, button, status));
        content.append(button, status);
      }

      function requestResponseStatus(request) {
        const status = Number(request.status);
        return Number.isInteger(status) && status >= 100 && status <= 599 ? status : null;
      }

      function updateRequestLogStatusOptions() {
        const selectedValue = selectedRequestStatus;
        const statusCodes = [...new Set(requestLogRows.map(requestResponseStatus).filter(status => status !== null))]
          .sort((left, right) => left - right);
        requestLogStatusFilter.replaceChildren();
        const options = [
          ['all', '全部状态'],
          ['2xx', '2xx 成功'],
          ['3xx', '3xx 重定向'],
          ['4xx', '4xx 客户端错误'],
          ['5xx', '5xx 服务端错误'],
          ['unknown', '状态未知'],
          ...statusCodes.map(status => ['status:' + status, 'HTTP ' + status])
        ];
        options.forEach(([value, label]) => {
          const option = el('option', label);
          option.value = value;
          requestLogStatusFilter.append(option);
        });
        requestLogStatusFilter.value = options.some(([value]) => value === selectedValue) ? selectedValue : 'all';
        selectedRequestStatus = requestLogStatusFilter.value;
      }

      function updateRequestLogCompareControls() {
        const selectedCount = selectedRequestCompareIds.length;
        requestLogCompareStatus.textContent = requestLogCompareNotice || (selectedCount === 2
          ? '已选择 2/2 条请求，可以开始只读对比。'
          : selectedCount === 1
            ? '已选择 1/2 条请求。再选择一条历史记录进行只读对比。'
            : '已选择 0/2 条请求。选择两条历史记录后可进行只读对比。');
        requestLogCompareButton.disabled = selectedCount !== 2;
        requestLogCompareClearButton.disabled = selectedCount === 0 && requestLogCompareResults.hidden;
      }

      function clearRequestLogComparison() {
        selectedRequestCompareIds = [];
        requestLogCompareNotice = '';
        requestLogCompareResults.replaceChildren();
        requestLogCompareResults.hidden = true;
        requestLogCompareView.hidden = true;
      }

      function hideRequestLogComparison() {
        requestLogCompareResults.replaceChildren();
        requestLogCompareResults.hidden = true;
        requestLogCompareView.hidden = true;
      }

      function requestLogResponseDuration(response) {
        const headers = response.headers;
        if (!headers || typeof headers !== 'object') return '未记录';
        const header = Object.entries(headers).find(([name]) => name.toLowerCase() === 'x-mockdock-response-time-ms');
        if (!header || header[1] === null || header[1] === undefined || String(header[1]).trim() === '') return '未记录';
        const duration = Number(header[1]);
        return Number.isFinite(duration) && duration >= 0 ? duration + ' ms' : '未记录';
      }

      function requestLogResponseStatusText(response) {
        const status = Number(response.status);
        return Number.isInteger(status) && status >= 100 && status <= 599 ? 'HTTP ' + status : '状态未知';
      }

      function requestLogResponseBodyText(response) {
        if (response.bodyExists) return requestHistoryBodyText(response.body);
        return response.hasSnapshot ? '（无响应体）' : '（历史记录中没有保存响应体）';
      }

      function requestLogLineDiff(leftLines, rightLines) {
        if (leftLines.length * rightLines.length > 250000) return null;
        const rows = Array.from({ length: leftLines.length + 1 }, () => new Uint32Array(rightLines.length + 1));
        for (let leftIndex = leftLines.length - 1; leftIndex >= 0; leftIndex -= 1) {
          for (let rightIndex = rightLines.length - 1; rightIndex >= 0; rightIndex -= 1) {
            rows[leftIndex][rightIndex] = leftLines[leftIndex] === rightLines[rightIndex]
              ? rows[leftIndex + 1][rightIndex + 1] + 1
              : Math.max(rows[leftIndex + 1][rightIndex], rows[leftIndex][rightIndex + 1]);
          }
        }
        const diff = [];
        let leftIndex = 0;
        let rightIndex = 0;
        while (leftIndex < leftLines.length || rightIndex < rightLines.length) {
          if (leftIndex < leftLines.length && rightIndex < rightLines.length
            && leftLines[leftIndex] === rightLines[rightIndex]) {
            diff.push({ left: leftLines[leftIndex], right: rightLines[rightIndex] });
            leftIndex += 1;
            rightIndex += 1;
          } else if (leftIndex < leftLines.length && (rightIndex >= rightLines.length
            || rows[leftIndex + 1][rightIndex] >= rows[leftIndex][rightIndex + 1])) {
            diff.push({ left: leftLines[leftIndex], right: '', leftClass: 'removed' });
            leftIndex += 1;
          } else {
            diff.push({ left: '', right: rightLines[rightIndex], rightClass: 'added' });
            rightIndex += 1;
          }
        }
        return diff;
      }

      function renderRequestLogComparisonColumn(request, response, diff, side, bodyText) {
        const column = el('section', undefined, 'request-log-compare-column');
        column.append(
          el('h2', request.method + ' ' + request.path),
          el('p', '响应状态：' + requestLogResponseStatusText(response)),
          el('p', '响应耗时：' + requestLogResponseDuration(response)),
          el('h3', '响应正文')
        );
        const body = el('pre');
        if (diff) {
          diff.forEach(line => {
            const lineNode = el('span', line[side], 'request-log-compare-line' + (line[side + 'Class'] ? ' ' + line[side + 'Class'] : ''));
            body.append(lineNode);
          });
        } else {
          body.textContent = bodyText;
        }
        column.append(body);
        return column;
      }

      function renderRequestLogComparison(leftRequest, rightRequest) {
        const leftResponse = requestHistoryResponse(leftRequest);
        const rightResponse = requestHistoryResponse(rightRequest);
        const leftBodyText = requestLogResponseBodyText(leftResponse);
        const rightBodyText = requestLogResponseBodyText(rightResponse);
        const diff = requestLogLineDiff(leftBodyText.split('\n'), rightBodyText.split('\n'));
        requestLogCompareResults.replaceChildren(
          el('p', diff ? '按行对齐显示响应正文差异：红色为删除，绿色为新增。' : '响应正文较长，暂不生成逐行差异；以下显示完整正文。', 'request-log-compare-note'),
          el('div', undefined, 'request-log-compare-columns')
        );
        const columns = requestLogCompareResults.lastElementChild;
        columns.append(
          renderRequestLogComparisonColumn(leftRequest, leftResponse, diff, 'left', leftBodyText),
          renderRequestLogComparisonColumn(rightRequest, rightResponse, diff, 'right', rightBodyText)
        );
        requestLogCompareView.hidden = false;
        requestLogCompareResults.hidden = false;
        requestLogCompareNotice = '';
        updateRequestLogCompareControls();
      }

      function selectRequestLogForComparison(request) {
        const requestId = String(request.id);
        const selectedIndex = selectedRequestCompareIds.indexOf(requestId);
        if (selectedIndex >= 0) {
          selectedRequestCompareIds.splice(selectedIndex, 1);
        } else if (selectedRequestCompareIds.length < 2) {
          selectedRequestCompareIds.push(requestId);
        }
        requestLogCompareNotice = '';
        hideRequestLogComparison();
        renderRequestLog();
      }

      function compareSelectedRequestLogs() {
        const selectedRequests = selectedRequestCompareIds.map(requestId =>
          requestLogRows.find(request => String(request.id) === requestId)
        );
        if (selectedRequests.length !== 2 || selectedRequests.some(request => !request)) {
          hideRequestLogComparison();
          requestLogCompareNotice = '所选记录已不存在。请重新选择后再比较。';
          updateRequestLogCompareControls();
          return;
        }
        renderRequestLogComparison(selectedRequests[0], selectedRequests[1]);
      }

      function updateRequestLogExportControls(visibleRows) {
        const selectedCount = selectedRequestExportIds.size;
        requestLogExportStatus.className = 'request-log-export-status' + (requestLogExportNoticeIsError ? ' error' : '');
        if (requestLogExportInProgress) {
          requestLogExportStatus.textContent = '正在导出 ' + selectedCount + ' 条请求 HAR…';
        } else if (requestLogExportNotice) {
          requestLogExportStatus.textContent = requestLogExportNotice;
        } else {
          requestLogExportStatus.textContent = '已选择 ' + selectedCount + ' 条请求。选择请求后可导出 HAR。';
        }
        requestLogExportSelectAllButton.disabled = requestLogExportInProgress || visibleRows.length === 0;
        requestLogExportClearButton.disabled = requestLogExportInProgress || selectedCount === 0;
        requestLogExportButton.disabled = requestLogExportInProgress || selectedCount === 0;
      }

      function selectRequestLogForExport(request, selected) {
        const requestId = String(request.id);
        if (selected) {
          selectedRequestExportIds.add(requestId);
        } else {
          selectedRequestExportIds.delete(requestId);
        }
        requestLogExportNotice = '';
        requestLogExportNoticeIsError = false;
        renderRequestLog();
      }

      function selectVisibleRequestLogsForExport(visibleRows) {
        visibleRows.forEach(request => selectedRequestExportIds.add(String(request.id)));
        requestLogExportNotice = '';
        requestLogExportNoticeIsError = false;
        renderRequestLog();
      }

      function clearRequestLogExportSelection() {
        selectedRequestExportIds.clear();
        requestLogExportNotice = '';
        requestLogExportNoticeIsError = false;
        renderRequestLog();
      }

      function visibleRequestLogRows() {
        const routeRows = selectedRequestRoute
          ? requestLogRows.filter(request => requestRouteKey(request) === selectedRequestRoute)
          : requestLogRows;
        return routeRows.filter(request => {
          if (selectedRequestStatus === 'all') return true;
          const status = requestResponseStatus(request);
          if (selectedRequestStatus === 'unknown') return status === null;
          if (selectedRequestStatus.startsWith('status:')) return status === Number(selectedRequestStatus.slice(7));
          return status !== null && String(status).startsWith(selectedRequestStatus[0]);
        });
      }

      async function exportSelectedRequestLogs() {
        if (requestLogExportInProgress || selectedRequestExportIds.size === 0) return;
        const selectedIds = Array.from(selectedRequestExportIds, requestId => Number(requestId));
        requestLogExportInProgress = true;
        requestLogExportNotice = '';
        requestLogExportNoticeIsError = false;
        renderRequestLog();
        try {
          const response = await fetch('/_mockdock/request-log/export', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ ids: selectedIds })
          });
          const result = await response.json();
          if (!response.ok) throw new Error(result.error || 'HTTP ' + response.status);
          const blob = new Blob([JSON.stringify(result, null, 2)], { type: 'application/json;charset=utf-8' });
          const downloadUrl = URL.createObjectURL(blob);
          const downloadLink = document.createElement('a');
          const timestamp = new Date().toISOString().replace(/[-:]/g, '').replace(/\.\d{3}Z$/, 'Z');
          downloadLink.href = downloadUrl;
          downloadLink.download = 'mockdock-request-log-' + timestamp + '.har';
          document.body.append(downloadLink);
          downloadLink.click();
          downloadLink.remove();
          setTimeout(() => URL.revokeObjectURL(downloadUrl), 1000);
          requestLogExportNotice = '已导出 ' + selectedIds.length + ' 条请求。';
        } catch (error) {
          requestLogExportNotice = '导出失败：' + error.message;
          requestLogExportNoticeIsError = true;
        } finally {
          requestLogExportInProgress = false;
          renderRequestLog();
        }
      }

      function renderRequestLog() {
        updateRequestLogCompareControls();
        updateRequestLogStatusOptions();
        const expandedRequestIds = new Set(
          [...requestLogList.querySelectorAll('.request-record[open]')].map(record => record.dataset.requestId)
        );
        const counts = new Map();
        requestLogRows.forEach(request => {
          const key = requestRouteKey(request);
          counts.set(key, (counts.get(key) || 0) + 1);
        });
        if (selectedRequestRoute && !counts.has(selectedRequestRoute)) selectedRequestRoute = '';

        requestLogRoutes.replaceChildren();
        const allButton = el('button', undefined, 'request-log-route' + (selectedRequestRoute ? '' : ' active'));
        allButton.type = 'button';
        allButton.append(el('strong', '全部'), el('span', '请求 (' + requestLogRows.length + ')'));
        allButton.addEventListener('click', () => { selectedRequestRoute = ''; renderRequestLog(); });
        requestLogRoutes.append(allButton);
        [...counts.entries()].forEach(([key, count]) => {
          const [method, ...routeParts] = key.split(' ');
          const button = el('button', undefined, 'request-log-route' + (selectedRequestRoute === key ? ' active' : ''));
          button.type = 'button';
          button.append(el('strong', method), el('span', routeParts.join(' ') + ' (' + count + ')'));
          button.addEventListener('click', () => { selectedRequestRoute = key; renderRequestLog(); });
          requestLogRoutes.append(button);
        });

        const visibleRows = visibleRequestLogRows();
        updateRequestLogExportControls(visibleRows);
        requestLogList.replaceChildren();
        if (!visibleRows.length) {
          requestLogList.append(el('div', '还没有收到请求。向 Mock 接口发送请求后，记录会自动显示在这里。', 'empty'));
          return;
        }

        visibleRows.forEach(request => {
          const record = document.createElement('details');
          record.className = 'request-record';
          record.dataset.requestId = String(request.id);
          record.open = expandedRequestIds.has(String(request.id));
          const originalResponse = requestHistoryResponse(request);
          const row = el('div', undefined, 'request-record-row');
          const requestId = String(request.id);
          const selectedForComparison = selectedRequestCompareIds.includes(requestId);
          const actions = el('div', undefined, 'request-record-actions');
          const exportLabel = el('label', undefined, 'request-record-export-label');
          const exportSelect = el('input', undefined, 'request-record-export-select');
          exportSelect.type = 'checkbox';
          exportSelect.checked = selectedRequestExportIds.has(requestId);
          exportSelect.disabled = requestLogExportInProgress;
          exportSelect.setAttribute('aria-label', '选择 ' + request.method + ' ' + request.path + ' 导出 HAR');
          exportSelect.addEventListener('change', () => selectRequestLogForExport(request, exportSelect.checked));
          exportLabel.append(exportSelect, document.createTextNode('导出'));
          actions.append(exportLabel);
          const compareSelect = el('button', selectedForComparison ? '已选择' : '选择对比', 'request-record-compare-select');
          compareSelect.type = 'button';
          compareSelect.setAttribute('aria-pressed', selectedForComparison ? 'true' : 'false');
          compareSelect.setAttribute('aria-label', '选择 ' + request.method + ' ' + request.path + ' 进行响应对比');
          compareSelect.disabled = !selectedForComparison && selectedRequestCompareIds.length >= 2;
          compareSelect.addEventListener('click', () => selectRequestLogForComparison(request));
          actions.append(compareSelect);
          row.append(actions);
          const summary = document.createElement('summary');
          summary.append(
            el('span', request.method, 'method'),
            el('span', request.path, 'request-record-path'),
            el('span', requestResponseStatus(request) === null ? '状态未知' : 'HTTP ' + requestResponseStatus(request),
              'request-record-response-status' + (requestResponseStatus(request) !== null && requestResponseStatus(request) >= 400 ? ' error' : '')),
            el('span', '响应耗时：' + requestLogResponseDuration(originalResponse), 'request-record-response-duration'),
            el('time', new Date(request.timestamp).toLocaleString(), 'request-record-time')
          );
          record.append(summary);

          const content = el('div', undefined, 'request-record-content');
          const addDetail = (title, value) => {
            const section = el('section', undefined, 'request-log-detail');
            section.append(el('h3', title), el('pre', formatRequestLogValue(value)));
            content.append(section);
          };
          addDetail('查询参数', request.query);
          addDetail('请求头', request.headers);
          addDetail('请求体', request.body);
          addDetail('响应状态', requestResponseStatus(request) === null ? '状态未知' : 'HTTP ' + requestResponseStatus(request));
          appendRequestHistoryResponse(content, '原始响应', originalResponse, '历史记录中没有保存响应体');
          if (request.ordered_playback_step !== undefined && request.ordered_playback_step !== null) {
            const playbackMode = request.ordered_playback_mode === 'loop' ? '循环播放' : '完成后保持最后一步';
            addDetail('顺序播放进度', '第 ' + request.ordered_playback_step + ' 步 / ' + request.ordered_playback_step_total
              + ' · 本步第 ' + request.ordered_playback_request_in_step + ' 次请求 · ' + playbackMode);
          }
          const copyButton = el('button', '复制请求信息', 'secondary request-log-copy');
          copyButton.type = 'button';
          copyButton.addEventListener('click', async () => {
            const copyText = JSON.stringify({
              method: request.method,
              path: request.path,
              query: request.query,
              headers: request.headers,
              body: request.body
            }, null, 2);
            try {
              await navigator.clipboard.writeText(copyText);
              copyButton.textContent = '已复制';
              setTimeout(() => { copyButton.textContent = '复制请求信息'; }, 1200);
            } catch (error) {
              copyButton.textContent = '复制失败';
            }
          });
          const replayAvailable = requestReplayRouteIndex(request) >= 0;
          const replayButton = el('button', replayAvailable ? '填入试请求' : '无对应接口', 'secondary request-log-replay');
          replayButton.type = 'button';
          replayButton.disabled = !replayAvailable;
          if (!replayAvailable) replayButton.title = '没有相同方法和路径的接口定义';
          replayButton.addEventListener('click', () => replayRequestInTryIt(request));
          content.append(copyButton);
          appendRequestCurlPreview(content, request);
          content.append(replayButton);
          appendRequestRuleCapture(content, request);
          appendRequestHistoryDirectReplay(content, request);
          appendRequestHistoryEditor(content, request);
          record.append(content);
          row.append(record);
          requestLogList.append(row);
        });
      }

      async function loadRequestLog() {
        try {
          const response = await fetch('/_mockdock/request-log');
          const result = await response.json();
          if (!response.ok) throw new Error(result.error || 'HTTP ' + response.status);
          requestLogRows = result.requests || [];
          const availableIds = new Set(requestLogRows.map(request => String(request.id)));
          selectedRequestExportIds.forEach(requestId => {
            if (!availableIds.has(requestId)) selectedRequestExportIds.delete(requestId);
          });
          requestLogStatus.textContent = '最近 ' + requestLogRows.length + ' 条记录 · 自动更新中';
          renderRequestLog();
          if (activeRouteHistoryRefresh) activeRouteHistoryRefresh();
        } catch (error) {
          requestLogStatus.textContent = '读取失败：' + error.message;
        }
      }

      function webhookCaptureEndpointUrl(endpoint) {
        if (endpoint.url) return endpoint.url;
        return endpoint.path ? window.location.origin + endpoint.path : '';
      }

      function renderWebhookCaptureEndpoints() {
        webhookCaptureEndpointsList.replaceChildren();
        if (!webhookCaptureEndpoints.length) {
          webhookCaptureEndpointsList.append(el('div', '还没有临时地址，点击“创建临时地址”开始接收回调。', 'empty'));
          return;
        }
        webhookCaptureEndpoints.forEach(endpoint => {
          const button = el('button', undefined, 'capture-endpoint' + (String(endpoint.id) === selectedWebhookCaptureId ? ' active' : ''));
          button.type = 'button';
          button.append(
            el('strong', endpoint.name || '临时地址 ' + String(endpoint.id).slice(0, 8)),
            el('span', '已收到 ' + (endpoint.request_count || 0) + ' 条请求')
          );
          button.addEventListener('click', async () => {
            selectedWebhookCaptureId = String(endpoint.id);
            selectedWebhookCaptureRequestId = '';
            webhookCaptureRequest = null;
            webhookCaptureDraft = null;
            renderWebhookCaptureEndpoints();
            await loadWebhookCaptureRequests();
          });
          webhookCaptureEndpointsList.append(button);
        });
      }

      function renderWebhookCaptureAddress() {
        const endpoint = webhookCaptureEndpoints.find(item => String(item.id) === selectedWebhookCaptureId);
        webhookCaptureAddressPanel.replaceChildren();
        if (!endpoint) {
          webhookCaptureAddressPanel.append(el('div', '创建一个临时地址后即可接收回调。', 'empty'));
          return;
        }
        const heading = el('h2', '回调接收地址');
        const row = el('div', undefined, 'capture-address-row');
        const url = webhookCaptureEndpointUrl(endpoint);
        const address = el('code', url, 'capture-address');
        const copyButton = el('button', '复制地址', 'secondary');
        copyButton.type = 'button';
        copyButton.addEventListener('click', async () => {
          try {
            await navigator.clipboard.writeText(url);
            copyButton.textContent = '已复制';
            setTimeout(() => { copyButton.textContent = '复制地址'; }, 1200);
          } catch (_) {
            webhookCaptureStatus.textContent = '复制失败，请手动选择地址复制';
          }
        });
        row.append(address, copyButton);
        const helper = el('p', '将此地址配置为第三方平台的回调 URL。也可以用下面的命令发送测试请求；请求会自动显示在此页面。', 'capture-help');
        const command = el('pre', "curl -X POST -H 'Content-Type: application/json' -d '{\"event\":\"test\"}' " + url, 'capture-command');
        webhookCaptureAddressPanel.append(heading, row, helper, command);
      }

      function renderWebhookCaptureRequests(requests) {
        webhookCaptureRequestsList.replaceChildren();
        if (!requests.length) {
          webhookCaptureRequestsList.append(el('div', '尚未收到请求，发送回调后会自动显示。', 'empty'));
          webhookCaptureDetail.replaceChildren(el('div', '选择一条请求查看详情。', 'empty'));
          return;
        }
        if (!requests.some(request => String(request.id) === selectedWebhookCaptureRequestId)) {
          selectedWebhookCaptureRequestId = '';
          webhookCaptureRequest = null;
          webhookCaptureDraft = null;
        }
        requests.forEach(request => {
          const button = el('button', undefined, 'capture-request' + (String(request.id) === selectedWebhookCaptureRequestId ? ' active' : ''));
          button.type = 'button';
          button.append(
            el('strong', request.method || 'GET'),
            el('span', request.path || request.url || '/'),
            el('time', formatTime(request.timestamp || request.received_at || request.created_at))
          );
          button.addEventListener('click', async () => {
            selectedWebhookCaptureRequestId = String(request.id);
            webhookCaptureRequest = null;
            webhookCaptureDraft = null;
            renderWebhookCaptureRequests(requests);
            await loadWebhookCaptureRequest(request.id);
          });
          webhookCaptureRequestsList.append(button);
        });
        if (webhookCaptureRequest && String(webhookCaptureRequest.id) === selectedWebhookCaptureRequestId) {
          renderWebhookCaptureDetail();
        } else if (!selectedWebhookCaptureRequestId) {
          webhookCaptureDetail.replaceChildren(el('div', '选择一条请求查看详情。', 'empty'));
        }
      }

      function captureRequestContent(request) {
        return {
          method: request.method,
          path: request.path,
          url: request.url,
          headers: request.headers || {},
          query: request.query || {},
          body: request.body === undefined ? (request.raw_body === undefined ? null : request.raw_body) : request.body,
          raw_body: request.raw_body
        };
      }

      function renderWebhookCaptureDetail() {
        const request = webhookCaptureRequest;
        webhookCaptureDetail.replaceChildren();
        if (!request) {
          webhookCaptureDetail.append(el('div', '正在读取请求详情…', 'empty'));
          return;
        }
        const head = el('div', undefined, 'capture-detail-head');
        head.append(el('strong', (request.method || 'GET') + ' ' + (request.path || request.url || '/')));
        const copyRequest = el('button', '复制请求内容');
        copyRequest.type = 'button';
        copyRequest.addEventListener('click', async () => {
          try {
            await navigator.clipboard.writeText(JSON.stringify(captureRequestContent(request), null, 2));
            copyRequest.textContent = '已复制';
            setTimeout(() => { copyRequest.textContent = '复制请求内容'; }, 1200);
          } catch (_) {
            webhookCaptureStatus.textContent = '复制失败，请检查浏览器剪贴板权限';
          }
        });
        const draftButton = el('button', webhookCaptureDraft ? '重新生成草稿' : '生成路由草稿');
        draftButton.type = 'button';
        draftButton.addEventListener('click', async () => {
          draftButton.disabled = true;
          try {
            const result = await webhookApi('/_mockdock/webhook/capture/endpoints/' + encodeURIComponent(selectedWebhookCaptureId) + '/requests/' + encodeURIComponent(selectedWebhookCaptureRequestId) + '/draft', { method: 'POST' });
            webhookCaptureDraft = result.draft || result.route || result;
            renderWebhookCaptureDetail();
            webhookCaptureStatus.textContent = '已生成路由草稿，可复制后加入正式路由配置';
          } catch (error) {
            webhookCaptureStatus.textContent = '生成路由草稿失败：' + error.message;
            draftButton.disabled = false;
          }
        });
        head.append(copyRequest, draftButton);
        webhookCaptureDetail.append(head);
        const addSection = (title, value) => {
          const section = el('section', undefined, 'capture-detail-section');
          section.append(el('h3', title), el('pre', pretty(value)));
          webhookCaptureDetail.append(section);
        };
        addSection('时间', formatTime(request.timestamp || request.received_at || request.created_at));
        addSection('请求头', request.headers);
        addSection('查询参数', request.query);
        addSection('正文', request.body === undefined ? request.raw_body : request.body);
        if (webhookCaptureDraft) {
          const draft = el('section', undefined, 'capture-draft');
          const draftHead = el('div', undefined, 'capture-detail-head');
          draftHead.append(el('h3', '路由草稿'));
          const copyDraft = el('button', '复制草稿');
          copyDraft.type = 'button';
          copyDraft.addEventListener('click', async () => {
            try {
              await navigator.clipboard.writeText(JSON.stringify(webhookCaptureDraft, null, 2));
              copyDraft.textContent = '已复制';
              setTimeout(() => { copyDraft.textContent = '复制草稿'; }, 1200);
            } catch (_) {
              webhookCaptureStatus.textContent = '复制失败，请检查浏览器剪贴板权限';
            }
          });
          draftHead.append(copyDraft);
          draft.append(draftHead, el('pre', pretty(webhookCaptureDraft)));
          webhookCaptureDetail.append(draft);
        }
      }

      async function loadWebhookCaptureRequest(requestId) {
        const endpointId = selectedWebhookCaptureId;
        renderWebhookCaptureDetail();
        try {
          const result = await webhookApi('/_mockdock/webhook/capture/endpoints/' + encodeURIComponent(endpointId) + '/requests/' + encodeURIComponent(requestId));
          if (endpointId !== selectedWebhookCaptureId || String(requestId) !== selectedWebhookCaptureRequestId) return;
          webhookCaptureRequest = result.request || result;
          renderWebhookCaptureDetail();
        } catch (error) {
          webhookCaptureDetail.replaceChildren(el('div', '读取请求详情失败：' + error.message, 'empty error'));
        }
      }

      async function loadWebhookCaptureRequests() {
        if (!selectedWebhookCaptureId) {
          renderWebhookCaptureAddress();
          renderWebhookCaptureRequests([]);
          return;
        }
        const endpointId = selectedWebhookCaptureId;
        renderWebhookCaptureAddress();
        try {
          const result = await webhookApi('/_mockdock/webhook/capture/endpoints/' + encodeURIComponent(endpointId) + '/requests');
          if (endpointId !== selectedWebhookCaptureId) return;
          const requests = result.requests || [];
          renderWebhookCaptureRequests(requests);
          if (selectedWebhookCaptureRequestId && !webhookCaptureRequest) {
            await loadWebhookCaptureRequest(selectedWebhookCaptureRequestId);
          }
          const endpoint = webhookCaptureEndpoints.find(item => String(item.id) === selectedWebhookCaptureId);
          if (endpoint) endpoint.request_count = requests.length;
          renderWebhookCaptureEndpoints();
          webhookCaptureStatus.textContent = '已收到 ' + requests.length + ' 条请求 · 自动更新中';
        } catch (error) {
          webhookCaptureStatus.textContent = '读取请求失败：' + error.message;
        }
      }

      async function loadWebhookCaptures() {
        if (webhookCaptureLoadInProgress) return;
        webhookCaptureLoadInProgress = true;
        try {
          const result = await webhookApi('/_mockdock/webhook/capture/endpoints');
          webhookCaptureEndpoints = result.endpoints || [];
          if (!webhookCaptureEndpoints.some(endpoint => String(endpoint.id) === selectedWebhookCaptureId)) {
            selectedWebhookCaptureId = webhookCaptureEndpoints.length ? String(webhookCaptureEndpoints[0].id) : '';
            selectedWebhookCaptureRequestId = '';
            webhookCaptureRequest = null;
            webhookCaptureDraft = null;
          }
          renderWebhookCaptureEndpoints();
          await loadWebhookCaptureRequests();
        } catch (error) {
          webhookCaptureStatus.textContent = '读取临时地址失败：' + error.message;
          webhookCaptureEndpointsList.replaceChildren(el('div', '读取失败：' + error.message, 'empty error'));
        } finally {
          webhookCaptureLoadInProgress = false;
        }
      }

      document.querySelector('#create-webhook-capture').addEventListener('click', async event => {
        const button = event.currentTarget;
        button.disabled = true;
        try {
          const result = await webhookApi('/_mockdock/webhook/capture/endpoints', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({})
          });
          const endpoint = result.endpoint || result;
          webhookCaptureEndpoints = [endpoint, ...webhookCaptureEndpoints.filter(item => String(item.id) !== String(endpoint.id))];
          selectedWebhookCaptureId = String(endpoint.id);
          selectedWebhookCaptureRequestId = '';
          webhookCaptureRequest = null;
          webhookCaptureDraft = null;
          renderWebhookCaptureEndpoints();
          await loadWebhookCaptureRequests();
          webhookCaptureStatus.textContent = '临时地址已创建，请复制地址并配置到回调平台';
        } catch (error) {
          webhookCaptureStatus.textContent = '创建失败：' + error.message;
        } finally {
          button.disabled = false;
        }
      });

      requestLogStatusFilter.addEventListener('change', () => {
        selectedRequestStatus = requestLogStatusFilter.value;
        renderRequestLog();
      });

      requestLogCompareButton.addEventListener('click', compareSelectedRequestLogs);
      requestLogCompareBackButton.addEventListener('click', () => {
        hideRequestLogComparison();
        renderRequestLog();
      });
      requestLogCompareClearButton.addEventListener('click', () => {
        clearRequestLogComparison();
        updateRequestLogCompareControls();
        renderRequestLog();
      });

      requestLogExportSelectAllButton.addEventListener('click', () => {
        selectVisibleRequestLogsForExport(visibleRequestLogRows());
      });
      requestLogExportClearButton.addEventListener('click', clearRequestLogExportSelection);
      requestLogExportButton.addEventListener('click', exportSelectedRequestLogs);

      document.querySelector('#clear-request-log').addEventListener('click', async event => {
        const button = event.currentTarget;
        button.disabled = true;
        try {
          const response = await fetch('/_mockdock/request-log', { method: 'DELETE' });
          const result = await response.json();
          if (!response.ok) throw new Error(result.error || 'HTTP ' + response.status);
          requestLogRows = [];
          selectedRequestRoute = '';
          selectedRequestExportIds.clear();
          requestLogExportNotice = '';
          requestLogExportNoticeIsError = false;
          requestLogStatus.textContent = '记录已清空';
          renderRequestLog();
          if (activeRouteHistoryRefresh) activeRouteHistoryRefresh();
        } catch (error) {
          requestLogStatus.textContent = '清空失败：' + error.message;
        } finally {
          button.disabled = false;
        }
      });

      function workbuddyModelId(model) {
        if (typeof model === 'string') return model;
        if (!model || typeof model !== 'object') return '';
        return String(model.id || model.value || model.name || model.model || '');
      }

      function workbuddyModelOptions(models) {
        if (Array.isArray(models)) return models;
        if (models && typeof models === 'object') {
          return Object.entries(models).map(([id, model]) =>
            model && typeof model === 'object' ? { id, ...model } : { id, description: String(model || '') }
          );
        }
        return [];
      }

      function workbuddyScenarioLabel(scenario) {
        return ({
          success: '正常响应',
          rate_limit: '速率限制（429）',
          timeout: '超时降级'
        })[scenario] || scenario;
      }

      function workbuddySetStatus(message, failed = false) {
        workbuddyStatus.textContent = message;
        workbuddyStatus.className = 'workbuddy-status' + (failed ? ' error' : '');
      }

      async function workbuddyApi(path, options) {
        const response = await fetch(path, options || {});
        let result = {};
        try { result = await response.json(); } catch (_) {}
        if (!response.ok) throw new Error(result.error || result.message || ('HTTP ' + response.status));
        return result;
      }

      function renderWorkbuddySettings() {
        if (!workbuddyState) return;
        const models = workbuddyModelOptions(workbuddyState.models);
        workbuddyModelSelect.replaceChildren();
        models.forEach(model => {
          const id = workbuddyModelId(model);
          if (!id) return;
          const description = model && typeof model === 'object' && model.description ? ' · ' + model.description : '';
          const option = el('option', id + description);
          option.value = id;
          workbuddyModelSelect.append(option);
        });
        workbuddyModelSelect.value = String(workbuddyState.selected_model || '');

        const scenarios = Array.isArray(workbuddyState.scenarios)
          ? workbuddyState.scenarios
          : Object.keys(workbuddyState.scenarios || {});
        workbuddyScenarioSelect.replaceChildren();
        scenarios.forEach(item => {
          const value = typeof item === 'string' ? item : String(item.value || item.id || item.scenario || '');
          if (!value) return;
          const option = el('option', workbuddyScenarioLabel(value));
          option.value = value;
          workbuddyScenarioSelect.append(option);
        });
        workbuddyScenarioSelect.value = String(workbuddyState.scenario || '');
        workbuddyCurrent.textContent = '当前模型：' + (workbuddyState.selected_model || '未选择') + ' · 当前场景：' + workbuddyScenarioLabel(workbuddyState.scenario || '');
        renderWorkbuddyModels();
      }

      function renderWorkbuddyModels() {
        const models = workbuddyModelOptions(workbuddyState && workbuddyState.models);
        const advertised = new Map(workbuddyModelCatalog.map(model => [workbuddyModelId(model), model]));
        workbuddyModelsContainer.replaceChildren();
        if (!models.length) {
          workbuddyModelsContainer.append(el('div', '没有可用的本地模型。', 'empty'));
          return;
        }
        models.forEach(model => {
          const id = workbuddyModelId(model);
          if (!id) return;
          const listed = advertised.get(id) || {};
          const capabilities = listed.capabilities && typeof listed.capabilities === 'object' ? listed.capabilities : {};
          const card = el('div', undefined, 'workbuddy-model');
          const head = el('div', undefined, 'workbuddy-model-head');
          head.append(el('strong', id));
          if (id === workbuddyState.selected_model) head.append(el('span', '当前选择', 'workbuddy-model-current'));
          card.append(head);
          const description = model && typeof model === 'object' && model.description
            ? model.description
            : (listed.description || 'Mockdock 提供的本地 WorkBuddy 模型别名。');
          card.append(el('p', description));
          const owner = (model && typeof model === 'object' && model.owned_by) || listed.owned_by || '未声明';
          const chatCapability = capabilities.chat_completions === true
            ? '支持'
            : (capabilities.chat_completions === false ? '不支持' : '未声明');
          card.append(el('div', '所有者：' + owner + ' · Chat Completions：' + chatCapability, 'workbuddy-capability'));
          workbuddyModelsContainer.append(card);
        });
      }

      function formatWorkbuddyJson(value) {
        if (value === undefined) return '（无数据）';
        try { return JSON.stringify(value, null, 2); } catch (_) { return String(value); }
      }

      function renderWorkbuddyReplays() {
        workbuddyReplaysContainer.replaceChildren();
        if (!workbuddyReplays.length) {
          workbuddyReplaysContainer.append(el('div', '暂无请求回放。调用 /v1/chat/completions 后，记录会显示在这里。', 'empty'));
          return;
        }
        [...workbuddyReplays].reverse().forEach(replay => {
          const record = el('details', undefined, 'workbuddy-replay');
          const summary = el('summary');
          const method = String(replay.method || 'POST').toUpperCase();
          const path = replay.path || replay.url || '/v1/chat/completions';
          summary.append(el('time', formatTime(replay.timestamp), 'workbuddy-replay-meta'));
          summary.append(el('strong', method, 'method'));
          summary.append(el('span', path, 'workbuddy-replay-path'));
          const status = Number(replay.status);
          const statusNode = el('span', Number.isFinite(status) ? 'HTTP ' + status : '状态未知', 'workbuddy-replay-status' + (status >= 400 ? ' failed' : ''));
          summary.append(statusNode);
          summary.append(el('span', '模型：' + (replay.model || '未知') + ' · 场景：' + workbuddyScenarioLabel(replay.scenario || '未知'), 'workbuddy-replay-meta'));
          record.append(summary);
          const content = el('div', undefined, 'workbuddy-replay-content');
          const requestSection = el('section');
          requestSection.append(el('h3', '请求内容'));
          requestSection.append(el('pre', formatWorkbuddyJson(replay.body)));
          const responseSection = el('section');
          responseSection.append(el('h3', '响应结果'));
          responseSection.append(el('pre', formatWorkbuddyJson(replay.response === undefined ? replay.result : replay.response)));
          content.append(requestSection, responseSection);
          record.append(content);
          workbuddyReplaysContainer.append(record);
        });
      }

      async function loadWorkbuddy() {
        if (workbuddyLoadInProgress) return;
        workbuddyLoadInProgress = true;
        reloadWorkbuddyButton.disabled = true;
        workbuddySetStatus('正在读取模型、设置和回放…');
        try {
          const [state, modelResponse, replayResponse] = await Promise.all([
            workbuddyApi('/_mockdock/workbuddy'),
            workbuddyApi('/v1/models'),
            workbuddyApi('/_mockdock/workbuddy/replays')
          ]);
          workbuddyState = state;
          workbuddyModelCatalog = Array.isArray(modelResponse.data) ? modelResponse.data : [];
          workbuddyReplays = Array.isArray(replayResponse.replays) ? replayResponse.replays : [];
          renderWorkbuddySettings();
          renderWorkbuddyReplays();
          workbuddySetStatus('已读取 ' + workbuddyModelOptions(state.models).length + ' 个模型别名和 ' + workbuddyReplays.length + ' 条回放。');
        } catch (error) {
          workbuddySetStatus('读取失败：' + error.message, true);
          workbuddyModelsContainer.replaceChildren(el('div', '读取失败：' + error.message, 'empty error'));
          workbuddyReplaysContainer.replaceChildren(el('div', '读取失败：' + error.message, 'empty error'));
        } finally {
          workbuddyLoadInProgress = false;
          reloadWorkbuddyButton.disabled = false;
        }
      }

      async function saveWorkbuddySettings() {
        saveWorkbuddySettingsButton.disabled = true;
        workbuddySetStatus('正在保存设置…');
        try {
          workbuddyState = await workbuddyApi('/_mockdock/workbuddy', {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ model: workbuddyModelSelect.value, scenario: workbuddyScenarioSelect.value })
          });
          renderWorkbuddySettings();
          workbuddySetStatus('模型和模拟场景已保存。');
        } catch (error) {
          workbuddySetStatus('保存失败：' + error.message, true);
        } finally {
          saveWorkbuddySettingsButton.disabled = false;
        }
      }

      async function exportWorkbuddyReplays() {
        exportWorkbuddyReplaysButton.disabled = true;
        workbuddySetStatus('正在导出回放 JSON…');
        try {
          const exported = await workbuddyApi('/_mockdock/workbuddy/replays/export');
          const blob = new Blob([JSON.stringify(exported, null, 2)], { type: 'application/json;charset=utf-8' });
          const downloadUrl = URL.createObjectURL(blob);
          const link = el('a');
          link.href = downloadUrl;
          link.download = 'workbuddy-replays.json';
          document.body.append(link);
          link.click();
          link.remove();
          setTimeout(() => URL.revokeObjectURL(downloadUrl), 0);
          workbuddySetStatus('已导出 JSON 回放文件。');
        } catch (error) {
          workbuddySetStatus('导出失败：' + error.message, true);
        } finally {
          exportWorkbuddyReplaysButton.disabled = false;
        }
      }

      reloadWorkbuddyButton.addEventListener('click', loadWorkbuddy);
      saveWorkbuddySettingsButton.addEventListener('click', saveWorkbuddySettings);
      exportWorkbuddyReplaysButton.addEventListener('click', exportWorkbuddyReplays);
      workbuddyModelSelect.addEventListener('change', () => {
        if (workbuddyState) workbuddySetStatus('模型选择尚未保存。');
      });
      workbuddyScenarioSelect.addEventListener('change', () => {
        if (workbuddyState) workbuddySetStatus('场景选择尚未保存。');
      });

      async function acceptanceCasesApi(path, options) {
        const response = await fetch(path, options || {});
        let result = {};
        try { result = await response.json(); } catch (_) {}
        if (!response.ok) throw new Error(result.error || ('HTTP ' + response.status));
        return result;
      }

      function setAcceptanceCasesStatus(message, failed = false) {
        acceptanceCasesStatus.textContent = message;
        acceptanceCasesStatus.className = 'acceptance-status' + (failed ? ' error' : '');
      }

      function acceptanceCasesNeedSave() {
        if (acceptanceCasesSavedJson === null) return true;
        try {
          return JSON.stringify(JSON.parse(acceptanceCasesJson.value)) !== acceptanceCasesSavedJson;
        } catch (_) {
          return true;
        }
      }

      function formatAcceptanceValue(value) {
        if (value === undefined) return '（缺失）';
        try {
          return JSON.stringify(value, null, 2);
        } catch (_) {
          return String(value);
        }
      }

      function renderAcceptanceResults(results) {
        acceptanceCasesResults.replaceChildren();
        if (!results.length) {
          acceptanceCasesResults.append(el('div', '没有可运行的验收用例。', 'acceptance-empty'));
          return;
        }
        results.forEach((item, index) => {
          const passed = item.passed === true;
          const actual = item.actual || {};
          const request = item.request || {};
          const card = el('article', undefined, 'acceptance-result');
          const heading = el('div', undefined, 'acceptance-result-head');
          heading.append(el('strong', item.name || '用例 ' + (index + 1)));
          heading.append(el('span', passed ? '通过' : '失败', 'acceptance-result-badge' + (passed ? '' : ' failed')));
          heading.append(el('span', actual.status === null || actual.status === undefined ? 'HTTP 状态码未知' : 'HTTP ' + actual.status, 'acceptance-result-meta'));
          card.append(heading);

          const content = el('div', undefined, 'acceptance-result-content');
          const requestPanel = el('div');
          requestPanel.append(el('p', '实际请求', 'acceptance-result-label'));
          requestPanel.append(el('pre', formatAcceptanceValue(request)));
          const responsePanel = el('div');
          responsePanel.append(el('p', '实际响应体', 'acceptance-result-label'));
          responsePanel.append(el('pre', formatAcceptanceValue(actual.body)));
          content.append(requestPanel, responsePanel);
          card.append(content);

          const differences = Array.isArray(item.differences) ? item.differences : [];
          const differenceSection = el('section', undefined, 'acceptance-differences');
          differenceSection.append(el('h2', '字段差异'));
          if (!differences.length) {
            differenceSection.append(el('div', '没有字段差异。', 'acceptance-empty'));
          } else {
            differences.forEach(difference => {
              const row = el('div', undefined, 'acceptance-difference');
              row.append(el('div', difference.path || '未知字段', 'acceptance-difference-path'));
              const expected = el('div');
              expected.append(el('p', '预期值', 'acceptance-result-label'));
              expected.append(el('pre', formatAcceptanceValue(difference.expected)));
              const received = el('div');
              received.append(el('p', '实际值', 'acceptance-result-label'));
              received.append(el('pre', formatAcceptanceValue(difference.actual)));
              row.append(expected, received);
              differenceSection.append(row);
            });
          }
          card.append(differenceSection);
          acceptanceCasesResults.append(card);
        });
      }

      async function loadAcceptanceCases() {
        if (acceptanceCasesLoadInProgress) return;
        acceptanceCasesLoadInProgress = true;
        reloadAcceptanceCasesButton.disabled = true;
        setAcceptanceCasesStatus('正在读取验收用例…');
        try {
          const result = await acceptanceCasesApi('/_mockdock/acceptance-cases');
          if (!Array.isArray(result.cases)) throw new Error('服务返回的验收用例不是数组');
          acceptanceCasesJson.value = JSON.stringify(result.cases, null, 2);
          acceptanceCasesSavedJson = JSON.stringify(result.cases);
          acceptanceCasesLoaded = true;
          acceptanceCasesResults.replaceChildren(el('div', '运行验收用例后，结果会显示在这里。', 'acceptance-empty'));
          setAcceptanceCasesStatus('已读取 ' + result.cases.length + ' 条验收用例。');
        } catch (error) {
          setAcceptanceCasesStatus('读取失败：' + error.message, true);
        } finally {
          acceptanceCasesLoadInProgress = false;
          reloadAcceptanceCasesButton.disabled = false;
        }
      }

      acceptanceCasesJson.addEventListener('input', () => {
        if (acceptanceCasesLoaded && acceptanceCasesNeedSave()) {
          setAcceptanceCasesStatus('编辑内容尚未保存，运行前请先保存。');
        } else if (acceptanceCasesLoaded) {
          setAcceptanceCasesStatus('');
        }
      });

      function showPage(page) {
        routesPage.hidden = page !== 'routes';
        statePage.hidden = page !== 'state';
        collectionsPage.hidden = page !== 'collections';
        acceptancePage.hidden = page !== 'acceptance';
        sequenceView.hidden = page !== 'sequences';
        comparisonPage.hidden = page !== 'comparison';
        openapiImportPage.hidden = page !== 'openapi-import';
        importPage.hidden = page !== 'import';
        curlImportPage.hidden = page !== 'curl-import';
        playgroundPage.hidden = page !== 'playground';
        requestLogPage.hidden = page !== 'request-log';
        webhookCapturePage.hidden = page !== 'webhook-capture';
        workbuddyPage.hidden = page !== 'workbuddy';
        stateTab.classList.toggle('active', page === 'state');
        collectionsTab.classList.toggle('active', page === 'collections');
        acceptanceTab.classList.toggle('active', page === 'acceptance');
        routesTab.classList.toggle('active', page === 'routes');
        sequencesTab.classList.toggle('active', page === 'sequences');
        comparisonTab.classList.toggle('active', page === 'comparison');
        openapiImportTab.classList.toggle('active', page === 'openapi-import');
        importTab.classList.toggle('active', page === 'import');
        curlImportTab.classList.toggle('active', page === 'curl-import');
        playgroundTab.classList.toggle('active', page === 'playground');
        requestLogTab.classList.toggle('active', page === 'request-log');
        webhookCaptureTab.classList.toggle('active', page === 'webhook-capture');
        workbuddyTab.classList.toggle('active', page === 'workbuddy');
      }

      routesTab.addEventListener('click', () => showPage('routes'));
      workbuddyTab.addEventListener('click', async () => {
        showPage('workbuddy');
        await loadWorkbuddy();
      });
      acceptanceTab.addEventListener('click', async () => {
        showPage('acceptance');
        if (!acceptanceCasesLoaded) await loadAcceptanceCases();
      });
      reloadAcceptanceCasesButton.addEventListener('click', loadAcceptanceCases);
      saveAcceptanceCasesButton.addEventListener('click', async event => {
        const button = event.currentTarget;
        button.disabled = true;
        setAcceptanceCasesStatus('正在保存验收用例…');
        try {
          const cases = JSON.parse(acceptanceCasesJson.value || '[]');
          if (!Array.isArray(cases)) throw new Error('验收用例必须是 JSON 数组');
          const result = await acceptanceCasesApi('/_mockdock/acceptance-cases', {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ cases })
          });
          const savedCases = Array.isArray(result.cases) ? result.cases : cases;
          acceptanceCasesJson.value = JSON.stringify(savedCases, null, 2);
          acceptanceCasesSavedJson = JSON.stringify(savedCases);
          acceptanceCasesLoaded = true;
          acceptanceCasesResults.replaceChildren(el('div', '用例已保存；运行后结果会显示在这里。', 'acceptance-empty'));
          setAcceptanceCasesStatus('已保存 ' + savedCases.length + ' 条验收用例。');
        } catch (error) {
          setAcceptanceCasesStatus('保存失败：' + error.message, true);
        } finally {
          button.disabled = false;
        }
      });
      runAcceptanceCasesButton.addEventListener('click', async event => {
        const button = event.currentTarget;
        if (acceptanceCasesNeedSave()) {
          setAcceptanceCasesStatus('请先保存编辑后的用例，再运行。');
          return;
        }
        button.disabled = true;
        acceptanceCasesResults.replaceChildren(el('div', '正在运行验收用例…', 'acceptance-empty'));
        setAcceptanceCasesStatus('正在运行已保存的验收用例…');
        try {
          const report = await acceptanceCasesApi('/_mockdock/acceptance-cases/run', { method: 'POST' });
          const results = Array.isArray(report.results) ? report.results : [];
          renderAcceptanceResults(results);
          const passed = results.filter(item => item.passed === true).length;
          const failed = results.length - passed;
          if (!results.length) {
            setAcceptanceCasesStatus('运行完成：没有保存的验收用例。');
          } else if (failed) {
            setAcceptanceCasesStatus('运行完成：' + passed + ' 条通过，' + failed + ' 条失败。', true);
          } else {
            setAcceptanceCasesStatus('运行完成：' + passed + ' 条用例全部通过。');
          }
        } catch (error) {
          acceptanceCasesResults.replaceChildren(el('div', '运行失败：' + error.message, 'acceptance-empty'));
          setAcceptanceCasesStatus('运行失败：' + error.message, true);
        } finally {
          button.disabled = false;
        }
      });
      collectionsTab.addEventListener('click', async () => {
        showPage('collections');
        await loadStatefulCollections();
      });
      document.querySelector('#reload-collections').addEventListener('click', loadStatefulCollections);
      stateTab.addEventListener('click', async () => {
        showPage('state');
        await loadProjectState();
      });
      requestLogTab.addEventListener('click', async () => {
        showPage('request-log');
        await loadRequestLog();
      });
      webhookCaptureTab.addEventListener('click', async () => {
        showPage('webhook-capture');
        await loadWebhookCaptures();
      });
      setInterval(() => {
        if (!requestLogPage.hidden || !routesPage.hidden) loadRequestLog();
      }, 1500);
      setInterval(() => {
        if (!webhookCapturePage.hidden) loadWebhookCaptures();
      }, 1500);
      comparisonTab.addEventListener('click', () => showPage('comparison'));
      openapiImportTab.addEventListener('click', () => showPage('openapi-import'));
      sequencesTab.addEventListener('click', async () => {
        showPage('sequences');
        sequenceStatus.textContent = '';
        sequenceStatus.className = 'hint';
        try {
          await loadSavedSequences();
        } catch (error) {
          sequenceStatus.textContent = '无法读取已保存流程：' + error.message;
          sequenceStatus.className = 'error';
        }
      });
      importTab.addEventListener('click', () => showPage('import'));
      curlImportTab.addEventListener('click', () => showPage('curl-import'));
      playgroundTab.addEventListener('click', async () => {
        showPage('playground');
        await Promise.all([loadPlaygroundConfig(), refreshPlaygroundEvents()]);
      });

      const changeStatusLabels = { added: '新增', removed: '删除', changed: '变更' };
      const changeKindLabels = { operation: '接口', parameter: '参数', request_body: '请求体', response: '响应' };

      function visibleContractChanges() {
        const query = comparisonQuery.value.trim().toLocaleLowerCase();
        return contractChanges.filter(change => {
          if (comparisonType.value && change.status !== comparisonType.value) return false;
          if (comparisonKind.value && change.kind !== comparisonKind.value) return false;
          const haystack = [change.method, change.path, change.field, change.summary].join(' ').toLocaleLowerCase();
          return !query || haystack.includes(query);
        });
      }

      function setComparisonReady(ready) {
        comparisonQuery.disabled = !ready;
        comparisonType.disabled = !ready;
        comparisonKind.disabled = !ready;
        downloadDiffButton.disabled = !ready;
      }

      function renderContractChanges() {
        const changes = visibleContractChanges();
        comparisonSummary.textContent = contractChanges.length
          ? '共发现 ' + contractChanges.length + ' 项变化，当前显示 ' + changes.length + ' 项。'
          : '';
        comparisonChanges.replaceChildren();
        if (!contractChanges.length) {
          comparisonChanges.append(el('div', '两个版本没有发现接口契约变化。', 'diff-empty'));
          return;
        }
        if (!changes.length) {
          comparisonChanges.append(el('div', '没有符合当前筛选条件的变化。', 'diff-empty'));
          return;
        }
        changes.forEach(change => {
          const card = el('article', undefined, 'diff-change');
          const heading = el('div', undefined, 'diff-change-head');
          heading.append(el('strong', change.method + ' ' + change.path));
          heading.append(el('span', changeStatusLabels[change.status] || change.status, 'diff-badge ' + change.status));
          heading.append(el('span', changeKindLabels[change.kind] || change.kind, 'diff-badge'));
          card.append(heading, el('p', change.summary + ' · ' + change.field));
          const before = el('details');
          before.append(el('summary', '较早版本定义'));
          before.append(el('pre', pretty(change.before)));
          const after = el('details');
          after.append(el('summary', '较新版本定义'));
          after.append(el('pre', pretty(change.after)));
          card.append(before, after);

          const routeIndex = routes.findIndex(route => !route.isHar &&
            route.method.toUpperCase() === change.method && route.path === change.path);
          const jump = el('button', '查看接口详情');
          jump.type = 'button';
          if (routeIndex < 0) {
            jump.title = '当前模拟服务未加载此接口';
            jump.addEventListener('click', () => {
              comparisonStatus.textContent = '当前模拟服务未加载 ' + change.method + ' ' + change.path + '，无法跳转；请用包含该接口的 OpenAPI 文档启动服务后查看详情。';
              comparisonStatus.className = 'diff-status';
            });
          } else {
            jump.addEventListener('click', () => {
              showPage('routes');
              showRoute(routeIndex);
              detail.scrollIntoView({ behavior: 'smooth', block: 'start' });
            });
          }
          card.append(jump);
          comparisonChanges.append(card);
        });
      }

      [comparisonQuery, comparisonType, comparisonKind].forEach(control => {
        control.addEventListener(control === comparisonQuery ? 'input' : 'change', renderContractChanges);
      });

      [comparisonBefore, comparisonAfter].forEach(input => input.addEventListener('change', () => {
        contractChanges = [];
        setComparisonReady(false);
        comparisonSummary.textContent = '';
        comparisonChanges.replaceChildren(el('div', '重新选择文件后，请再次开始对比。', 'diff-empty'));
        comparisonStatus.textContent = '文件已更改，请重新开始对比。';
        comparisonStatus.className = 'diff-status';
      }));

      comparisonButton.addEventListener('click', async () => {
        const beforeFile = comparisonBefore.files[0];
        const afterFile = comparisonAfter.files[0];
        if (!beforeFile || !afterFile) {
          comparisonStatus.textContent = '请先选择较早版本和较新版本文件。';
          comparisonStatus.className = 'diff-status error';
          return;
        }
        comparisonButton.disabled = true;
        setComparisonReady(false);
        comparisonStatus.textContent = '正在读取并比较 OpenAPI 文档…';
        comparisonStatus.className = 'diff-status';
        comparisonChanges.replaceChildren();
        try {
          const [before, after] = await Promise.all([beforeFile.text(), afterFile.text()]);
          const response = await fetch('/_mockdock/openapi-diff', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ before, after })
          });
          let result = {};
          try { result = await response.json(); } catch (_) {}
          if (!response.ok) throw new Error(result.error || ('HTTP ' + response.status));
          contractChanges = Array.isArray(result.changes) ? result.changes : [];
          comparedFileNames = { before: beforeFile.name, after: afterFile.name };
          comparisonQuery.value = '';
          comparisonType.value = '';
          comparisonKind.value = '';
          setComparisonReady(true);
          renderContractChanges();
          comparisonStatus.textContent = contractChanges.length
            ? '对比完成：' + beforeFile.name + ' → ' + afterFile.name
            : '对比完成，两个版本没有发现接口契约变化。';
        } catch (error) {
          contractChanges = [];
          renderContractChanges();
          comparisonStatus.textContent = '对比失败：' + error.message;
          comparisonStatus.className = 'diff-status error';
        } finally {
          comparisonButton.disabled = false;
        }
      });

      downloadDiffButton.addEventListener('click', () => {
        const changes = visibleContractChanges();
        const report = {
          title: 'OpenAPI 版本差异报告',
          generated_at: new Date().toISOString(),
          before_file: comparedFileNames.before,
          after_file: comparedFileNames.after,
          filters_applied: {
            query: comparisonQuery.value.trim(),
            status: comparisonType.value || null,
            kind: comparisonKind.value || null
          },
          total_changes: contractChanges.length,
          matching_changes: changes.length,
          export_scope: 'filtered_changes',
          changes
        };
        const blob = new Blob([JSON.stringify(report, null, 2)], { type: 'application/json;charset=utf-8' });
        const url = URL.createObjectURL(blob);
        const link = el('a');
        link.href = url;
        link.download = 'openapi-diff-report.json';
        document.body.append(link);
        link.click();
        link.remove();
        setTimeout(() => URL.revokeObjectURL(url), 0);
      });

      function updateImportControls() {
        const selected = harEntries.querySelectorAll('input[type="checkbox"]:checked').length;
        harSaveButton.disabled = !harDocument || selected === 0;
        harSelectAll.disabled = !harDocument || !harPreviewRows.some(entry => entry.selectable);
      }

      function queryText(query) {
        if (!query || !Object.keys(query).length) return '无';
        return Object.entries(query).map(([key, values]) => {
          const list = Array.isArray(values) ? values : [values];
          return key + '=' + list.join(',');
        }).join('&');
      }

      function renderHarRows(entries) {
        harEntries.replaceChildren();
        if (!entries.length) {
          harEntries.append(el('tr', undefined));
          harEntries.firstChild.append(el('td', 'HAR 中没有可识别的 HTTP 请求。', 'empty'));
          harEntries.firstChild.firstChild.colSpan = 8;
          harSelectAll.checked = false;
          updateImportControls();
          return;
        }
        entries.forEach(entry => {
          const row = el('tr', undefined, 'har-row');
          const selectionCell = el('td');
          const checkbox = document.createElement('input');
          checkbox.type = 'checkbox';
          checkbox.dataset.index = String(entry.index);
          checkbox.disabled = !entry.selectable;
          checkbox.checked = Boolean(entry.selectable);
          checkbox.setAttribute('aria-label', '选择 ' + entry.method + ' ' + entry.path);
          checkbox.addEventListener('change', () => {
            const eligible = harEntries.querySelectorAll('input[type="checkbox"]:not(:disabled)');
            const checked = harEntries.querySelectorAll('input[type="checkbox"]:not(:disabled):checked');
            harSelectAll.checked = eligible.length > 0 && checked.length === eligible.length;
            updateImportControls();
          });
          selectionCell.append(checkbox);
          row.append(selectionCell);
          row.append(el('td', entry.method || '—', 'har-method'));
          row.append(el('td', entry.path || '—', 'har-path'));
          row.append(el('td', queryText(entry.query), 'har-query'));
          row.append(el('td', entry.status == null ? '—' : String(entry.status)));
          row.append(el('td', entry.content_type || '未记录', 'har-query'));
          row.append(el('td', undefined));
          const previewText = entry.has_response_body
            ? (entry.response_preview || (entry.response_body === '' ? '(空响应体)' : '响应体无法预览'))
            : 'HAR 未包含响应正文';
          const preview = el('pre', previewText, 'har-preview');
          row.lastChild.append(preview);
          row.append(el('td', entry.selectable ? '可导入' : (entry.reason || '不可导入'), entry.selectable ? 'har-ok' : 'har-reason'));
          harEntries.append(row);
        });
        harSelectAll.checked = entries.some(entry => entry.selectable) && entries.filter(entry => entry.selectable).every(entry => {
          const checkbox = harEntries.querySelector('input[data-index="' + entry.index + '"]');
          return checkbox && checkbox.checked;
        });
        updateImportControls();
      }

      async function selectHarFile(file) {
        const selectionGeneration = ++harSelectionGeneration;
        chosenHarFile = file;
        harDocument = null;
        harPreviewRows = [];
        harResult.replaceChildren();
        harText = '';
        harFileName.textContent = file ? file.name : '尚未选择文件';
        harPreviewButton.disabled = true;
        harSelectAll.checked = false;
        harSelectAll.disabled = true;
        harSaveButton.disabled = true;
        harEntries.replaceChildren();
        harEntries.append(el('tr', undefined));
        harEntries.firstChild.append(el('td', file ? '点击“读取并预览”分析 HAR 记录。' : '读取 HAR 后显示接口记录。', 'empty'));
        harEntries.firstChild.firstChild.colSpan = 8;
        harStatus.textContent = file ? '正在读取 HAR 文件…' : '选择 HAR 文件后即可预览。';
        harStatus.className = '';
        if (file) {
          try {
            const contents = await file.text();
            if (selectionGeneration !== harSelectionGeneration || chosenHarFile !== file) return;
            harText = contents;
            harPreviewButton.disabled = false;
            harStatus.textContent = '文件已就绪。';
          } catch (error) {
            if (selectionGeneration !== harSelectionGeneration || chosenHarFile !== file) return;
            harStatus.textContent = '无法读取 HAR 文件：' + error.message;
            harStatus.className = 'error';
          }
        }
      }

      harFile.addEventListener('change', () => selectHarFile(harFile.files[0]));
      harDropzone.addEventListener('dragover', event => {
        event.preventDefault();
        harDropzone.classList.add('dragging');
      });
      harDropzone.addEventListener('dragleave', event => {
        if (!harDropzone.contains(event.relatedTarget)) harDropzone.classList.remove('dragging');
      });
      harDropzone.addEventListener('drop', event => {
        event.preventDefault();
        harDropzone.classList.remove('dragging');
        const file = Array.from(event.dataTransfer.files).find(item => /\.har$|\.json$/i.test(item.name) || item.type === 'application/json');
        if (file) {
          harFile.files = event.dataTransfer.files;
          selectHarFile(file);
        } else {
          harStatus.textContent = '请选择 .har 或 JSON 文件。';
          harStatus.className = 'error';
        }
      });

      harPreviewButton.addEventListener('click', async () => {
        const selectionGeneration = harSelectionGeneration;
        harPreviewButton.disabled = true;
        harStatus.textContent = '正在读取 HAR…';
        harStatus.className = '';
        try {
          harDocument = JSON.parse(harText);
          const response = await fetch('/_mockdock/har/preview', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ har: harDocument })
          });
          const result = await response.json();
          if (selectionGeneration !== harSelectionGeneration) return;
          if (!response.ok) throw new Error(result.error || 'HTTP ' + response.status);
          harPreviewRows = result.entries || [];
          renderHarRows(harPreviewRows);
          const eligible = harPreviewRows.filter(entry => entry.selectable).length;
          const missing = harPreviewRows.filter(entry => !entry.has_response_body).length;
          harStatus.textContent = '已读取 ' + harPreviewRows.length + ' 条记录，可导入 ' + eligible + ' 条接口，其中 ' + missing + ' 条缺少响应正文。';
        } catch (error) {
          if (selectionGeneration !== harSelectionGeneration) return;
          harDocument = null;
          harPreviewRows = [];
          renderHarRows([]);
          harStatus.textContent = error instanceof SyntaxError ? 'HAR 文件不是有效的 JSON。' : '读取失败：' + error.message;
          harStatus.className = 'error';
        } finally {
          if (selectionGeneration === harSelectionGeneration) {
            harPreviewButton.disabled = !harText;
          }
        }
      });

      harSelectAll.addEventListener('change', () => {
        harEntries.querySelectorAll('input[type="checkbox"]:not(:disabled)').forEach(checkbox => {
          checkbox.checked = harSelectAll.checked;
        });
        updateImportControls();
      });

      harSaveButton.addEventListener('click', async () => {
        const selected = Array.from(harEntries.querySelectorAll('input[type="checkbox"]:checked')).map(checkbox => Number(checkbox.dataset.index));
        if (!selected.length || !harDocument) return;
        harSaveButton.disabled = true;
        harStatus.textContent = '正在生成并保存路由…';
        harStatus.className = '';
        harResult.replaceChildren();
        try {
          const response = await fetch('/_mockdock/har/import', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ har: harDocument, selected })
          });
          const result = await response.json();
          if (!response.ok) throw new Error(result.error || 'HTTP ' + response.status);
          const saved = result.saved_to ? ' 已保存到 ' + result.saved_to + '。' : '';
          const notice = el('p', '已生成 ' + (result.routes || []).length + ' 条路由，并已在当前模拟服务启用。重启 Mockdock 后会自动加载。' + saved, 'notice');
          harResult.replaceChildren(notice);
          harStatus.textContent = '路由已保存并开始回放。';
          try {
            await refreshHarRoutes();
          } catch (error) {
            harStatus.textContent = '路由已保存并开始回放，但接口列表刷新失败：' + error.message;
          }
        } catch (error) {
          harStatus.textContent = '保存失败：' + error.message;
          harStatus.className = 'error';
          harSaveButton.disabled = false;
        }
      });

      async function selectOpenApiFile(file) {
        openapiFilename = file ? file.name : '';
        openapiText = '';
        openapiPreviewRoutes = [];
        openapiRouteEditors = [];
        openapiRouteList.replaceChildren();
        openapiResult.replaceChildren();
        openapiFileName.textContent = file ? file.name : '尚未选择文件';
        openapiPreviewButton.disabled = true;
        openapiSelectAll.checked = false;
        openapiSelectAll.disabled = true;
        openapiSaveButton.disabled = true;
        openapiStatus.textContent = file ? '正在读取文件…' : '选择 OpenAPI 文件后即可预览。';
        openapiStatus.className = '';
        if (!file) return;
        if (!/\.(json|ya?ml)$/i.test(file.name)) {
          openapiStatus.textContent = '文件类型不支持，请选择 .json、.yaml 或 .yml 文件。';
          openapiStatus.className = 'error';
          return;
        }
        try {
          openapiText = await file.text();
          openapiPreviewButton.disabled = false;
          openapiStatus.textContent = '文件已就绪。';
        } catch (error) {
          openapiStatus.textContent = '无法读取 OpenAPI 文件：' + error.message;
          openapiStatus.className = 'error';
        }
      }

      function openApiEditedRoute(editor) {
        const method = editor.method.value.trim().toUpperCase();
        const path = editor.path.value.trim();
        if (!methods.includes(method.toLowerCase())) throw new Error('方法必须是 GET、POST、PUT、PATCH、DELETE、HEAD、OPTIONS 或 TRACE。');
        if (!path.startsWith('/')) throw new Error('路径必须以 / 开头。');
        const route = { ...editor.route, method, path, summary: editor.summary.value.trim() };
        const status = Number(editor.status.value);
        if (!Number.isInteger(status) || status < 100 || status > 599) throw new Error('HTTP 状态码必须是 100 到 599 之间的整数。');
        route.status = status;
        try {
          const parameters = JSON.parse(editor.parameters.value || '[]');
          if (!Array.isArray(parameters)) throw new Error('参数必须是 JSON 数组。');
          route.request_examples = { ...(route.request_examples || {}), parameters };
        } catch (error) {
          throw new Error('参数 JSON 无效：' + error.message);
        }
        const bodyMediaType = (route.request_examples.body_media_type || 'application/json').split(';', 1)[0].trim().toLowerCase();
        const isJsonBody = bodyMediaType === 'application/json' || bodyMediaType.endsWith('+json');
        const bodyText = isJsonBody ? editor.body.value.trim() : editor.body.value;
        if (bodyText) {
          if (isJsonBody) {
            try {
              route.request_examples.body = JSON.parse(bodyText);
            } catch (error) {
              throw new Error('请求体必须是有效的 JSON：' + error.message);
            }
          } else if (bodyMediaType === 'application/x-www-form-urlencoded') {
            const fields = new Map();
            new URLSearchParams(bodyText).forEach((value, name) => {
              const previous = fields.get(name);
              fields.set(name, previous === undefined ? value : [].concat(previous, value));
            });
            route.request_examples.body = Object.fromEntries(fields);
          } else {
            route.request_examples.body = bodyText;
          }
          route.request_examples.body_text = bodyText;
        } else {
          delete route.request_examples.body;
          delete route.request_examples.body_text;
        }
        try {
          route.response_example = JSON.parse(editor.response.value || 'null');
        } catch (error) {
          throw new Error('响应示例必须是有效的 JSON：' + error.message);
        }
        route.request_example = route.request_examples.body === undefined ? {} : route.request_examples.body;
        delete route.pattern;
        return route;
      }

      function updateOpenApiConflicts() {
        const used = new Map();
        const conflictKey = (method, path) => method.toUpperCase() + ' ' +
          (path.replace(/\{[^/{}]+\}/g, '{}').replace(/\/+$/, '') || '/');
        openapiRouteEditors.forEach((editor, index) => {
          const method = editor.method.value.trim().toUpperCase();
          const path = editor.path.value.trim();
          const key = conflictKey(method, path);
          let reason = '';
          const existing = routes.find(route => conflictKey(route.method, route.path) === key);
          if (existing) reason = '当前服务已有相同路由：' + method + ' ' + path;
          else if (used.has(key)) reason = '与第 ' + (used.get(key) + 1) + ' 条导入路由冲突：' + method + ' ' + path;
          else if (method && path) used.set(key, index);
          editor.checkbox.disabled = Boolean(reason);
          if (reason) editor.checkbox.checked = false;
          editor.conflict.textContent = reason;
          editor.card.classList.toggle('conflict', Boolean(reason));
        });
        const eligible = openapiRouteEditors.filter(editor => !editor.checkbox.disabled);
        openapiSelectAll.disabled = eligible.length === 0;
        openapiSelectAll.checked = eligible.length > 0 && eligible.every(editor => editor.checkbox.checked);
        openapiSaveButton.disabled = !openapiRouteEditors.some(editor => editor.checkbox.checked);
      }

      function renderOpenApiRoutes() {
        openapiRouteEditors = [];
        openapiRouteList.replaceChildren();
        openapiPreviewRoutes.forEach((route, index) => {
          const card = el('section', undefined, 'openapi-route');
          const head = el('div', undefined, 'openapi-route-head');
          const checkbox = document.createElement('input');
          checkbox.type = 'checkbox';
          checkbox.checked = true;
          checkbox.setAttribute('aria-label', '选择第 ' + (index + 1) + ' 条接口');
          head.append(checkbox, el('strong', String(route.method || 'GET').toUpperCase()), el('span', route.path || '路径待填写'));
          const fields = el('div', undefined, 'openapi-route-fields');
          const methodInput = el('input');
          methodInput.value = String(route.method || 'GET').toUpperCase();
          const pathInput = el('input');
          pathInput.value = route.path || '/';
          const summaryInput = el('input');
          summaryInput.value = route.summary || '';
          const statusInput = el('input');
          statusInput.type = 'number';
          statusInput.min = '100';
          statusInput.max = '599';
          statusInput.value = String(route.status || 200);
          const requestExamples = route.request_examples || { parameters: [] };
          const parametersInput = el('textarea', undefined, 'openapi-parameters');
          parametersInput.spellcheck = false;
          parametersInput.value = pretty(requestExamples.parameters || []);
          const bodyInput = el('textarea');
          bodyInput.spellcheck = false;
          bodyInput.value = requestExamples.body_text ?? (requestExamples.body === undefined ? '' : pretty(requestExamples.body));
          const responseInput = el('textarea');
          responseInput.spellcheck = false;
          responseInput.value = pretty(route.response_example === undefined ? {} : route.response_example);
          [
            ['方法', methodInput, ''], ['路径', pathInput, ''], ['状态码', statusInput, ''],
            ['摘要', summaryInput, 'wide'], ['参数（JSON 数组）', parametersInput, 'wide'],
            ['请求体（' + (requestExamples.body_media_type || 'application/json') + '）', bodyInput, 'wide'], ['响应示例（JSON）', responseInput, 'wide']
          ].forEach(([labelText, input, className]) => {
            const wrapper = field(labelText, input);
            if (className) wrapper.classList.add(className);
            fields.append(wrapper);
          });
          const conflict = el('p', '', 'openapi-conflict');
          card.append(head, fields, conflict);
          openapiRouteList.append(card);
          const editor = { route, card, checkbox, conflict, method: methodInput, path: pathInput, summary: summaryInput, status: statusInput, parameters: parametersInput, body: bodyInput, response: responseInput };
          openapiRouteEditors.push(editor);
          [methodInput, pathInput, summaryInput, statusInput, parametersInput, bodyInput, responseInput].forEach(input => {
            input.addEventListener('input', () => {
              head.children[1].textContent = methodInput.value.trim().toUpperCase();
              head.children[2].textContent = pathInput.value.trim() || '路径待填写';
              updateOpenApiConflicts();
            });
          });
          checkbox.addEventListener('change', updateOpenApiConflicts);
        });
        openapiSelectAll.disabled = openapiRouteEditors.length === 0;
        openapiSelectAll.checked = openapiRouteEditors.length > 0;
        openapiSaveButton.disabled = openapiRouteEditors.length === 0;
        updateOpenApiConflicts();
      }

      openapiFile.addEventListener('change', () => selectOpenApiFile(openapiFile.files[0]));
      openapiPreviewButton.addEventListener('click', async () => {
        openapiPreviewButton.disabled = true;
        openapiStatus.textContent = '正在解析 OpenAPI 文件…';
        openapiStatus.className = '';
        openapiResult.replaceChildren();
        try {
          const response = await fetch('/_mockdock/openapi/preview', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ spec: openapiText, filename: openapiFilename })
          });
          const result = await response.json();
          if (!response.ok) throw new Error(result.error || 'HTTP ' + response.status);
          openapiPreviewRoutes = result.routes || [];
          renderOpenApiRoutes();
          const conflicts = openapiRouteEditors.filter(editor => editor.checkbox.disabled).length;
          openapiStatus.textContent = '已生成 ' + openapiPreviewRoutes.length + ' 条路由' + (conflicts ? '，其中 ' + conflicts + ' 条与现有路由冲突' : '') + '。可编辑后保存。';
          if (!openapiPreviewRoutes.length) openapiStatus.textContent = '文件中没有可导入的 HTTP 接口。';
        } catch (error) {
          openapiPreviewRoutes = [];
          openapiRouteEditors = [];
          openapiRouteList.replaceChildren();
          openapiStatus.textContent = '解析失败：' + error.message;
          openapiStatus.className = 'error';
        } finally {
          openapiPreviewButton.disabled = !openapiText;
        }
      });

      openapiSelectAll.addEventListener('change', () => {
        openapiRouteEditors.filter(editor => !editor.checkbox.disabled).forEach(editor => { editor.checkbox.checked = openapiSelectAll.checked; });
        updateOpenApiConflicts();
      });

      openapiSaveButton.addEventListener('click', async () => {
        const selected = openapiRouteEditors.filter(editor => editor.checkbox.checked);
        if (!selected.length) return;
        openapiSaveButton.disabled = true;
        openapiStatus.textContent = '正在保存选中的 Mock 路由…';
        openapiStatus.className = '';
        openapiResult.replaceChildren();
        try {
          const importedRoutes = selected.map(openApiEditedRoute);
          const response = await fetch('/_mockdock/openapi/import', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ routes: importedRoutes })
          });
          const result = await response.json();
          if (!response.ok) throw new Error(result.error || 'HTTP ' + response.status);
          const savedRoutes = result.routes || importedRoutes;
          const routeResponse = await fetch('/_mockdock/routes');
          const routeResult = await routeResponse.json();
          if (!routeResponse.ok) throw new Error(routeResult.error || 'HTTP ' + routeResponse.status);
          refreshServiceRoutes(routeResult.routes || []);
          await refreshResponseTemplates();
          const first = savedRoutes[0] || importedRoutes[0];
          const index = routes.findIndex(route => route.method.toUpperCase() === String(first.method).toUpperCase() && route.path === first.path);
          const savedTo = result.saved_to ? ' 配置已保存到 ' + result.saved_to + '。' : '';
          openapiResult.replaceChildren(el('p', '已保存 ' + savedRoutes.length + ' 条路由，可在接口试跑中立即调用。' + savedTo, 'notice'));
          openapiStatus.textContent = '导入完成，路由已加入当前模拟服务。';
          if (index >= 0) {
            showPage('routes');
            showRoute(index);
          }
        } catch (error) {
          openapiStatus.textContent = '保存失败：' + error.message;
          openapiStatus.className = 'error';
          updateOpenApiConflicts();
        }
      });

      function field(labelText, input, hint) {
        const wrap = el('div', undefined, 'field');
        const label = el('label', labelText + (hint ? ' ' + hint : ''));
        if (!input.id) input.id = 'mockdock-field-' + (++fieldCounter);
        label.htmlFor = input.id;
        wrap.append(label, input);
        return wrap;
      }

      function displayValue(value) {
        if (value === undefined || value === null) return '';
        return typeof value === 'object' ? JSON.stringify(value) : String(value);
      }

      async function webhookApi(path, options) {
        const response = await fetch(path, options || {});
        let result = {};
        try { result = await response.json(); } catch (_) {}
        if (!response.ok) throw new Error(result.error || result.message || ('HTTP ' + response.status));
        return result;
      }

      function eventStatus(event) {
        const latest = event.attempts && event.attempts.length ? event.attempts[event.attempts.length - 1] : event;
        return { latest, failed: latest.status === 'failed' || latest.ok === false };
      }

      function formatTime(value) {
        if (!value) return '时间未知';
        const date = new Date(value);
        return Number.isNaN(date.getTime()) ? value : date.toLocaleString('zh-CN');
      }

      function pretty(value) {
        if (value === undefined || value === null || value === '') return '(空)';
        return typeof value === 'string' ? value : JSON.stringify(value, null, 2);
      }

      function savedPlaygroundPayloads() {
        try {
          const saved = JSON.parse(localStorage.getItem('mockdock.webhook-playground.payloads') || '[]');
          return Array.isArray(saved) ? saved : [];
        } catch (_) {
          return [];
        }
      }

      function renderSavedPlaygroundPayloads(selectedId = '') {
        const select = document.querySelector('#saved-playground-payloads');
        select.replaceChildren(el('option', '选择常用载荷'));
        select.firstChild.value = '';
        savedPlaygroundPayloads().forEach(item => {
          const option = el('option', item.name);
          option.value = item.id;
          option.selected = item.id === selectedId;
          select.append(option);
        });
      }

      function playgroundEditorValue() {
        const eventName = document.querySelector('#playground-event-name').value.trim();
        if (!eventName) throw new Error('事件名称不能为空');
        let headers;
        let payload;
        try {
          headers = JSON.parse(document.querySelector('#playground-headers').value);
        } catch (_) {
          throw new Error('请求头必须是有效的 JSON');
        }
        if (!headers || typeof headers !== 'object' || Array.isArray(headers)) {
          throw new Error('请求头必须是 JSON 对象');
        }
        try {
          payload = JSON.parse(document.querySelector('#playground-payload').value);
        } catch (_) {
          throw new Error('事件载荷必须是有效的 JSON');
        }
        return { event_name: eventName, headers, payload };
      }

      async function loadPlaygroundConfig() {
        const status = document.querySelector('#playground-config-status');
        try {
          playgroundConfig = await webhookApi('/_mockdock/webhook/playground/config');
          document.querySelector('#playground-url').value = playgroundConfig.url || '';
          status.textContent = playgroundConfig.url ? '接收地址：' + playgroundConfig.url : '请配置 Webhook 接收地址';
          status.className = 'playground-status';
        } catch (error) {
          status.textContent = '读取接收地址失败：' + error.message;
          status.className = 'playground-status error';
        }
      }

      function renderPlaygroundEvents() {
        const list = document.querySelector('#playground-events');
        list.replaceChildren();
        if (!playgroundEvents.length) {
          list.append(el('div', '还没有发送记录', 'empty'));
          return;
        }
        playgroundEvents.forEach(event => {
          const latest = event.attempts && event.attempts.length
            ? event.attempts[event.attempts.length - 1]
            : event;
          const failed = latest.status === 'failed';
          const item = el('button', undefined, 'event-item' + (selectedPlaygroundEventId === event.id ? ' active' : ''));
          item.type = 'button';
          item.append(el('span', event.event_name || '未命名事件', 'event-route'));
          item.append(
            el('span', latest.response_status ? 'HTTP ' + latest.response_status : (failed ? '失败' : '成功'), 'event-status' + (failed ? ' failed' : '')),
            el('span', formatTime(event.sent_at), 'event-time'),
            el('span', (event.attempts || []).length + ' 次发送', 'event-meta')
          );
          item.addEventListener('click', () => showPlaygroundEvent(event.id));
          list.append(item);
        });
      }

      function renderPlaygroundEvent(event) {
        const pane = document.querySelector('#playground-event-detail');
        selectedPlaygroundEventId = event.id;
        pane.replaceChildren();
        const actions = el('div', undefined, 'event-actions');
        actions.append(el('strong', event.event_name + ' · ' + formatTime(event.sent_at)));
        const replayButton = el('button', '重发事件');
        replayButton.type = 'button';
        replayButton.addEventListener('click', async () => {
          replayButton.disabled = true;
          replayButton.textContent = '正在重发…';
          try {
            const replayed = await webhookApi('/_mockdock/webhook/playground/events/' + encodeURIComponent(event.id) + '/replay', { method: 'POST' });
            await refreshPlaygroundEvents();
            renderPlaygroundEvent(replayed);
          } catch (error) {
            replayButton.disabled = false;
            replayButton.textContent = '重发失败：' + error.message;
          }
        });
        actions.append(replayButton);
        pane.append(actions);

        const requestSection = el('details', undefined, 'event-section');
        requestSection.open = true;
        requestSection.append(el('summary', '发送请求 · POST ' + (event.request.url || '')));
        requestSection.append(el('pre', pretty(event.request)));
        pane.append(requestSection);

        (event.attempts || []).forEach((attempt, index) => {
          const responseSection = el('details', undefined, 'event-section');
          responseSection.open = index === event.attempts.length - 1;
          const responseLabel = attempt.response_status ? '接收端响应 · HTTP ' + attempt.response_status : '接收端响应';
          responseSection.append(el('summary', responseLabel + ' · ' + formatTime(attempt.attempted_at)));
          responseSection.append(el('pre', pretty({
            headers: attempt.response_headers || {},
            body: attempt.response_body || '',
            error: attempt.error || null
          })));
          pane.append(responseSection);
        });
        renderPlaygroundEvents();
      }

      async function showPlaygroundEvent(eventId) {
        const pane = document.querySelector('#playground-event-detail');
        pane.replaceChildren(el('div', '正在读取发送记录…', 'empty'));
        try {
          const result = await webhookApi('/_mockdock/webhook/playground/events/' + encodeURIComponent(eventId));
          renderPlaygroundEvent(result.event || result);
        } catch (error) {
          pane.replaceChildren(el('div', '读取发送记录失败：' + error.message, 'empty error'));
        }
      }

      async function refreshPlaygroundEvents() {
        const list = document.querySelector('#playground-events');
        try {
          const result = await webhookApi('/_mockdock/webhook/playground/events');
          playgroundEvents = result.events || [];
          renderPlaygroundEvents();
          if (selectedPlaygroundEventId && playgroundEvents.some(event => event.id === selectedPlaygroundEventId)) {
            await showPlaygroundEvent(selectedPlaygroundEventId);
          } else if (playgroundEvents.length) {
            await showPlaygroundEvent(playgroundEvents[0].id);
          } else {
            selectedPlaygroundEventId = null;
          }
        } catch (error) {
          list.replaceChildren(el('div', '读取发送记录失败：' + error.message, 'empty error'));
        }
      }

      async function loadWebhookConfig() {
        const status = document.querySelector('#webhook-config-status');
        try {
          const data = await webhookApi('/_mockdock/webhook/config');
          webhookConfig = data.config || data;
          document.querySelector('#webhook-url').value = webhookConfig.url || '';
          status.textContent = webhookConfig.url ? '回调已启用：' + webhookConfig.url : '尚未配置回调地址';
          status.className = 'hint';
        } catch (error) {
          status.textContent = '读取配置失败：' + error.message;
          status.className = 'hint error';
        }
      }

      async function showEvent(eventId) {
        const pane = document.querySelector('#webhook-event-detail');
        selectedEventId = eventId;
        pane.replaceChildren(el('div', '正在读取回调详情…', 'empty'));
        try {
          const result = await webhookApi('/_mockdock/webhook/events/' + encodeURIComponent(eventId));
          const event = result.event || result;
          const state = eventStatus(event);
          pane.replaceChildren();
          const actions = el('div', undefined, 'event-actions');
          actions.append(el('strong', '回调详情 · ' + formatTime(event.sent_at || event.created_at)));
          const copyButton = el('button', '复制请求内容');
          copyButton.type = 'button';
          copyButton.addEventListener('click', async () => {
            const callbackHeaders = event.callback_headers || { 'Content-Type': 'application/json; charset=utf-8', 'X-Mockdock-Event-ID': event.id };
            const text = 'POST ' + (event.callback_url || webhookConfig.url || '') + '\n' + Object.entries(callbackHeaders).map(([name, value]) => name + ': ' + value).join('\n') + '\n\n' + pretty(event.callback_payload);
            try { await navigator.clipboard.writeText(text); copyButton.textContent = '已复制'; }
            catch (_) { copyButton.textContent = '复制失败'; }
            setTimeout(() => { copyButton.textContent = '复制请求内容'; }, 1600);
          });
          actions.append(copyButton);
          if (state.failed) {
            const replayButton = el('button', '重放回调');
            replayButton.type = 'button';
            replayButton.addEventListener('click', async () => {
              replayButton.disabled = true;
              replayButton.textContent = '正在重放…';
              try {
                await webhookApi('/_mockdock/webhook/events/' + encodeURIComponent(event.id) + '/replay', { method: 'POST' });
                await refreshWebhookEvents();
                await showEvent(event.id);
              } catch (error) {
                replayButton.disabled = false;
                replayButton.textContent = '重放失败：' + error.message;
              }
            });
            actions.append(replayButton);
          }
          pane.append(actions);

          const request = event.request || event.request_info || {};
          const requestSection = el('details', undefined, 'event-section');
          requestSection.open = true;
          requestSection.append(el('summary', '触发请求 · ' + (request.method || '') + ' ' + (request.path || '')));
          requestSection.append(el('pre', pretty(request)));
          pane.append(requestSection);

          const callbackSection = el('details', undefined, 'event-section');
          callbackSection.open = true;
          callbackSection.append(el('summary', '发送时间：' + formatTime(event.sent_at)));
          const callbackRequest = { url: event.callback_url || webhookConfig.url || '', headers: event.callback_headers || { 'Content-Type': 'application/json; charset=utf-8', 'X-Mockdock-Event-ID': event.id }, body: event.callback_payload };
          callbackSection.append(el('pre', pretty(callbackRequest)));
          pane.append(callbackSection);

          const latest = state.latest;
          const receiverSection = el('details', undefined, 'event-section');
          receiverSection.open = true;
          const responseLabel = latest.response_status ? '接收端响应 · HTTP ' + latest.response_status : '接收端响应';
          receiverSection.append(el('summary', responseLabel + (state.failed ? ' · 失败' : ' · 成功')));
          receiverSection.append(el('pre', pretty({ headers: latest.response_headers || {}, body: latest.response_body || '', error: latest.error || null })));
          pane.append(receiverSection);
        } catch (error) {
          pane.replaceChildren(el('div', '读取回调详情失败：' + error.message, 'empty error'));
        }
        renderWebhookEvents();
      }

      function renderWebhookEvents() {
        const list = document.querySelector('#webhook-events');
        list.replaceChildren();
        if (!webhookEvents.length) {
          list.append(el('div', '还没有回调记录', 'empty'));
          return;
        }
        webhookEvents.forEach(event => {
          const state = eventStatus(event);
          const item = el('button', undefined, 'event-item' + (selectedEventId === event.id ? ' active' : ''));
          item.type = 'button';
          const request = event.request || event.request_info || {};
          const attempts = event.attempts ? event.attempts.length : 1;
          item.append(el('span', (request.method || '') + ' ' + (request.path || event.id), 'event-route'));
          const status = el('span', state.failed ? '失败' : '成功', 'event-status' + (state.failed ? ' failed' : ''));
          item.append(status, el('span', formatTime(event.sent_at || event.created_at), 'event-time'), el('span', attempts + ' 次发送', 'event-meta'));
          item.addEventListener('click', () => showEvent(event.id));
          list.append(item);
        });
      }

      async function refreshWebhookEvents() {
        try {
          const previousSelected = webhookEvents.find(event => event.id === selectedEventId);
          const data = await webhookApi('/_mockdock/webhook/events');
          webhookEvents = data.events || data;
          if (!Array.isArray(webhookEvents)) webhookEvents = [];
          renderWebhookEvents();
          if (selectedEventId && webhookEvents.some(event => event.id === selectedEventId)) {
            const updatedSelected = webhookEvents.find(event => event.id === selectedEventId);
            if (JSON.stringify(previousSelected) !== JSON.stringify(updatedSelected)) showEvent(selectedEventId);
          } else if (webhookEvents.length && !selectedEventId) {
            showEvent(webhookEvents[0].id);
          }
        } catch (error) {
          document.querySelector('#webhook-events').replaceChildren(el('div', '读取记录失败：' + error.message, 'empty error'));
        }
      }

      function parameterValue(parameter, input) {
        const text = input.value.trim();
        if (!text) return '';
        if (Array.isArray(parameter.value) || (parameter.value && typeof parameter.value === 'object')) {
          try { return JSON.parse(text); } catch (_) {}
        }
        return text;
      }

      function scalarValue(value) {
        return value === null || value === undefined ? '' : String(value);
      }

      function simpleParameterValue(parameter, value) {
        if (Array.isArray(value)) return value.map(scalarValue).join(',');
        if (value && typeof value === 'object') {
          const entries = Object.entries(value);
          if (parameter.explode) return entries.map(([key, item]) => key + '=' + scalarValue(item)).join(',');
          return entries.flatMap(([key, item]) => [key, scalarValue(item)]).join(',');
        }
        return scalarValue(value);
      }

      function pathParameterValue(parameter, value) {
        const name = encodeURIComponent(parameter.name);
        const encode = item => encodeURIComponent(scalarValue(item));
        const style = parameter.style || 'simple';
        const explode = Boolean(parameter.explode);
        if (style === 'label') {
          if (Array.isArray(value)) return '.' + value.map(encode).join(explode ? '.' : ',');
          if (value && typeof value === 'object') {
            return '.' + Object.entries(value).map(([key, item]) =>
              explode ? encode(key) + '=' + encode(item) : encode(key) + ',' + encode(item)
            ).join(explode ? '.' : ',');
          }
          return '.' + encode(value);
        }
        if (style === 'matrix') {
          if (Array.isArray(value)) {
            return explode
              ? value.map(item => ';' + name + '=' + encode(item)).join('')
              : ';' + name + '=' + value.map(encode).join(',');
          }
          if (value && typeof value === 'object') {
            return explode
              ? Object.entries(value).map(([key, item]) => ';' + encode(key) + '=' + encode(item)).join('')
              : ';' + name + '=' + Object.entries(value).flatMap(([key, item]) => [encode(key), encode(item)]).join(',');
          }
          return ';' + name + '=' + encode(value);
        }
        if (Array.isArray(value)) return value.map(encode).join(',');
        if (value && typeof value === 'object') {
          return Object.entries(value).map(([key, item]) =>
            explode ? encode(key) + '=' + encode(item) : encode(key) + ',' + encode(item)
          ).join(',');
        }
        return encode(value);
      }

      function queryEntries(parameter, value) {
        const name = parameter.name;
        const style = parameter.style || 'form';
        const explode = parameter.explode === undefined ? style === 'form' : parameter.explode;
        if (Array.isArray(value)) {
          if (explode && style === 'form') return value.map(item => [name, scalarValue(item)]);
          const separator = style === 'spaceDelimited' ? ' ' : style === 'pipeDelimited' ? '|' : ',';
          return [[name, value.map(scalarValue).join(separator)]];
        }
        if (value && typeof value === 'object') {
          const entries = Object.entries(value);
          if (style === 'deepObject') return entries.map(([key, item]) => [name + '[' + key + ']', scalarValue(item)]);
          if (explode && style === 'form') return entries.map(([key, item]) => [key, scalarValue(item)]);
          const parts = entries.flatMap(([key, item]) => explode
            ? [key + '=' + scalarValue(item)]
            : [key, scalarValue(item)]
          );
          return [[name, parts.join(',')]];
        }
        return [[name, scalarValue(value)]];
      }

      function shellQuote(value) {
        return "'" + String(value).replace(/'/g, "'\\''") + "'";
      }

      function requestCurlSensitiveName(name) {
        const normalized = String(name).replace(/([a-z0-9])([A-Z])/g, '$1_$2');
        return /(?:^|[^a-z0-9])(?:auth|authorization|authentication|token|secret|password|passwd|credential|api[-_]?key|access[-_]?key|cookie|session|signature|private[-_]?key)(?:$|[^a-z0-9])/i.test(normalized);
      }

      function requestCurlSanitizeValue(value) {
        if (value === '[已脱敏]') return { included: true, omitted: true, value };
        if (Array.isArray(value)) {
          let omitted = false;
          const safeItems = [];
          value.forEach(item => {
            const safeItem = requestCurlSanitizeValue(item);
            omitted = omitted || safeItem.omitted;
            if (safeItem.included) safeItems.push(safeItem.value);
          });
          return {
            included: safeItems.length > 0 || value.length === 0,
            omitted: omitted || safeItems.length !== value.length,
            value: safeItems
          };
        }
        if (value && typeof value === 'object') {
          let omitted = false;
          const safeObject = Object.create(null);
          Object.entries(value).forEach(([name, item]) => {
            if (requestCurlSensitiveName(name)) {
              omitted = true;
              safeObject[name] = '[已脱敏]';
              return;
            }
            const safeItem = requestCurlSanitizeValue(item);
            omitted = omitted || safeItem.omitted;
            if (safeItem.included) safeObject[name] = safeItem.value;
          });
          return {
            included: Object.keys(safeObject).length > 0 || Object.keys(value).length === 0,
            omitted: omitted || Object.keys(safeObject).length !== Object.keys(value).length,
            value: safeObject
          };
        }
        return { included: true, omitted: false, value };
      }

      function requestCurlPayload(request) {
        let omittedSensitiveValues = false;
        const query = [];
        Object.entries(request.query || {}).forEach(([name, values]) => {
          const queryValues = Array.isArray(values) ? values : [values];
          const sensitiveName = requestCurlSensitiveName(name);
          const safeValues = sensitiveName ? queryValues.map(() => '[已脱敏]') : [];
          if (sensitiveName) omittedSensitiveValues = true;
          queryValues.forEach(value => {
            if (sensitiveName) return;
            const safeValue = requestCurlSanitizeValue(value);
            omittedSensitiveValues = omittedSensitiveValues || safeValue.omitted || !safeValue.included;
            if (safeValue.included) safeValues.push(safeValue.value);
          });
          safeValues.forEach(value => query.push([name, value]));
        });

        const headers = [];
        Object.entries(request.headers || {}).forEach(([name, value]) => {
          if (['host', 'content-length', 'connection', 'transfer-encoding'].includes(name.toLowerCase())) return;
          if (requestCurlSensitiveName(name)) {
            omittedSensitiveValues = true;
            headers.push([name, '[已脱敏]']);
            return;
          }
          const safeValue = requestCurlSanitizeValue(value);
          omittedSensitiveValues = omittedSensitiveValues || safeValue.omitted || !safeValue.included;
          if (safeValue.included) headers.push([name, safeValue.value]);
        });

        let body;
        let hasBody = request.body !== null && request.body !== undefined;
        let hiddenBody = request.body === '[非 JSON 请求体已隐藏]';
        let bodyUnavailableReason = '';
        if (request.body_replayable === false) {
          hasBody = false;
          bodyUnavailableReason = request.body_replay_reason || '请求体无法完整重放';
        } else if (hiddenBody) {
          hasBody = false;
        } else if (hasBody) {
          const safeBody = requestCurlSanitizeValue(request.body);
          omittedSensitiveValues = omittedSensitiveValues || safeBody.omitted || !safeBody.included;
          hasBody = safeBody.included;
          body = safeBody.value;
        }

        const warnings = [];
        if (omittedSensitiveValues) warnings.push('敏感字段已脱敏或移除，此命令可能无法完整重现原请求。执行前请逐项复核“[已脱敏]”占位符和已移除字段；如需完整重放，只从可信来源补入所需值，并再次检查命令。');
        if (hiddenBody || bodyUnavailableReason) warnings.push((bodyUnavailableReason || '原始非 JSON 请求体已隐藏') + '；复制的命令不包含请求体，因此不完整。请从可信来源安全补充请求体，并在执行前检查命令。');
        return { query, headers, body, hasBody, warnings, omittedSensitiveValues };
      }

      function requestCurlWarnings(request) {
        return requestCurlPayload(request).warnings;
      }

      function requestCurlCommand(request) {
        const payload = requestCurlPayload(request);
        const url = new URL(window.location.origin);
        url.pathname = request.path || '/';
        payload.query.forEach(([name, value]) => url.searchParams.append(name, String(value)));
        const lines = ['curl -X ' + shellQuote(request.method || 'GET') + ' ' + shellQuote(url.toString())];
        payload.headers.forEach(([name, value]) => lines.push('  -H ' + shellQuote(name + ': ' + value)));
        if (payload.hasBody) {
          const body = typeof payload.body === 'string' ? payload.body : JSON.stringify(payload.body);
          lines.push('  --data-raw ' + shellQuote(body));
        }
        return lines.join(' \\\n');
      }

      function appendRequestCurlPreview(content, request) {
        const payload = requestCurlPayload(request);
        const command = requestCurlCommand(request);
        const warnings = payload.warnings;
        const section = el('section', undefined, 'request-log-detail request-log-curl-preview');
        section.append(el('h3', 'cURL 命令预览'), el('pre', command));
        if (warnings.length) section.append(el('p', warnings.join(' '), 'request-log-curl-warning'));

        const buttonLabel = payload.omittedSensitiveValues
          ? '复制 cURL（含脱敏，可能不完整）'
          : warnings.length ? '复制 cURL（可能不完整）' : '复制 cURL';
        const copyButton = el('button', buttonLabel, 'secondary request-log-curl-copy');
        copyButton.type = 'button';
        copyButton.title = warnings.length ? warnings.join(' ') : '使用当前 MockDock 地址生成 cURL 命令';
        copyButton.addEventListener('click', async () => {
          try {
            await navigator.clipboard.writeText(command);
            copyButton.textContent = '已复制';
            setTimeout(() => { copyButton.textContent = buttonLabel; }, 1200);
          } catch (error) {
            copyButton.textContent = '复制失败';
          }
        });
        content.append(section, copyButton);
      }

      function renderRoutes() {
        routeList.replaceChildren();
        if (!routes.length) {
          routeList.append(el('div', '文档中没有可用接口', 'empty'));
          return;
        }
        routes.forEach((route, index) => {
          const button = el('button', undefined, 'route' + (active === index ? ' active' : ''));
          button.type = 'button';
          button.append(el('span', route.method.toUpperCase(), 'method'), el('span', route.path, 'route-path'));
          if (route.isHar) button.title = 'HAR 导入 · ' + route.matching;
          if (route.isOpenApiImport) button.title = 'OpenAPI 导入 · ' + (route.summary || route.path);
          button.addEventListener('click', () => showRoute(index));
          routeList.append(button);
        });
      }

      function routeIdentity(route) {
        return route.id || route.method.toUpperCase() + ' ' + route.path;
      }

      async function routeDelayApi(options) {
        const response = await fetch('/_mockdock/route-delays', options || {});
        let result = {};
        try { result = await response.json(); } catch (_) {}
        if (!response.ok) throw new Error(result.error || ('HTTP ' + response.status));
        return result;
      }

      async function refreshRouteDelays() {
        const result = await routeDelayApi();
        routeDelays = new Map((result.routes || []).map(item => [item.id, {
          configured: item.configured === true,
          latency_ms: item.latency_ms ?? 0
        }]));
        routeDelayLoadError = '';
      }

      function refreshRouteDelayPanel(route, notice = '', failed = false) {
        const current = document.querySelector('#route-delay-panel');
        if (current && routes[active] === route) {
          current.replaceWith(renderRouteDelayPanel(route, notice, failed));
        }
      }

      function renderRouteDelayPanel(route, notice = '', failed = false) {
        const routeId = routeIdentity(route);
        const saved = routeDelays.get(routeId);
        const panel = el('section', undefined, 'variant-panel');
        panel.id = 'route-delay-panel';
        panel.append(el('h2', '固定响应延迟', 'section-title'));

        const routeSelect = el('select');
        routeSelect.setAttribute('aria-label', '选择要设置延迟的路由');
        routes.forEach((item, index) => {
          const option = el('option', item.method.toUpperCase() + ' ' + item.path);
          option.value = String(index);
          option.selected = item === route;
          routeSelect.append(option);
        });
        routeSelect.value = String(routes.indexOf(route));
        routeSelect.addEventListener('change', () => showRoute(Number(routeSelect.value)));
        panel.append(field('路由', routeSelect, '也可从左侧路由列表切换'));

        const latencyInput = el('input');
        latencyInput.type = 'number';
        latencyInput.min = '0';
        latencyInput.max = '120000';
        latencyInput.step = '1';
        latencyInput.value = String(saved ? saved.latency_ms : 0);
        panel.append(field('固定延迟（毫秒）', latencyInput, '请输入 0–120000 之间的整数'));

        const current = el('p', saved && saved.configured
          ? '当前延迟：' + saved.latency_ms + ' 毫秒'
          : '当前延迟：未设置', 'variant-status');
        current.setAttribute('role', 'status');
        panel.append(current);

        const status = el('p', notice || (routeDelayLoadError ? '读取路由延迟失败：' + routeDelayLoadError : ''), 'variant-status' + (failed || Boolean(routeDelayLoadError) ? ' error' : ''));
        status.setAttribute('role', 'status');
        status.setAttribute('aria-live', 'polite');
        panel.append(status);

        const actions = el('div', undefined, 'variant-actions');
        const save = el('button', '保存延迟', 'send');
        save.type = 'button';
        const clear = el('button', '清除延迟', 'secondary');
        clear.type = 'button';
        clear.disabled = !(saved && saved.configured);
        actions.append(save, clear);
        panel.append(actions);

        save.addEventListener('click', async () => {
          const valueText = latencyInput.value.trim();
          const latency = Number(valueText);
          if (!valueText || !Number.isInteger(latency)) {
            status.textContent = '延迟必须是整数毫秒';
            status.className = 'variant-status error';
            return;
          }
          if (latency < 0) {
            status.textContent = '延迟不能为负数';
            status.className = 'variant-status error';
            return;
          }
          if (latency > 120000) {
            status.textContent = '延迟不能超过 120000 毫秒';
            status.className = 'variant-status error';
            return;
          }
          save.disabled = true;
          clear.disabled = true;
          try {
            await routeDelayApi({
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({ route_id: routeId, latency_ms: latency })
            });
            routeDelays.set(routeId, { configured: true, latency_ms: latency });
            refreshRouteDelayPanel(route, '路由固定延迟已保存并立即生效');
          } catch (error) {
            status.textContent = '保存失败：' + error.message;
            status.className = 'variant-status error';
            save.disabled = false;
            clear.disabled = !(saved && saved.configured);
          }
        });

        clear.addEventListener('click', async () => {
          clear.disabled = true;
          save.disabled = true;
          try {
            await routeDelayApi({
              method: 'DELETE',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({ route_id: routeId })
            });
            routeDelays.delete(routeId);
            refreshRouteDelayPanel(route, '路由固定延迟已清除');
          } catch (error) {
            status.textContent = '清除失败：' + error.message;
            status.className = 'variant-status error';
            clear.disabled = false;
            save.disabled = false;
          }
        });
        return panel;
      }

      function importedRoute(route) {
        const matchQuery = route.match_query || {};
        const summary = 'HAR 导入接口 · HTTP ' + route.status;
        return {
          id: route.id,
          method: route.method.toLowerCase(),
          path: route.path,
          match_query: matchQuery,
          summary,
          operation: { summary, requestBody: {} },
          request_examples: {
            parameters: Object.entries(matchQuery).flatMap(([name, values]) => {
              const value = Array.isArray(values) ? values : [values];
              return [{ name, in: 'query', value: value.length > 1 ? value : value[0] }];
            })
          },
          document: {},
          matching: route.query_matching || '精确匹配查询参数',
          isHar: true
        };
      }

      function curlRoute(route, document) {
        return {
          id: route.id,
          method: route.method.toLowerCase(),
          path: route.path,
          summary: route.summary || route.operation?.summary || 'curl 导入接口',
          operation: route.operation || { summary: route.summary || 'curl 导入接口' },
          request_examples: route.request_examples || { parameters: [] },
          document,
          isCurl: true
        };
      }

      function openApiImportedRoute(route) {
        const summary = route.summary || route.path;
        return {
          id: route.id,
          method: route.method.toLowerCase(),
          path: route.path,
          summary,
          operation: { summary, requestBody: {} },
          request_examples: route.request_examples || { parameters: [] },
          document: {},
          isOpenApiImport: true
        };
      }

      function refreshServiceRoutes(serviceRoutes) {
        routes = documentRoutes.slice();
        const imported = serviceRoutes || [];
        routes.push(...imported.filter(route => route.is_openapi_import).map(openApiImportedRoute));
        routes.push(...imported.filter(route => route.is_har).map(importedRoute));
        imported.filter(route => route.is_curl).map(route => curlRoute(route, activeDocument)).forEach(route => {
          const existing = routes.findIndex(item => !item.isHar &&
            item.method.toUpperCase() === route.method.toUpperCase() && item.path === route.path);
          if (existing < 0) routes.push(route);
          else routes[existing] = route;
        });
        renderRoutes();
      }

      function renderCurlPreview(request) {
        curlPreview.replaceChildren();
        const table = el('table', undefined, 'har-table');
        const rows = [
          ['方法', request.method],
          ['路径', request.path],
          ['查询参数', queryText(request.query || {})],
          ['请求头', Object.entries(request.headers || {}).map(([name, value]) => name + ': ' + value).join('\n') || '(无)'],
          ['请求体', request.body_text || pretty(request.body)]
        ];
        rows.forEach(([name, value]) => {
          const row = el('tr');
          row.append(el('th', name), el('td', value || '(无)'));
          table.append(row);
        });
        curlPreview.append(table);
        curlPreview.hidden = false;
      }

      curlCommand.addEventListener('input', () => {
        curlRequest = null;
        curlCreateButton.disabled = true;
        curlPreview.hidden = true;
        curlPreview.replaceChildren();
        curlResult.replaceChildren();
        curlStatus.textContent = '命令已更改，请重新解析。';
        curlStatus.className = '';
      });

      curlPreviewButton.addEventListener('click', async () => {
        curlPreviewButton.disabled = true;
        curlCreateButton.disabled = true;
        curlStatus.textContent = '正在解析 curl 命令…';
        curlStatus.className = '';
        curlResult.replaceChildren();
        try {
          const result = await responseVariantApi('/_mockdock/curl/preview', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ command: curlCommand.value })
          });
          curlRequest = result.request || result;
          renderCurlPreview(curlRequest);
          curlCreateButton.disabled = false;
          curlStatus.textContent = '解析完成，可检查后创建 Mock 路由。';
        } catch (error) {
          curlRequest = null;
          curlPreview.hidden = true;
          curlStatus.textContent = '解析失败：' + error.message;
          curlStatus.className = 'error';
        } finally {
          curlPreviewButton.disabled = false;
        }
      });

      curlCreateButton.addEventListener('click', async () => {
        if (!curlRequest) return;
        const duplicateIndex = routes.findIndex(route =>
          route.method.toUpperCase() === String(curlRequest.method).toUpperCase() &&
          route.path === curlRequest.path);
        if (duplicateIndex >= 0) {
          curlStatus.textContent = '已有相同方法和路径的路由，请在接口列表中编辑现有接口。';
          curlStatus.className = 'error';
          return;
        }
        curlCreateButton.disabled = true;
        curlPreviewButton.disabled = true;
        curlStatus.textContent = '正在保存 Mock 路由…';
        curlStatus.className = '';
        try {
          const result = await responseVariantApi('/_mockdock/routes', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(curlRequest)
          });
          const routesResponse = await responseVariantApi('/_mockdock/routes');
          refreshServiceRoutes(routesResponse.routes || []);
          await refreshResponseTemplates();
          try {
            const variantResult = await responseVariantApi('/_mockdock/response-variants');
            responseVariants = new Map((variantResult.routes || []).map(route => [route.id, route]));
            responseVariantLoadError = '';
          } catch (error) {
            responseVariantLoadError = error.message;
          }
          try {
            const ruleResult = await requestResponseRuleApi();
            requestRules = new Map((ruleResult.routes || []).map(route => [route.id, route]));
            requestRuleDrafts.clear();
            requestRuleLoadError = '';
          } catch (error) {
            requestRuleLoadError = error.message;
          }
          const created = result.route || curlRequest;
          const routeIndex = routes.findIndex(route => route.isCurl &&
            route.method.toUpperCase() === String(created.method || curlRequest.method).toUpperCase() &&
            route.path === (created.path || curlRequest.path));
          if (routeIndex < 0) throw new Error('路由已保存，但接口列表未返回该路由');
          const mockUrl = window.location.origin + routes[routeIndex].path;
          curlResult.replaceChildren(el('p', '已保存 Mock 路由，可直接调用：' + mockUrl, 'notice'));
          curlRequest = null;
          curlCreateButton.disabled = true;
          curlStatus.textContent = '路由已保存，正在打开可编辑详情。';
          showPage('routes');
          showRoute(routeIndex);
        } catch (error) {
          curlStatus.textContent = '创建失败：' + error.message;
          curlStatus.className = 'error';
          curlCreateButton.disabled = false;
        } finally {
          curlPreviewButton.disabled = false;
        }
      });

      async function refreshHarRoutes() {
        const response = await fetch('/_mockdock/routes');
        if (!response.ok) throw new Error('HTTP ' + response.status);
        const result = await response.json();
        refreshServiceRoutes(result.routes || []);
        await refreshResponseTemplates();
        active = -1;
        renderRoutes();
        const lastImported = routes.map((route, index) => route.isHar ? index : -1).filter(index => index >= 0).pop();
        if (lastImported !== undefined) {
          showPage('routes');
          showRoute(lastImported);
        }
      }

      async function responseVariantApi(path, options) {
        const response = await fetch(path, options || {});
        let result = {};
        try { result = await response.json(); } catch (_) {}
        if (!response.ok) throw new Error(result.error || ('HTTP ' + response.status));
        return result;
      }

      async function responseTemplateApi(options) {
        const response = await fetch('/_mockdock/response-templates', options || {});
        let result = {};
        try { result = await response.json(); } catch (_) {}
        if (!response.ok) throw new Error(result.error || ('HTTP ' + response.status));
        return result;
      }

      async function refreshResponseTemplates() {
        try {
          const result = await responseTemplateApi();
          responseTemplates = new Map((result.routes || []).map(item => [item.id, item]));
          responseTemplateLoadError = '';
        } catch (error) {
          responseTemplateLoadError = error.message;
        }
      }

      function renderResponseTemplatePanel(route, requestExample, requestBodyMediaType, currentRequest, scenarioSelect) {
        const routeId = routeIdentity(route);
        const saved = responseTemplates.get(routeId) || { configured: false, template: null, body_type: 'json' };
        const panel = el('section', undefined, 'template-panel');
        const heading = el('h2', '动态响应模板', 'section-title');
        const help = el('p', '在响应中使用 {{path.id}}、{{query.name}} 或 {{json.profile.name}} 引用当前请求值。模板预览不推进响应序列；点击“发送请求”可验证实际响应。', 'scenario-description');
        panel.append(heading, help);
        if (responseTemplateLoadError) {
          panel.append(el('p', '读取响应模板配置失败：' + responseTemplateLoadError, 'notice error'));
        }
        const bodyType = el('select');
        bodyType.setAttribute('aria-label', '模板响应类型');
        [['json', 'JSON'], ['text', '文本']].forEach(([value, label]) => {
          const option = el('option', label);
          option.value = value;
          bodyType.append(option);
        });
        bodyType.value = saved.body_type || 'json';
        panel.append(field('响应格式', bodyType, ''));

        const templateInput = el('textarea');
        templateInput.spellcheck = false;
        templateInput.value = saved.configured
          ? (saved.body_type === 'text' ? String(saved.template ?? '') : JSON.stringify(saved.template, null, 2))
          : '';
        templateInput.placeholder = bodyType.value === 'text'
          ? '你好，{{json.name}}（编号 {{path.id}}）'
          : '{\n  "name": "{{json.name}}",\n  "id": "{{path.id}}"\n}';
        panel.append(field('响应模板', templateInput, 'JSON 模板中的完整变量会保留原值类型'));

        const variables = el('div', undefined, 'template-variables');
        variables.append(el('strong', '点击插入变量'));
        const variableGroups = [
          ['路径', Array.from(route.path.matchAll(/\{([^{}]+)\}/g), match => ['path', match[1]])],
          ['查询', (requestExample.parameters || []).filter(parameter => parameter.in === 'query').map(parameter => ['query', parameter.name])],
          ['JSON', []]
        ];
        let bodyExample = requestExample.body;
        if (typeof requestExample.body_text === 'string') {
          try { bodyExample = JSON.parse(requestExample.body_text); } catch (_) {}
        }
        const jsonNames = [];
        const collectJsonNames = (value, prefix = '') => {
          if (!value || typeof value !== 'object' || Array.isArray(value)) return;
          Object.entries(value).forEach(([name, item]) => {
            const path = prefix ? prefix + '.' + name : name;
            if (item && typeof item === 'object' && !Array.isArray(item)) collectJsonNames(item, path);
            else jsonNames.push(path);
          });
        };
        if (requestBodyMediaType.includes('json')) collectJsonNames(bodyExample);
        variableGroups[2][1] = jsonNames.map(name => ['json', name]);
        variableGroups.forEach(([label, entries]) => {
          if (!entries.length) return;
          variables.append(el('strong', label));
          Array.from(new Set(entries.map(([source, name]) => source + '.' + name))).forEach(name => {
            const button = el('button', '{{' + name + '}}');
            button.type = 'button';
            button.title = '插入 {{' + name + '}}';
            button.addEventListener('click', () => {
              const token = '{{' + name + '}}';
              const start = templateInput.selectionStart;
              const end = templateInput.selectionEnd;
              templateInput.setRangeText(token, start, end, 'end');
              templateInput.focus();
              templateInput.dispatchEvent(new Event('input', { bubbles: true }));
            });
            variables.append(button);
          });
        });
        if (!variables.querySelector('button')) variables.append(el('span', '当前接口没有可插入的路径、查询或 JSON 请求变量。', 'hint'));
        panel.append(variables);

        const actions = el('div', undefined, 'template-actions');
        const saveButton = el('button', '保存模板');
        saveButton.type = 'button';
        const clearButton = el('button', '清除模板');
        clearButton.type = 'button';
        clearButton.disabled = !saved.configured;
        const previewButton = el('button', '试请求预览');
        previewButton.type = 'button';
        const status = el('span', saved.configured ? '已启用模板' : '尚未配置模板', 'variant-status');
        status.setAttribute('aria-live', 'polite');
        actions.append(saveButton, clearButton, previewButton, status);
        panel.append(actions);

        const preview = el('section', undefined, 'response');
        const previewHead = el('div', undefined, 'response-head');
        const previewStatus = el('span', '试请求预览结果');
        const previewDuration = el('span', '', 'hint');
        previewHead.append(previewStatus, previewDuration);
        const previewBody = el('pre', '点击“试请求预览”查看模板渲染结果。', 'template-preview');
        preview.append(previewHead, previewBody);
        panel.append(preview);

        templateInput.addEventListener('input', () => {
          status.textContent = '模板有修改，保存后生效';
          status.className = 'variant-status';
        });
        bodyType.addEventListener('change', () => {
          templateInput.placeholder = bodyType.value === 'text'
            ? '你好，{{json.name}}（编号 {{path.id}}）'
            : '{\n  "name": "{{json.name}}",\n  "id": "{{path.id}}"\n}';
          status.textContent = '模板格式有修改，保存后生效';
        });

        async function saveTemplate() {
          let template;
          if (bodyType.value === 'json') {
            try { template = JSON.parse(templateInput.value); }
            catch (error) { throw new Error('JSON 模板格式无效：' + error.message); }
          } else {
            template = templateInput.value;
          }
          const result = await responseTemplateApi({
            method: 'PUT',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ route_id: routeId, template, body_type: bodyType.value })
          });
          responseTemplates.set(routeId, { id: routeId, ...result });
          clearButton.disabled = false;
          status.textContent = '模板已保存';
          status.className = 'variant-status';
        }

        saveButton.addEventListener('click', async () => {
          saveButton.disabled = true;
          status.textContent = '正在保存模板…';
          try { await saveTemplate(); }
          catch (error) {
            status.textContent = '保存失败：' + error.message;
            status.className = 'variant-status error';
          } finally {
            saveButton.disabled = false;
          }
        });

        clearButton.addEventListener('click', async () => {
          clearButton.disabled = true;
          try {
            const result = await responseTemplateApi({
              method: 'DELETE',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({ route_id: routeId })
            });
            responseTemplates.set(routeId, { id: routeId, ...result });
            templateInput.value = '';
            bodyType.value = 'json';
            status.textContent = '已清除响应模板';
            status.className = 'variant-status';
          } catch (error) {
            status.textContent = '清除失败：' + error.message;
            status.className = 'variant-status error';
            clearButton.disabled = false;
          }
        });

        previewButton.addEventListener('click', async () => {
          previewButton.disabled = true;
          previewStatus.textContent = '正在试请求…';
          previewStatus.className = '';
          previewDuration.textContent = '';
          let requestStarted;
          try {
            await saveTemplate();
            const request = currentRequest();
            const target = new URL(request.url, window.location.origin);
            const query = {};
            target.searchParams.forEach((value, name) => {
              if (name === '__scenario') return;
              if (Object.prototype.hasOwnProperty.call(query, name)) {
                query[name] = Array.isArray(query[name]) ? [...query[name], value] : [query[name], value];
              } else {
                query[name] = value;
              }
            });
            let requestBody;
            if (request.options.body !== undefined && request.options.body !== '') {
              requestBody = request.options.body;
              if (requestBodyMediaType.includes('json')) {
                try { requestBody = JSON.parse(request.options.body); }
                catch (_) { throw new Error('请求体不是有效 JSON'); }
              }
            }
            previewStatus.textContent = '等待模拟服务响应…';
            requestStarted = performance.now();
            const result = await responseVariantApi('/_mockdock/try', {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({
                method: request.options.method,
                path: target.pathname,
                query,
                headers: request.options.headers,
                body: requestBody,
                scenario: scenarioSelect.value || null
              })
            });
            previewStatus.textContent = 'HTTP ' + result.status;
            previewStatus.className = result.status >= 400 ? 'error' : '';
            const elapsedMs = Number.isFinite(result.elapsed_ms)
              ? result.elapsed_ms
              : performance.now() - requestStarted;
            previewDuration.textContent = Math.round(elapsedMs) + ' 毫秒';
            previewBody.textContent = result.body_type === 'text'
              ? String(result.body ?? '')
              : JSON.stringify(result.body, null, 2);
            status.textContent = '模板已保存，预览完成';
            status.className = 'variant-status';
          } catch (error) {
            previewStatus.textContent = '预览失败';
            previewStatus.className = 'error';
            if (requestStarted !== undefined) {
              previewDuration.textContent = Math.round(performance.now() - requestStarted) + ' 毫秒';
            }
            previewBody.textContent = error.message;
            status.textContent = '预览失败：' + error.message;
            status.className = 'variant-status error';
          } finally {
            previewButton.disabled = false;
          }
        });
        return panel;
      }

      function renderResponseVariantPanel(route, notice = '', failed = false) {
        const routeId = routeIdentity(route);
        const saved = responseVariants.get(routeId);
        const creating = creatingVariantFor.has(routeId);
        const panel = el('section', undefined, 'variant-panel');
        panel.id = 'response-variants';
        const title = el('h2', '响应场景', 'section-title');
        const help = el('p', '选择默认场景；启用的场景会直接作用于本地模拟服务。可为每个场景设置延迟、状态码、响应头和 JSON 或文本正文。', 'scenario-description');
        const toolbar = el('div', undefined, 'variant-toolbar');
        const selection = el('select');
        selection.id = 'response-variant-select';
        selection.setAttribute('aria-label', '默认响应场景');
        const variants = saved ? saved.variants : [];
        const selected = saved && variants.find(item => item.id === saved.selected);
        const editingId = responseVariantEditSelections.get(routeId);
        const editing = variants.find(item => item.id === editingId) || selected;
        const enabledVariants = variants.filter(item => item.enabled !== false);
        const latencyLabel = variant => variant.latency_mode === 'random'
          ? ' · 随机延迟 ' + (variant.latency_min_ms ?? 0) + '–' + (variant.latency_max_ms ?? 0) + ' 毫秒'
          : (variant.latency_ms ? ' · 延迟 ' + variant.latency_ms + ' 毫秒' : '');
        variants.forEach(variant => {
          const option = el('option', variant.name + ' · HTTP ' + variant.status + latencyLabel(variant) + (variant.enabled === false ? ' · 已停用' : ''));
          option.value = variant.id;
          option.selected = variant.id === saved.selected;
          option.disabled = variant.enabled === false;
          selection.append(option);
        });
        selection.disabled = !saved || enabledVariants.length === 0;
        const defaultControl = el('label', '默认场景', 'variant-toolbar-control');
        defaultControl.append(selection);
        toolbar.append(defaultControl);
        if (saved && !creating) {
          const editSelection = el('select');
          editSelection.id = 'response-variant-edit-select';
          editSelection.setAttribute('aria-label', '编辑响应场景');
          variants.forEach(variant => {
            const disabledLabel = variant.enabled === false ? ' · 已停用' : '';
            const option = el('option', variant.name + ' · HTTP ' + variant.status + latencyLabel(variant) + disabledLabel);
            option.value = variant.id;
            option.selected = variant.id === (editing && editing.id);
            editSelection.append(option);
          });
          const editControl = el('label', '编辑场景', 'variant-toolbar-control');
          editControl.append(editSelection);
          toolbar.append(editControl);
          editSelection.addEventListener('change', () => {
            responseVariantEditSelections.set(routeId, editSelection.value);
            panel.replaceWith(renderResponseVariantPanel(route));
          });
        }
        const addButton = el('button', saved
          ? (creating ? '取消新增' : '新增场景')
          : '重新加载配置', 'secondary');
        addButton.id = 'response-variant-create';
        addButton.type = 'button';
        toolbar.append(addButton);
        panel.append(title, help, toolbar);

        const status = el('p', notice || (saved ? '' : '无法读取此接口的响应变体配置：' + (responseVariantLoadError || '请重试加载。')), 'variant-status' + (failed || !saved ? ' error' : ''));
        status.id = 'response-variant-status';
        status.setAttribute('role', 'status');
        panel.append(status);

        if (saved && (editing || creating)) {
          let generatedId = 'variant_' + Date.now().toString(36);
          while (variants.some(item => item.id === generatedId)) generatedId += 'x';
          const source = creating ? (selected || variants[0]) : editing;
          const editor = el('div', undefined, 'variant-editor');
          editor.id = 'response-variant-editor';
          const fields = el('div', undefined, 'variant-fields');
          const idInput = el('input');
          idInput.id = 'response-variant-id';
          idInput.type = 'text';
          idInput.value = creating ? generatedId : source.id;
          idInput.readOnly = !creating;
          idInput.maxLength = 100;
          fields.append(field('场景 ID', idInput, creating ? '（创建后不可修改）' : ''));

          const nameInput = el('input');
          nameInput.id = 'response-variant-name';
          nameInput.type = 'text';
          nameInput.maxLength = 100;
          nameInput.value = creating ? '新建响应' : source.name;
          fields.append(field('名称', nameInput));

          const descriptionInput = el('input');
          descriptionInput.id = 'response-variant-description';
          descriptionInput.type = 'text';
          descriptionInput.maxLength = 200;
          descriptionInput.value = creating ? '' : (source.description || '');
          fields.append(field('说明', descriptionInput));

          const statusInput = el('input');
          statusInput.id = 'response-variant-status-code';
          statusInput.type = 'number';
          statusInput.min = '200';
          statusInput.max = '599';
          statusInput.step = '1';
          statusInput.value = creating ? '200' : String(source.status);
          fields.append(field('HTTP 状态码', statusInput));

          const latencyModeInput = el('select');
          latencyModeInput.id = 'response-variant-latency-mode';
          [['fixed', '固定延迟'], ['random', '随机范围']].forEach(([value, label]) => {
            const option = el('option', label);
            option.value = value;
            latencyModeInput.append(option);
          });
          latencyModeInput.value = creating ? 'fixed' : (source.latency_mode === 'random' ? 'random' : 'fixed');
          fields.append(field(
            '延迟模式',
            latencyModeInput,
            '单位为毫秒；保存后立即生效，真实请求和试请求会在返回响应前等待'
          ));

          const latencyInput = el('input');
          latencyInput.id = 'response-variant-latency';
          latencyInput.type = 'number';
          latencyInput.min = '0';
          latencyInput.max = '120000';
          latencyInput.step = '1';
          latencyInput.value = creating ? '0' : String(source.latency_ms ?? 0);
          const fixedLatencyField = field('响应延迟（毫秒）', latencyInput, '（0–120000）');
          fields.append(fixedLatencyField);

          const latencyMinInput = el('input');
          latencyMinInput.id = 'response-variant-latency-min';
          latencyMinInput.type = 'number';
          latencyMinInput.min = '0';
          latencyMinInput.max = '120000';
          latencyMinInput.step = '1';
          latencyMinInput.value = creating ? '0' : String(source.latency_min_ms ?? source.latency_ms ?? 0);
          const latencyMinField = field('最小延迟（毫秒）', latencyMinInput, '（0–120000）');
          fields.append(latencyMinField);

          const latencyMaxInput = el('input');
          latencyMaxInput.id = 'response-variant-latency-max';
          latencyMaxInput.type = 'number';
          latencyMaxInput.min = '0';
          latencyMaxInput.max = '120000';
          latencyMaxInput.step = '1';
          latencyMaxInput.value = creating ? '0' : String(source.latency_max_ms ?? source.latency_ms ?? 0);
          const latencyMaxField = field('最大延迟（毫秒）', latencyMaxInput, '（0–120000）');
          fields.append(latencyMaxField);
          const updateLatencyFields = () => {
            const random = latencyModeInput.value === 'random';
            fixedLatencyField.hidden = random;
            latencyMinField.hidden = !random;
            latencyMaxField.hidden = !random;
          };
          latencyModeInput.addEventListener('change', updateLatencyFields);
          updateLatencyFields();

          const enabledInput = el('input');
          enabledInput.id = 'response-variant-enabled';
          enabledInput.type = 'checkbox';
          enabledInput.checked = creating || source.enabled !== false;
          const enabledFlag = el('label', undefined, 'variant-flag');
          enabledFlag.htmlFor = enabledInput.id;
          enabledFlag.append(enabledInput, el('span', '启用此场景'));
          fields.append(enabledFlag);

          const headersInput = el('textarea');
          headersInput.id = 'response-variant-headers';
          headersInput.value = JSON.stringify(creating ? {} : source.headers, null, 2);
          fields.append(field('响应头 JSON', headersInput, '（可选）'));
          fields.lastChild.classList.add('wide');

          const bodyTypeInput = el('select');
          bodyTypeInput.id = 'response-variant-body-type';
          [['json', 'JSON'], ['text', '文本']].forEach(([value, label]) => {
            const option = el('option', label);
            option.value = value;
            bodyTypeInput.append(option);
          });
          bodyTypeInput.value = creating ? (source.body_type || 'json') : (source.body_type || 'json');
          fields.append(field('响应正文类型', bodyTypeInput));

          const bodyInput = el('textarea');
          bodyInput.id = 'response-variant-body';
          bodyInput.value = bodyTypeInput.value === 'text'
            ? String(source.body == null ? '' : source.body)
            : JSON.stringify(source.body, null, 2);
          const bodyField = field(bodyTypeInput.value === 'text' ? '响应正文文本' : '响应体 JSON', bodyInput, bodyTypeInput.value === 'text' ? '（按原文返回）' : '（必须是有效 JSON）');
          bodyField.classList.add('wide');
          fields.append(bodyField);
          bodyTypeInput.addEventListener('change', () => {
            if (bodyTypeInput.value === 'text') {
              try {
                const parsed = JSON.parse(bodyInput.value);
                bodyInput.value = typeof parsed === 'string' ? parsed : JSON.stringify(parsed, null, 2);
              } catch (_) {}
              bodyField.firstChild.textContent = '响应正文文本';
              bodyField.firstChild.htmlFor = bodyInput.id;
              bodyField.firstChild.append(document.createTextNode(' （按原文返回）'));
            } else {
              try { bodyInput.value = JSON.stringify(JSON.parse(bodyInput.value), null, 2); }
              catch (_) { bodyInput.value = JSON.stringify(bodyInput.value); }
              bodyField.firstChild.textContent = '响应体 JSON';
              bodyField.firstChild.htmlFor = bodyInput.id;
              bodyField.firstChild.append(document.createTextNode(' （必须是有效 JSON）'));
            }
          });
          fields.lastChild.classList.add('wide');
          editor.append(fields);

          const actions = el('div', undefined, 'variant-actions');
          const saveButton = el('button', creating ? '创建场景' : '保存场景', 'send');
          saveButton.id = 'response-variant-save';
          saveButton.type = 'button';
          actions.append(saveButton);
          if (!creating) {
            const deleteButton = el('button', '删除场景', 'secondary');
            deleteButton.id = 'response-variant-delete';
            deleteButton.type = 'button';
            deleteButton.disabled = source.enabled !== false && enabledVariants.length <= 1;
            actions.append(deleteButton);
            deleteButton.addEventListener('click', async () => {
              if (!window.confirm('删除响应场景“' + source.name + '”？')) return;
              deleteButton.disabled = true;
              try {
                await responseVariantApi('/_mockdock/response-variants', {
                  method: 'DELETE',
                  headers: { 'Content-Type': 'application/json' },
                  body: JSON.stringify({ route_id: routeId, variant_id: source.id })
                });
                const remaining = variants.filter(item => item.id !== source.id);
                const nextDefault = remaining.find(item => item.enabled !== false);
                responseVariantEditSelections.delete(routeId);
                responseVariants.set(routeId, {
                  ...saved,
                  selected: saved.selected === source.id ? nextDefault.id : saved.selected,
                  variants: remaining
                });
                const ruleState = requestRules.get(routeId);
                if (ruleState) requestRules.set(routeId, { ...ruleState, selected: responseVariants.get(routeId).selected });
                const ruleDraft = requestRuleDrafts.get(routeId);
                if (ruleDraft && ruleDraft.default_response_id === source.id) ruleDraft.default_response_id = responseVariants.get(routeId).selected;
                creatingVariantFor.delete(routeId);
                if (activeScenarioSelectionSync) activeScenarioSelectionSync();
                panel.replaceWith(renderResponseVariantPanel(route, '响应场景已删除'));
                refreshRequestRulePanel(route, '响应场景已删除');
                refreshOrderedPlaybackPanel(route, '响应场景已删除，请检查播放步骤中的场景选择。');
              } catch (error) {
                status.textContent = '删除失败：' + error.message;
                status.className = 'variant-status error';
                deleteButton.disabled = false;
              }
            });
          }
          editor.append(actions);
          panel.append(editor);

          saveButton.addEventListener('click', async () => {
            let variant;
            try {
              const statusCode = Number(statusInput.value);
              if (!Number.isInteger(statusCode) || statusCode < 200 || statusCode > 599) {
                throw new Error('HTTP 状态码必须是 200 到 599 之间的整数');
              }
              const latency = Number(latencyInput.value);
              const latencyMin = Number(latencyMinInput.value);
              const latencyMax = Number(latencyMaxInput.value);
              if (latencyModeInput.value === 'fixed' && (!Number.isInteger(latency) || latency < 0 || latency > 120000)) {
                throw new Error('响应延迟必须是 0 到 120000 之间的整数毫秒');
              }
              if (latencyModeInput.value === 'random' &&
                (!Number.isInteger(latencyMin) || latencyMin < 0 || latencyMin > 120000 ||
                 !Number.isInteger(latencyMax) || latencyMax < 0 || latencyMax > 120000)) {
                throw new Error('随机延迟范围必须是 0 到 120000 之间的整数毫秒');
              }
              if (latencyModeInput.value === 'random' && latencyMin > latencyMax) {
                throw new Error('随机延迟最小值不能大于最大值');
              }
              if (!enabledInput.checked && source.id === saved.selected && enabledVariants.length <= 1) {
                throw new Error('至少需要保留一个启用的场景，请先启用或选择其他默认场景');
              }
              const headers = JSON.parse(headersInput.value || '{}');
              if (!headers || typeof headers !== 'object' || Array.isArray(headers)) {
                throw new Error('响应头必须是 JSON 对象');
              }
              variant = {
                id: idInput.value.trim(),
                name: nameInput.value.trim(),
                description: descriptionInput.value.trim(),
                status: statusCode,
                latency_mode: latencyModeInput.value,
                ...(latencyModeInput.value === 'random'
                  ? { latency_min_ms: latencyMin, latency_max_ms: latencyMax }
                  : { latency_ms: latency }),
                enabled: enabledInput.checked,
                headers,
                body_type: bodyTypeInput.value,
                body: bodyTypeInput.value === 'text' ? bodyInput.value : JSON.parse(bodyInput.value || 'null')
              };
              if (!variant.id || !variant.name) throw new Error('场景 ID 和名称不能为空');
            } catch (error) {
              status.textContent = '无法保存：' + error.message;
              status.className = 'variant-status error';
              return;
            }
            saveButton.disabled = true;
            try {
              if (creating) {
                const result = await responseVariantApi('/_mockdock/response-variants', {
                  method: 'POST',
                  headers: { 'Content-Type': 'application/json' },
                  body: JSON.stringify({ route_id: routeId, variant })
                });
                responseVariants.set(routeId, { ...saved, variants: variants.concat(result.variant) });
                creatingVariantFor.delete(routeId);
                if (activeScenarioSelectionSync) activeScenarioSelectionSync();
                panel.replaceWith(renderResponseVariantPanel(route, '场景已创建，可从上方设为默认场景'));
                refreshRequestRulePanel(route, '响应场景已创建');
                refreshOrderedPlaybackPanel(route, '响应场景已创建');
              } else {
                const result = await responseVariantApi('/_mockdock/response-variants', {
                  method: 'PATCH',
                  headers: { 'Content-Type': 'application/json' },
                  body: JSON.stringify({ route_id: routeId, variant_id: source.id, variant })
                });
                const nextSelected = !variant.enabled && saved.selected === source.id
                  ? enabledVariants.find(item => item.id !== source.id).id
                  : saved.selected;
                responseVariants.set(routeId, {
                  ...saved,
                  selected: nextSelected,
                  variants: variants.map(item => item.id === source.id ? result.variant : item)
                });
                if (nextSelected !== saved.selected) {
                  const ruleState = requestRules.get(routeId);
                  if (ruleState) requestRules.set(routeId, { ...ruleState, selected: nextSelected });
                  const ruleDraft = requestRuleDrafts.get(routeId);
                  if (ruleDraft) ruleDraft.default_response_id = nextSelected;
                }
                if (activeScenarioSelectionSync) activeScenarioSelectionSync();
                panel.replaceWith(renderResponseVariantPanel(route, '响应场景已保存'));
                refreshRequestRulePanel(route, '响应场景已保存');
                refreshOrderedPlaybackPanel(route, '响应场景已保存');
              }
            } catch (error) {
              status.textContent = '保存失败：' + error.message;
              status.className = 'variant-status error';
              saveButton.disabled = false;
            }
          });
        }

        addButton.addEventListener('click', () => {
          if (!saved) {
            addButton.disabled = true;
            responseVariantApi('/_mockdock/response-variants').then(result => {
              responseVariants = new Map((result.routes || []).map(item => [item.id, item]));
              responseVariantLoadError = '';
              if (routes[active] === route) {
                panel.replaceWith(renderResponseVariantPanel(route, '响应变体配置已加载'));
                refreshRequestRulePanel(route, '响应变体配置已加载');
                refreshOrderedPlaybackPanel(route, '响应变体配置已加载');
              }
            }).catch(error => {
              responseVariantLoadError = error.message;
              status.textContent = '读取失败：' + error.message;
              status.className = 'variant-status error';
              addButton.disabled = false;
            });
            return;
          }
          if (creatingVariantFor.has(routeId)) creatingVariantFor.delete(routeId);
          else creatingVariantFor.add(routeId);
          panel.replaceWith(renderResponseVariantPanel(route));
        });
        selection.addEventListener('change', async () => {
          selection.disabled = true;
          try {
            await responseVariantApi('/_mockdock/response-variants/selected', {
              method: 'PUT',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({ route_id: routeId, variant_id: selection.value })
            });
            responseVariants.set(routeId, { ...saved, selected: selection.value });
            const ruleState = requestRules.get(routeId);
            if (ruleState) requestRules.set(routeId, { ...ruleState, selected: selection.value });
            const ruleDraft = requestRuleDrafts.get(routeId);
            if (ruleDraft) ruleDraft.default_response_id = selection.value;
            if (routes[active] === route && activeScenarioSelectionSync) activeScenarioSelectionSync(false, true);
            creatingVariantFor.delete(routeId);
            panel.replaceWith(renderResponseVariantPanel(route, '当前响应已保存并生效'));
            refreshRequestRulePanel(route, '当前响应已保存并生效');
            refreshOrderedPlaybackPanel(route, '当前响应已保存并生效');
          } catch (error) {
            selection.disabled = false;
            status.textContent = '切换失败：' + error.message;
            status.className = 'variant-status error';
          }
        });
        return panel;
      }

      async function orderedPlaybackApi(options) {
        const response = await fetch('/_mockdock/ordered-response-playback', options || {});
        let result = {};
        try { result = await response.json(); } catch (_) {}
        if (!response.ok) throw new Error(result.error || ('HTTP ' + response.status));
        return result;
      }

      function orderedPlaybackRouteState(result) {
        return result.route || result.state || result;
      }

      function updateOrderedPlaybackProgress(route, progress = document.querySelector('#ordered-playback-progress')) {
        if (!progress || routes[active] !== route) return;
        const routeId = routeIdentity(route);
        const state = orderedPlaybackRoutes.get(routeId);
        if (!state || (!state.configured && !state.enabled)) {
          progress.textContent = orderedPlaybackLoadError
            ? '无法读取播放进度：' + orderedPlaybackLoadError
            : '序列未启用。保存至少一个步骤后，真实请求将按顺序播放响应。';
          progress.className = 'playback-progress' + (orderedPlaybackLoadError ? ' error' : '');
          return;
        }
        const steps = state.steps || [];
        if (!steps.length) {
          progress.textContent = '序列未启用。保存至少一个步骤后，真实请求将按顺序播放响应。';
          progress.className = 'playback-progress';
          return;
        }
        const stepNumber = Math.max(1, Math.min(Number(state.current_step) || 1, steps.length));
        const step = steps[stepNumber - 1];
        const variantState = responseVariants.get(routeId) || {};
        const variant = (variantState.variants || []).find(item => item.id === step.variant_id);
        const variantName = variant ? variant.name + '（HTTP ' + variant.status + '）' : step.variant_id;
        const completedRepeats = Math.min(
          Number(state.current_repeat ?? state.requests_in_step ?? 0),
          Number(step.repeat) || 0
        );
        let message = '当前第 ' + stepNumber + ' 步 / ' + steps.length + ' · ' + variantName + ' · 本步已返回 ' + completedRepeats + '/' + step.repeat + ' 次';
        if (state.held) message += ' · 已保持最后一步';
        if (state.mode === 'loop') message += ' · 循环播放';
        message += ' · 累计 ' + (Number(state.total_requests) || 0) + ' 次请求';
        progress.textContent = message;
        progress.className = 'playback-progress';
      }

      function refreshOrderedPlaybackPanel(route, notice = '') {
        const current = document.querySelector('#ordered-response-playback');
        if (current && routes[active] === route) {
          current.replaceWith(renderOrderedPlaybackPanel(route, notice));
          if (activeScenarioSelectionSync) activeScenarioSelectionSync();
        }
      }

      function openOrderedPlaybackVariantEditor(route, variantId) {
        responseVariantEditSelections.set(routeIdentity(route), variantId);
        const current = document.querySelector('#response-variants');
        if (!current || routes[active] !== route) return;
        current.replaceWith(renderResponseVariantPanel(route, '已打开顺序播放步骤的响应场景编辑器'));
        const editor = document.querySelector('#response-variant-editor');
        editor?.scrollIntoView({ behavior: 'smooth', block: 'start' });
        (document.querySelector('#response-variant-status-code')
          || document.querySelector('#response-variant-body'))?.focus();
      }

      function renderOrderedPlaybackPanel(route, notice = '') {
        const routeId = routeIdentity(route);
        const state = orderedPlaybackRoutes.get(routeId) || { configured: false, steps: [], mode: 'hold' };
        const variantState = responseVariants.get(routeId) || {};
        const variants = variantState.variants || [];
        const enabledVariants = variants.filter(variant => variant.enabled !== false);
        if (!orderedPlaybackDrafts.has(routeId)) {
          orderedPlaybackDrafts.set(routeId, {
            mode: state.mode || 'hold',
            steps: (state.steps || []).map(step => ({ variant_id: step.variant_id, repeat: step.repeat }))
          });
        }
        const draft = orderedPlaybackDrafts.get(routeId);
        const panel = el('section', undefined, 'variant-panel');
        panel.id = 'ordered-response-playback';
        panel.append(
          el('h2', '按顺序播放', 'section-title'),
          el('p', '显式选择响应优先；否则启用的序列按请求次数推进步骤，并优先于“按请求参数匹配规则”。未启用序列时按从上到下的首条匹配规则选择响应，未匹配时使用默认响应。', 'playback-help')
        );

        const progress = el('p', '', 'playback-progress');
        progress.id = 'ordered-playback-progress';
        progress.setAttribute('role', 'status');
        panel.append(progress);
        updateOrderedPlaybackProgress(route, progress);

        const toolbar = el('div', undefined, 'playback-toolbar');
        const modeLabel = el('label', '全部步骤完成后');
        modeLabel.htmlFor = 'ordered-playback-mode';
        const modeSelect = el('select');
        modeSelect.id = 'ordered-playback-mode';
        modeSelect.setAttribute('aria-label', '全部步骤完成后');
        [[ 'hold', '保持最后一步' ], [ 'loop', '循环播放' ]].forEach(([value, label]) => {
          const option = el('option', label);
          option.value = value;
          option.selected = draft.mode === value;
          modeSelect.append(option);
        });
        const modeHint = el('p', '', 'playback-help');
        function updateModeHint() {
          modeHint.textContent = draft.mode === 'loop'
            ? '完成末步后，下一次请求从第 1 步继续；重置播放进度也会让此路由从第 1 步开始。'
            : '完成末步后，后续请求会继续返回末步响应；重置播放进度可让此路由从第 1 步重新开始。';
        }
        modeSelect.addEventListener('change', () => {
          draft.mode = modeSelect.value;
          updateModeHint();
        });
        updateModeHint();
        toolbar.append(modeLabel, modeSelect);
        panel.append(toolbar, modeHint);

        const stepList = el('div', undefined, 'playback-steps');
        stepList.id = 'ordered-playback-steps';
        function renderSteps() {
          stepList.replaceChildren();
          draft.steps.forEach((step, index) => {
            const row = el('div', undefined, 'playback-step');
            const variantLabel = el('label', '第 ' + (index + 1) + ' 步响应');
            const variantSelect = el('select');
            variantSelect.id = 'ordered-playback-variant-' + index;
            variantSelect.setAttribute('aria-label', '第 ' + (index + 1) + ' 步响应');
            variants.forEach(variant => {
              const option = el('option', variant.name + ' · HTTP ' + variant.status + (variant.enabled === false ? ' · 已停用' : ''));
              option.value = variant.id;
              option.selected = variant.id === step.variant_id;
              option.disabled = variant.enabled === false;
              variantSelect.append(option);
            });
            if (step.variant_id && !variants.some(variant => variant.id === step.variant_id)) {
              const missing = el('option', '响应场景已删除：' + step.variant_id);
              missing.value = step.variant_id;
              missing.selected = true;
              missing.disabled = true;
              variantSelect.append(missing);
            }
            if (!step.variant_id && enabledVariants[0]) variantSelect.value = enabledVariants[0].id;
            variantLabel.append(variantSelect);
            variantSelect.addEventListener('change', () => { step.variant_id = variantSelect.value; });

            const repeatLabel = el('label', '重复次数');
            const repeatInput = el('input');
            repeatInput.id = 'ordered-playback-repeat-' + index;
            repeatInput.type = 'number';
            repeatInput.min = '1';
            repeatInput.step = '1';
            repeatInput.value = step.repeat;
            repeatInput.setAttribute('aria-label', '第 ' + (index + 1) + ' 步重复次数');
            repeatLabel.append(repeatInput);
            repeatInput.addEventListener('change', () => { step.repeat = repeatInput.valueAsNumber; });

            const controls = el('div', undefined, 'playback-step-controls');
            const up = el('button', '上移', 'secondary');
            up.type = 'button';
            up.disabled = index === 0;
            up.setAttribute('aria-label', '第 ' + (index + 1) + ' 步上移');
            up.addEventListener('click', () => {
              [draft.steps[index - 1], draft.steps[index]] = [draft.steps[index], draft.steps[index - 1]];
              refreshOrderedPlaybackPanel(route);
            });
            const down = el('button', '下移', 'secondary');
            down.type = 'button';
            down.disabled = index === draft.steps.length - 1;
            down.setAttribute('aria-label', '第 ' + (index + 1) + ' 步下移');
            down.addEventListener('click', () => {
              [draft.steps[index], draft.steps[index + 1]] = [draft.steps[index + 1], draft.steps[index]];
              refreshOrderedPlaybackPanel(route);
            });
            const remove = el('button', '删除', 'secondary');
            remove.type = 'button';
            remove.setAttribute('aria-label', '删除第 ' + (index + 1) + ' 步');
            remove.addEventListener('click', () => {
              draft.steps.splice(index, 1);
              refreshOrderedPlaybackPanel(route);
            });
            const edit = el('button', '编辑响应', 'secondary');
            edit.id = 'ordered-playback-edit-' + index;
            edit.type = 'button';
            edit.setAttribute('aria-label', '编辑第 ' + (index + 1) + ' 步响应');
            edit.addEventListener('click', () => openOrderedPlaybackVariantEditor(route, step.variant_id));
            controls.append(edit, up, down, remove);
            row.append(variantLabel, repeatLabel, controls);
            stepList.append(row);
          });
        }
        renderSteps();
        panel.append(stepList);

        const actions = el('div', undefined, 'playback-actions');
        const addStep = el('button', '添加步骤', 'secondary');
        addStep.id = 'ordered-playback-add-step';
        addStep.type = 'button';
        addStep.disabled = enabledVariants.length === 0;
        addStep.addEventListener('click', () => {
          const selected = enabledVariants.find(variant => variant.id === variantState.selected) || enabledVariants[0];
          draft.steps.push({ variant_id: selected.id, repeat: 1 });
          refreshOrderedPlaybackPanel(route);
        });
        const save = el('button', '保存顺序', 'secondary');
        save.id = 'ordered-playback-save';
        save.type = 'button';
        save.disabled = draft.steps.length === 0;
        const reset = el('button', '重置播放进度', 'secondary');
        reset.id = 'ordered-playback-reset';
        reset.type = 'button';
        reset.disabled = !state.configured && !state.enabled;
        const clear = el('button', '清除序列', 'secondary');
        clear.id = 'ordered-playback-clear';
        clear.type = 'button';
        actions.append(addStep, save, reset, clear);
        panel.append(actions);

        const status = el('p', notice || '', 'variant-status');
        status.id = 'ordered-playback-status';
        status.setAttribute('role', 'status');
        panel.append(status);

        save.addEventListener('click', async () => {
          const validIds = new Set(enabledVariants.map(variant => variant.id));
          if (draft.steps.some(step => !validIds.has(step.variant_id))) {
            status.textContent = '每一步都必须选择一个已启用的响应场景。';
            status.className = 'variant-status error';
            return;
          }
          if (draft.steps.some(step => !Number.isInteger(step.repeat) || step.repeat < 1)) {
            status.textContent = '重复次数必须是大于 0 的整数。';
            status.className = 'variant-status error';
            return;
          }
          save.disabled = true;
          try {
            const result = await orderedPlaybackApi({
              method: 'PUT',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({ route_id: routeId, steps: draft.steps, mode: draft.mode })
            });
            const nextState = orderedPlaybackRouteState(result);
            orderedPlaybackRoutes.set(routeId, nextState);
            orderedPlaybackDrafts.set(routeId, {
              mode: nextState.mode || draft.mode,
              steps: (nextState.steps || draft.steps).map(step => ({ variant_id: step.variant_id, repeat: step.repeat }))
            });
            refreshOrderedPlaybackPanel(route, '顺序播放已保存，真实请求将从第 1 步开始。');
            if (routes[active] === route && activeScenarioSelectionSync) activeScenarioSelectionSync(true);
          } catch (error) {
            status.textContent = '保存失败：' + error.message;
            status.className = 'variant-status error';
            save.disabled = false;
          }
        });

        reset.addEventListener('click', async () => {
          reset.disabled = true;
          try {
            const result = await responseVariantApi('/_mockdock/ordered-response-playback/reset', {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({ route_id: routeId })
            });
            orderedPlaybackRoutes.set(routeId, orderedPlaybackRouteState(result));
            refreshOrderedPlaybackPanel(route, '播放进度已重置，下一次真实请求从第 1 步开始。');
          } catch (error) {
            status.textContent = '重置失败：' + error.message;
            status.className = 'variant-status error';
            reset.disabled = false;
          }
        });

        clear.addEventListener('click', async () => {
          clear.disabled = true;
          try {
            await responseVariantApi('/_mockdock/ordered-response-playback', {
              method: 'DELETE',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({ route_id: routeId })
            });
            orderedPlaybackRoutes.set(routeId, { configured: false, enabled: false, steps: [], mode: draft.mode, current_step: null, current_repeat: 0, total_requests: 0 });
            orderedPlaybackDrafts.set(routeId, { mode: draft.mode, steps: [] });
            refreshOrderedPlaybackPanel(route, '序列已清除，恢复现有默认响应和按请求参数匹配规则。');
          } catch (error) {
            status.textContent = '清除失败：' + error.message;
            status.className = 'variant-status error';
            clear.disabled = false;
          }
        });
        return panel;
      }

      async function refreshOrderedPlaybackStatus(force = false) {
        if (!force && document.hidden) return;
        try {
          const result = await orderedPlaybackApi();
          orderedPlaybackRoutes = new Map((result.routes || []).map(item => [item.id, item]));
          orderedPlaybackLoadError = '';
          const route = routes[active];
          if (route) {
            if (activeScenarioSelectionSync) activeScenarioSelectionSync();
            updateOrderedPlaybackProgress(route);
          }
        } catch (error) {
          orderedPlaybackLoadError = error.message;
          const route = routes[active];
          if (route) updateOrderedPlaybackProgress(route);
        }
      }

      window.setInterval(refreshOrderedPlaybackStatus, 1200);

      async function requestResponseRuleApi(options) {
        const response = await fetch('/_mockdock/request-response-rules', options || {});
        let result = {};
        try { result = await response.json(); } catch (_) {}
        if (!response.ok) throw new Error(result.error || ('HTTP ' + response.status));
        return result;
      }

      async function statefulScenarioApi(options) {
        const response = await fetch('/_mockdock/stateful-scenarios', options || {});
        let result = {};
        try { result = await response.json(); } catch (_) {}
        if (!response.ok) throw new Error(result.error || ('HTTP ' + response.status));
        return result;
      }

      async function projectStateApi(path, options) {
        const response = await fetch(path, options || {});
        let result = {};
        try { result = await response.json(); } catch (_) {}
        if (!response.ok) throw new Error(result.error || ('HTTP ' + response.status));
        return result;
      }

      function setProjectStateStatus(message, failed = false) {
        projectStateStatus.textContent = message;
        projectStateStatus.className = 'state-status' + (failed ? ' error' : '');
      }

      async function loadProjectState() {
        setProjectStateStatus('正在读取项目状态…');
        try {
          const result = await projectStateApi('/_mockdock/state');
          projectStateJson.value = JSON.stringify(result.values || {}, null, 2);
          setProjectStateStatus('已读取当前模拟服务的状态。');
        } catch (error) {
          setProjectStateStatus('读取失败：' + error.message, true);
        }
      }

      document.querySelector('#reload-project-state').addEventListener('click', loadProjectState);
      document.querySelector('#save-project-state').addEventListener('click', async event => {
        const button = event.currentTarget;
        button.disabled = true;
        try {
          const values = JSON.parse(projectStateJson.value || '{}');
          if (!values || typeof values !== 'object' || Array.isArray(values)) throw new Error('状态必须是 JSON 对象');
          const result = await projectStateApi('/_mockdock/state', {
            method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ values })
          });
          projectStateJson.value = JSON.stringify(result.values || values, null, 2);
          setProjectStateStatus('项目状态已保存。');
        } catch (error) {
          setProjectStateStatus('保存失败：' + error.message, true);
        } finally {
          button.disabled = false;
        }
      });
      document.querySelector('#reset-project-state').addEventListener('click', async event => {
        const button = event.currentTarget;
        button.disabled = true;
        try {
          const result = await projectStateApi('/_mockdock/state/reset', { method: 'POST' });
          projectStateJson.value = JSON.stringify(result.values || {}, null, 2);
          setProjectStateStatus('项目状态已清空，接口将恢复初始响应。');
        } catch (error) {
          setProjectStateStatus('重置失败：' + error.message, true);
        } finally {
          button.disabled = false;
        }
      });

      async function statefulCollectionApi(path, options) {
        const response = await fetch(path, options || {});
        let result = {};
        try { result = await response.json(); } catch (_) {}
        if (!response.ok) throw new Error(result.error || ('HTTP ' + response.status));
        return result;
      }

      function setCollectionCreateStatus(message, failed = false) {
        collectionCreateStatus.textContent = message;
        collectionCreateStatus.className = 'collection-status' + (failed ? ' error' : '');
      }

      function setCollectionDetailStatus(status, message, failed = false) {
        status.textContent = message;
        status.className = 'collection-status' + (failed ? ' error' : '');
      }

      function renderStatefulCollectionList() {
        collectionList.replaceChildren();
        if (!statefulCollections.length) {
          collectionList.append(el('div', '还没有数据集合。', 'empty'));
          return;
        }
        for (const collection of statefulCollections) {
          const option = el('button', undefined, 'collection-option' + (collection.id === selectedCollectionId ? ' active' : ''));
          option.type = 'button';
          option.append(el('strong', collection.name));
          const count = Array.isArray(collection.records) ? collection.records.length : 0;
          option.append(el('span', collection.base_path + ' · ' + collection.id_field + ' · ' + count + ' 条记录'));
          option.addEventListener('click', () => loadStatefulCollection(collection.id));
          collectionList.append(option);
        }
      }

      function showCollectionPlaceholder(message) {
        const detail = document.querySelector('#collection-detail');
        detail.replaceChildren(el('div', message, 'empty'));
      }

      function renderStatefulCollectionDetail(collection) {
        const detail = document.querySelector('#collection-detail');
        detail.replaceChildren();
        const title = el('h2', collection.name);
        const meta = el('p', collection.base_path + ' · ID 字段：' + collection.id_field + ' · ' + collection.records.length + ' 条记录', 'collection-detail-meta');
        const label = el('label', '当前记录 JSON', 'field');
        const records = document.createElement('textarea');
        records.spellcheck = false;
        records.className = 'collection-records';
        records.value = JSON.stringify(collection.records, null, 2);
        label.append(records);
        const actions = el('div', undefined, 'collection-actions');
        const saveButton = el('button', '保存记录', 'send');
        saveButton.type = 'button';
        const resetButton = el('button', '一键重置', 'secondary');
        resetButton.type = 'button';
        const deleteButton = el('button', '删除集合', 'secondary');
        deleteButton.type = 'button';
        actions.append(saveButton, resetButton, deleteButton);
        const status = el('p', '', 'collection-status');
        status.setAttribute('role', 'status');
        status.setAttribute('aria-live', 'polite');
        detail.append(title, meta, label, actions, status);

        saveButton.addEventListener('click', async () => {
          saveButton.disabled = true;
          try {
            const updatedRecords = JSON.parse(records.value || '[]');
            if (!Array.isArray(updatedRecords)) throw new Error('记录必须是 JSON 数组');
            const result = await statefulCollectionApi('/_mockdock/stateful-collections/' + encodeURIComponent(collection.id), {
              method: 'PUT',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({ records: updatedRecords })
            });
            const updated = result.collection || result;
            statefulCollections = statefulCollections.map(item => item.id === updated.id ? updated : item);
            renderStatefulCollectionList();
            renderStatefulCollectionDetail(updated);
            setCollectionDetailStatus(document.querySelector('#collection-detail .collection-status'), '记录已保存，也已设为重置时使用的初始数据。');
          } catch (error) {
            setCollectionDetailStatus(status, '保存失败：' + error.message, true);
          } finally {
            saveButton.disabled = false;
          }
        });

        resetButton.addEventListener('click', async () => {
          resetButton.disabled = true;
          try {
            const result = await statefulCollectionApi('/_mockdock/stateful-collections/' + encodeURIComponent(collection.id) + '/reset', { method: 'POST' });
            const resetCollection = result.collection || result;
            statefulCollections = statefulCollections.map(item => item.id === resetCollection.id ? resetCollection : item);
            renderStatefulCollectionList();
            renderStatefulCollectionDetail(resetCollection);
            setCollectionDetailStatus(document.querySelector('#collection-detail .collection-status'), '已恢复为初始记录。');
          } catch (error) {
            setCollectionDetailStatus(status, '重置失败：' + error.message, true);
          } finally {
            resetButton.disabled = false;
          }
        });

        deleteButton.addEventListener('click', async () => {
          deleteButton.disabled = true;
          try {
            await statefulCollectionApi('/_mockdock/stateful-collections/' + encodeURIComponent(collection.id), { method: 'DELETE' });
            selectedCollectionId = '';
            statefulCollections = statefulCollections.filter(item => item.id !== collection.id);
            renderStatefulCollectionList();
            showCollectionPlaceholder('集合已删除。');
          } catch (error) {
            setCollectionDetailStatus(status, '删除失败：' + error.message, true);
          } finally {
            deleteButton.disabled = false;
          }
        });
      }

      async function loadStatefulCollection(collectionId) {
        selectedCollectionId = collectionId;
        const loadSequence = ++collectionLoadSequence;
        renderStatefulCollectionList();
        showCollectionPlaceholder('正在读取集合记录…');
        try {
          const result = await statefulCollectionApi('/_mockdock/stateful-collections/' + encodeURIComponent(collectionId));
          if (loadSequence !== collectionLoadSequence || selectedCollectionId !== collectionId) return;
          const collection = result.collection || result;
          renderStatefulCollectionDetail(collection);
        } catch (error) {
          if (loadSequence !== collectionLoadSequence || selectedCollectionId !== collectionId) return;
          showCollectionPlaceholder('读取失败：' + error.message);
        }
      }

      async function loadStatefulCollections(preferredId = selectedCollectionId) {
        collectionList.replaceChildren(el('div', '正在读取数据集合…', 'empty'));
        try {
          const result = await statefulCollectionApi('/_mockdock/stateful-collections');
          statefulCollections = result.collections || [];
          const selected = statefulCollections.find(collection => collection.id === preferredId);
          selectedCollectionId = selected ? selected.id : '';
          renderStatefulCollectionList();
          if (selected) {
            await loadStatefulCollection(selected.id);
          } else {
            showCollectionPlaceholder(statefulCollections.length ? '选择一个集合查看和编辑当前记录。' : '创建集合后，这里会显示当前记录。');
          }
        } catch (error) {
          collectionList.replaceChildren(el('div', '读取失败：' + error.message, 'empty error'));
          showCollectionPlaceholder('无法读取数据集合。');
        }
      }

      document.querySelector('#create-collection').addEventListener('click', async event => {
        const button = event.currentTarget;
        button.disabled = true;
        setCollectionCreateStatus('正在创建集合…');
        try {
          const records = JSON.parse(document.querySelector('#collection-initial-records').value || '[]');
          if (!Array.isArray(records)) throw new Error('初始记录必须是 JSON 数组');
          const result = await statefulCollectionApi('/_mockdock/stateful-collections', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
              name: document.querySelector('#collection-name').value,
              base_path: document.querySelector('#collection-base-path').value,
              id_field: document.querySelector('#collection-id-field').value,
              records
            })
          });
          const created = result.collection || result;
          document.querySelector('#collection-name').value = '';
          document.querySelector('#collection-base-path').value = '';
          document.querySelector('#collection-initial-records').value = '[]';
          setCollectionCreateStatus('集合已创建，可通过 ' + created.base_path + ' 开始请求。');
          await loadStatefulCollections(created.id);
        } catch (error) {
          setCollectionCreateStatus('创建失败：' + error.message, true);
        } finally {
          button.disabled = false;
        }
      });

      function stateWriteValueText(value) {
        if (typeof value === 'string' && /^\s*\{\{[\s\S]*\}\}\s*$/.test(value)) return value;
        return value === undefined ? '' : JSON.stringify(value);
      }

      function parseStateWriteValue(text) {
        const value = text.trim();
        if (/^\{\{[\s\S]*\}\}$/.test(value)) return value;
        try { return JSON.parse(value); }
        catch (_) { throw new Error('写入值请填写 JSON，或使用 {{request.body.字段}} 引用请求值'); }
      }

      function refreshStatefulScenarioPanel(route, notice = '') {
        const current = document.querySelector('#stateful-scenario-editor');
        if (current && routes[active] === route) current.replaceWith(renderStatefulScenarioPanel(route, notice));
      }

      function renderStatefulScenarioPanel(route, notice = '', failed = false) {
        const routeId = routeIdentity(route);
        const saved = statefulScenarios.get(routeId) || { writes: [], reads: [] };
        const panel = el('section', undefined, 'state-scenario-panel');
        panel.id = 'stateful-scenario-editor';
        panel.append(el('h2', '业务状态读写'));
        panel.append(el('p', '请求可把 JSON 值写入项目状态；响应可读取状态键并映射到 JSON 字段。重置状态后，读取映射会保留接口原始响应。', 'scenario-description'));
        const status = el('p', notice || (failed ? '读取配置失败：' + statefulScenarioLoadError : ''), 'state-scenario-status' + (failed ? ' error' : ''));
        status.setAttribute('role', 'status');
        status.setAttribute('aria-live', 'polite');
        panel.append(status);

        if (failed) {
          const retry = el('button', '重新加载配置', 'secondary');
          retry.type = 'button';
          retry.addEventListener('click', async () => {
            retry.disabled = true;
            try {
              const result = await statefulScenarioApi();
              statefulScenarios = new Map((result.routes || []).map(item => [item.id, item]));
              statefulScenarioLoadError = '';
              refreshStatefulScenarioPanel(route, '状态读写配置已加载。');
            } catch (error) {
              status.textContent = '读取失败：' + error.message;
              status.className = 'state-scenario-status error';
              retry.disabled = false;
            }
          });
          panel.append(retry);
          return panel;
        }

        const writes = JSON.parse(JSON.stringify(saved.writes || []));
        const reads = JSON.parse(JSON.stringify(saved.reads || []));
        const writeList = el('div', undefined, 'state-mappings');
        const readList = el('div', undefined, 'state-mappings');
        const writeHeading = el('div', '请求写入状态', 'state-mapping-label');
        const readHeading = el('div', '响应读取状态', 'state-mapping-label');
        const addWrite = el('button', '添加写入');
        addWrite.type = 'button';
        const addRead = el('button', '添加读取');
        addRead.type = 'button';

        const renderRows = (items, list, kind) => {
          list.replaceChildren();
          if (!items.length) list.append(el('p', kind === 'write' ? '未配置写入。' : '未配置读取。', 'hint'));
          items.forEach((item, index) => {
            const row = el('div', undefined, 'state-mapping');
            const key = el('input');
            key.type = 'text';
            key.value = item.key || '';
            key.placeholder = '项目状态键';
            key.setAttribute('aria-label', '项目状态键');
            key.addEventListener('input', () => { item.key = key.value; });
            const value = el('input');
            value.type = 'text';
            value.placeholder = kind === 'write' ? 'JSON 值或 {{request.body.id}}' : '响应 JSON 字段';
            value.setAttribute('aria-label', kind === 'write' ? '写入值' : '响应 JSON 字段');
            value.value = kind === 'write' ? stateWriteValueText(item.value) : (item.as || '');
            value.addEventListener('input', () => {
              if (kind === 'write') item.value_text = value.value;
              else item.as = value.value;
            });
            const remove = el('button', '移除', 'secondary');
            remove.type = 'button';
            remove.addEventListener('click', () => {
              items.splice(index, 1);
              renderRows(items, list, kind);
            });
            row.append(key, value, remove);
            list.append(row);
          });
        };
        renderRows(writes, writeList, 'write');
        renderRows(reads, readList, 'read');
        addWrite.addEventListener('click', () => {
          writes.push({ key: '', value: '' });
          renderRows(writes, writeList, 'write');
          writeList.lastElementChild?.querySelector('input')?.focus();
        });
        addRead.addEventListener('click', () => {
          reads.push({ key: '', as: '' });
          renderRows(reads, readList, 'read');
          readList.lastElementChild?.querySelector('input')?.focus();
        });
        panel.append(writeHeading, writeList, addWrite, readHeading, readList, addRead);

        const actions = el('div', undefined, 'state-scenario-actions');
        const save = el('button', '保存读写配置', 'primary');
        save.type = 'button';
        const clear = el('button', '清除此接口配置', 'secondary');
        clear.type = 'button';
        actions.append(save, clear);
        panel.append(actions);
        const saveConfig = async (nextWrites, nextReads, button, successText) => {
          button.disabled = true;
          try {
            const normalizedWrites = nextWrites.map(item => {
              const key = String(item.key || '').trim();
              if (!key) throw new Error('请填写每个写入的状态键');
              const value = Object.prototype.hasOwnProperty.call(item, 'value_text')
                ? parseStateWriteValue(item.value_text)
                : item.value;
              return { key, value };
            });
            const normalizedReads = nextReads.map(item => {
              const key = String(item.key || '').trim();
              const as = String(item.as || '').trim();
              if (!key || !as) throw new Error('请填写读取的状态键和响应字段');
              return { key, as };
            });
            await statefulScenarioApi({
              method: 'PUT', headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({ route_id: routeId, writes: normalizedWrites, reads: normalizedReads })
            });
            const config = { id: routeId, writes: normalizedWrites, reads: normalizedReads };
            statefulScenarios.set(routeId, config);
            refreshStatefulScenarioPanel(route, successText);
          } catch (error) {
            status.textContent = '保存失败：' + error.message;
            status.className = 'state-scenario-status error';
            button.disabled = false;
          }
        };
        save.addEventListener('click', () => saveConfig(writes, reads, save, '状态读写配置已保存并立即生效。'));
        clear.addEventListener('click', () => saveConfig([], [], clear, '此接口的状态读写配置已清除。'));
        return panel;
      }

      function refreshRequestRulePanel(route, notice = '') {
        const current = document.querySelector('#request-response-rules');
        if (current && routes[active] === route) {
          current.replaceWith(renderRequestResponseRulesPanel(route, notice));
        }
      }

      function renderRequestResponseRulesPanel(route, notice = '', failed = false) {
        const routeId = routeIdentity(route);
        const saved = requestRules.get(routeId);
        const variantState = responseVariants.get(routeId) || saved || {};
        const variants = variantState.variants || [];
        const enabledVariants = variants.filter(variant => variant.enabled !== false);
        const enabledIds = new Set(enabledVariants.map(variant => variant.id));
        const currentDefault = enabledIds.has(variantState.selected)
          ? variantState.selected
          : (enabledIds.has(saved && saved.selected) ? saved.selected : (enabledVariants[0] && enabledVariants[0].id) || '');
        const resolveEnabledId = id => enabledIds.has(id) ? id : currentDefault;
        const panel = el('section', undefined, 'variant-panel');
        panel.id = 'request-response-rules';
        panel.append(el('h2', '请求响应规则', 'section-title'));
        panel.append(el('p', '规则按列表从上到下检查，返回首条匹配规则选择的响应；同一规则的条件必须全部满足。支持 HTTP 请求方法，以及查询参数、请求头和 JSON 字段的等于、存在或不存在条件。显式选择响应优先；否则顺序播放优先于规则，最后使用默认响应。', 'scenario-description'));

        const defaultField = el('select');
        defaultField.setAttribute('aria-label', '默认响应');
        enabledVariants.forEach(variant => {
          const option = el('option', variant.name + ' · HTTP ' + variant.status);
          option.value = variant.id;
          option.selected = variant.id === currentDefault;
          defaultField.append(option);
        });
        defaultField.value = currentDefault;
        defaultField.disabled = !saved || enabledVariants.length === 0;
        panel.append(field('默认响应', defaultField, '未命中任何已启用规则时返回'));

        const status = el('p', notice || (saved ? '' : '无法读取请求响应规则：' + (requestRuleLoadError || '请重试加载。')), 'rule-status' + (failed || !saved ? ' error' : ''));
        status.setAttribute('role', 'status');
        status.setAttribute('aria-live', 'polite');
        panel.append(status);

        if (!saved) {
          const reload = el('button', '重新加载规则', 'secondary');
          reload.type = 'button';
          reload.addEventListener('click', async () => {
            reload.disabled = true;
            try {
              const result = await requestResponseRuleApi();
              requestRules = new Map((result.routes || []).map(item => [item.id, item]));
              requestRuleLoadError = '';
              refreshRequestRulePanel(route, '规则配置已加载');
            } catch (error) {
              status.textContent = '读取失败：' + error.message;
              status.className = 'rule-status error';
              reload.disabled = false;
            }
          });
          panel.append(reload);
          return panel;
        }

        let editing = requestRuleDrafts.get(routeId);
        if (!editing) {
          editing = {
            rules: JSON.parse(JSON.stringify(saved.rules || [])),
            default_response_id: currentDefault
          };
          requestRuleDrafts.set(routeId, editing);
        }
        const draft = editing.rules;
        let defaultResponseId = resolveEnabledId(editing.default_response_id);
        editing.default_response_id = defaultResponseId;
        draft.forEach(rule => {
          rule.response_variant_id = resolveEnabledId(rule.response_variant_id);
        });
        defaultField.value = defaultResponseId;
        defaultField.addEventListener('change', () => {
          defaultResponseId = defaultField.value;
          editing.default_response_id = defaultResponseId;
        });

        const ruleList = el('div', undefined, 'rule-list');
        const conditionSources = [
          ['method', '请求方法'],
          ['query', '查询参数'],
          ['header', '请求头'],
          ['json', 'JSON 字段']
        ];
        const renderRules = () => {
          ruleList.replaceChildren();
          if (!draft.length) ruleList.append(el('p', '尚未添加规则，将始终使用默认响应。', 'hint'));
          draft.forEach((rule, ruleIndex) => {
            const card = el('section', undefined, 'rule-card');
            const head = el('div', undefined, 'rule-head');
            const name = el('input');
            name.type = 'text';
            name.maxLength = 100;
            name.value = rule.name || '';
            name.setAttribute('aria-label', '规则名称');
            name.addEventListener('input', () => { rule.name = name.value; });
            const enabledLabel = el('label', undefined, 'rule-enabled');
            const enabled = document.createElement('input');
            enabled.type = 'checkbox';
            enabled.checked = rule.enabled !== false;
            enabled.addEventListener('change', () => { rule.enabled = enabled.checked; });
            enabledLabel.append(enabled, el('span', '启用'));
            head.append(name, enabledLabel);
            const responseChoice = el('select');
            responseChoice.setAttribute('aria-label', '规则返回的响应变体');
            enabledVariants.forEach(variant => {
              const option = el('option', variant.name + ' · HTTP ' + variant.status);
              option.value = variant.id;
              option.selected = variant.id === rule.response_variant_id;
              responseChoice.append(option);
            });
            responseChoice.value = resolveEnabledId(rule.response_variant_id);
            responseChoice.disabled = enabledVariants.length === 0;
            responseChoice.addEventListener('change', () => { rule.response_variant_id = responseChoice.value; });
            const controls = el('div', undefined, 'rule-controls');
            const up = el('button', '上移', 'secondary');
            up.type = 'button';
            up.disabled = ruleIndex === 0;
            up.addEventListener('click', () => {
              [draft[ruleIndex - 1], draft[ruleIndex]] = [draft[ruleIndex], draft[ruleIndex - 1]];
              refreshRequestRulePanel(route, '顺序已调整，记得保存');
            });
            const down = el('button', '下移', 'secondary');
            down.type = 'button';
            down.disabled = ruleIndex === draft.length - 1;
            down.addEventListener('click', () => {
              [draft[ruleIndex], draft[ruleIndex + 1]] = [draft[ruleIndex + 1], draft[ruleIndex]];
              refreshRequestRulePanel(route, '顺序已调整，记得保存');
            });
            const remove = el('button', '删除规则', 'secondary');
            remove.type = 'button';
            remove.addEventListener('click', () => {
              draft.splice(ruleIndex, 1);
              refreshRequestRulePanel(route, '规则已删除，记得保存');
            });
            controls.append(responseChoice, up, down, remove);
            card.append(head, controls);

            const conditions = el('div', undefined, 'rule-conditions');
            (rule.conditions || []).forEach((condition, conditionIndex) => {
              const row = el('div', undefined, 'rule-condition');
              const sourceChoice = el('select');
              sourceChoice.setAttribute('aria-label', '条件来源');
              conditionSources.forEach(([value, label]) => {
                const option = el('option', label);
                option.value = value;
                option.selected = condition.source === value;
                sourceChoice.append(option);
              });
              const key = el('input');
              key.type = 'text';
              key.maxLength = 200;
              key.placeholder = condition.source === 'json' ? '例如 account.state' : '条件名称';
              key.value = condition.key || '';
              key.setAttribute('aria-label', '条件名称或 JSON 路径');
              key.addEventListener('input', () => { condition.key = key.value; });
              const operation = el('select');
              operation.setAttribute('aria-label', '条件操作');
              [['equals', '等于'], ['exists', '存在'], ['missing', '不存在']].forEach(([value, label]) => {
                const option = el('option', label);
                option.value = value;
                option.selected = condition.op === value;
                operation.append(option);
              });
              const expected = el('input');
              expected.type = 'text';
              expected.placeholder = condition.source === 'method'
                ? '例如 GET、POST'
                : (condition.source === 'json' ? '比较值；JSON 数字或布尔值可直接输入' : '比较值');
              expected.value = condition.value === undefined ? '' : (typeof condition.value === 'string' ? condition.value : JSON.stringify(condition.value));
              expected.disabled = condition.source !== 'method' && condition.op !== 'equals';
              expected.setAttribute('aria-label', condition.source === 'method' ? 'HTTP 请求方法' : '条件比较值');
              expected.addEventListener('input', () => {
                if (condition.source !== 'json') condition.value = expected.value;
                else {
                  try { condition.value = JSON.parse(expected.value); }
                  catch (_) { condition.value = expected.value; }
                }
              });
              const updateConditionFields = () => {
                const isMethod = condition.source === 'method';
                key.hidden = isMethod;
                operation.hidden = isMethod;
                operation.disabled = isMethod;
                key.placeholder = condition.source === 'json' ? '例如 account.state' : '条件名称';
                expected.placeholder = isMethod
                  ? '例如 GET、POST'
                  : (condition.source === 'json' ? '比较值；JSON 数字或布尔值可直接输入' : '比较值');
                expected.setAttribute('aria-label', isMethod ? 'HTTP 请求方法' : '条件比较值');
                if (isMethod) {
                  delete condition.key;
                  condition.op = 'equals';
                  operation.value = 'equals';
                  expected.disabled = false;
                  condition.value = expected.value;
                } else {
                  if (condition.key === undefined) {
                    condition.key = '';
                    key.value = '';
                  }
                  operation.value = condition.op || 'equals';
                  expected.disabled = condition.op !== 'equals';
                }
              };
              sourceChoice.addEventListener('change', () => {
                condition.source = sourceChoice.value;
                if (condition.source !== 'method' && condition.op === 'equals') {
                  if (condition.source === 'json') {
                    try { condition.value = JSON.parse(expected.value); }
                    catch (_) { condition.value = expected.value; }
                  } else {
                    condition.value = expected.value;
                  }
                }
                updateConditionFields();
              });
              operation.addEventListener('change', () => {
                condition.op = operation.value;
                expected.disabled = operation.value !== 'equals';
              });
              updateConditionFields();
              const removeCondition = el('button', '删除');
              removeCondition.type = 'button';
              removeCondition.setAttribute('aria-label', '删除此条件');
              removeCondition.addEventListener('click', () => {
                rule.conditions.splice(conditionIndex, 1);
                refreshRequestRulePanel(route, '条件已删除，记得保存');
              });
              row.append(sourceChoice, key, operation, expected, removeCondition);
              conditions.append(row);
            });
            const addCondition = el('button', '添加条件', 'secondary');
            addCondition.type = 'button';
            addCondition.addEventListener('click', () => {
              if (!Array.isArray(rule.conditions)) rule.conditions = [];
              rule.conditions.push({ source: 'query', key: '', op: 'equals', value: '' });
              refreshRequestRulePanel(route, '条件已添加，填写条件后保存');
            });
            card.append(conditions, addCondition);
            ruleList.append(card);
          });
        };
        renderRules();
        panel.append(ruleList);

        const actions = el('div', undefined, 'rule-actions');
        const addRule = el('button', '新增规则', 'secondary');
        addRule.type = 'button';
        addRule.addEventListener('click', () => {
          let id = 'rule_' + Date.now().toString(36);
          while (draft.some(rule => rule.id === id)) id += 'x';
          draft.push({
            id,
            name: '规则 ' + (draft.length + 1),
            enabled: true,
            response_variant_id: variants[0] ? variants[0].id : '',
            conditions: [{ source: 'query', key: '', op: 'equals', value: '' }]
          });
          refreshRequestRulePanel(route, '新规则已添加，完成条件后保存');
        });
        const saveRules = el('button', '保存规则', 'send');
        saveRules.type = 'button';
        saveRules.addEventListener('click', async () => {
          if (!defaultResponseId) {
            status.textContent = '请先为此接口添加响应变体';
            status.className = 'rule-status error';
            return;
          }
          saveRules.disabled = true;
          status.textContent = '正在保存…';
          status.className = 'rule-status';
          try {
            const result = await requestResponseRuleApi({
              method: 'PUT',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({ route_id: routeId, rules: draft, default_response_id: defaultResponseId })
            });
            const current = requestRules.get(routeId) || {};
            requestRules.set(routeId, {
              ...current,
              configured: true,
              rules: result.rules || draft,
              selected: result.default_response_id || defaultResponseId
            });
            requestRuleDrafts.delete(routeId);
            if (responseVariants.has(routeId)) {
              responseVariants.set(routeId, { ...responseVariants.get(routeId), selected: defaultResponseId });
            }
            refreshRequestRulePanel(route, '规则和默认响应已保存');
            if (routes[active] === route && activeScenarioSelectionSync) activeScenarioSelectionSync();
            const variantPanel = document.querySelector('#response-variants');
            if (variantPanel && routes[active] === route) {
              variantPanel.replaceWith(renderResponseVariantPanel(route, '默认响应已同步'));
            }
            refreshOrderedPlaybackPanel(route, '规则和默认响应已保存');
          } catch (error) {
            status.textContent = '保存失败：' + error.message;
            status.className = 'rule-status error';
            saveRules.disabled = false;
          }
        });
        actions.append(addRule, saveRules);
        panel.append(actions);
        return panel;
      }

      function renderShareActions(method, path, query = {}) {
        const queryParams = new URLSearchParams();
        Object.entries(query || {}).forEach(([name, values]) => {
          (Array.isArray(values) ? values : [values]).forEach(value => queryParams.append(name, value));
        });
        const routePath = path + (queryParams.size ? '?' + queryParams.toString() : '');
        const sharePath = '/_mockdock/share?' + new URLSearchParams({
          method: method.toUpperCase(),
          path: routePath
        }).toString();
        const actions = el('div', undefined, 'actions');
        const openButton = el('button', '打开分享试调用页面', 'secondary');
        openButton.type = 'button';
        openButton.addEventListener('click', () => {
          window.open(sharePath, '_blank', 'noopener');
        });
        const copyButton = el('button', '复制分享链接', 'secondary');
        copyButton.type = 'button';
        const status = el('span', '', 'status');
        copyButton.addEventListener('click', async () => {
          try {
            await navigator.clipboard.writeText(window.location.origin + sharePath);
            status.textContent = '分享链接已复制';
            status.className = 'status';
          } catch (error) {
            status.textContent = '复制失败：' + error.message;
            status.className = 'status error';
          }
        });
        actions.append(openButton, copyButton, status);
        return actions;
      }

      function renderPostmanExportActions(routeIds, suggestedName) {
        const panel = el('details', undefined, 'postman-export');
        const summary = el('summary', '导出 Postman 集合');
        const nameInput = el('input');
        nameInput.type = 'text';
        nameInput.maxLength = 120;
        nameInput.value = suggestedName || 'Mockdock 接口集合';
        const baseUrlInput = el('input');
        baseUrlInput.type = 'url';
        baseUrlInput.value = window.location.origin;
        const includeResponses = el('input');
        includeResponses.type = 'checkbox';
        includeResponses.checked = true;
        const responseOption = el('label', undefined, 'postman-export-option');
        responseOption.append(includeResponses, document.createTextNode('包含响应示例'));
        const actions = el('div', undefined, 'actions');
        const exportButton = el('button', '下载 Postman 集合', 'secondary');
        exportButton.type = 'button';
        const status = el('span', '', 'status');
        status.setAttribute('role', 'status');
        actions.append(exportButton, status);
        panel.append(
          summary,
          field('集合名称', nameInput, ''),
          field('环境地址', baseUrlInput, '导出的请求将发往此地址'),
          responseOption,
          actions
        );

        exportButton.addEventListener('click', async () => {
          const name = nameInput.value.trim() || suggestedName || 'Mockdock 接口集合';
          const baseUrl = baseUrlInput.value.trim();
          if (!baseUrl) {
            status.textContent = '请填写有效的环境地址';
            status.className = 'status error';
            baseUrlInput.focus();
            return;
          }
          exportButton.disabled = true;
          status.textContent = '正在生成集合…';
          status.className = 'status';
          try {
            const payload = { collection_name: name, base_url: baseUrl, include_responses: includeResponses.checked };
            if (Array.isArray(routeIds) && routeIds.length) payload.route_ids = routeIds;
            const response = await fetch('/_mockdock/postman-export', {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify(payload)
            });
            let collection = {};
            try { collection = await response.json(); } catch (_) {}
            if (!response.ok) throw new Error(collection.error || ('HTTP ' + response.status));
            const blob = new Blob([JSON.stringify(collection, null, 2)], { type: 'application/json;charset=utf-8' });
            const downloadUrl = URL.createObjectURL(blob);
            const link = document.createElement('a');
            const fileName = name.replace(/[\\/:*?"<>|]+/g, '-').replace(/\s+/g, ' ').trim() || 'mockdock-collection';
            link.href = downloadUrl;
            link.download = fileName + '.postman_collection.json';
            link.click();
            setTimeout(() => URL.revokeObjectURL(downloadUrl), 1000);
            status.textContent = '集合已下载，可导入 Postman';
            status.className = 'status';
          } catch (error) {
            status.textContent = '导出失败：' + error.message;
            status.className = 'status error';
          } finally {
            exportButton.disabled = false;
          }
        });
        return panel;
      }

      function showRoute(index, requestRuleNotice = '') {
        active = index;
        const route = routes[index];
        activeRequestReplay = null;
        activeRouteHistoryRefresh = null;
        renderRoutes();
        detail.replaceChildren();
        const title = el('h1', route.operation.summary || route.path);
        const subtitle = el('p', route.method.toUpperCase() + ' ' + route.path + (route.operation.description ? ' · ' + route.operation.description : ''), 'subtitle');
        detail.append(
          title,
          subtitle,
          renderShareActions(route.method, route.path, route.match_query),
          renderPostmanExportActions([routeIdentity(route)], 'Mockdock - ' + route.method.toUpperCase() + ' ' + route.path)
        );
        detail.append(renderRouteDelayPanel(route));
        detail.append(renderResponseVariantPanel(route, responseVariantLoadError ? '读取响应变体配置失败：' + responseVariantLoadError : '', Boolean(responseVariantLoadError)));
        detail.append(renderOrderedPlaybackPanel(route));
        detail.append(renderRequestResponseRulesPanel(route, requestRuleNotice || (requestRuleLoadError ? '读取请求响应规则失败：' + requestRuleLoadError : ''), Boolean(requestRuleLoadError)));
        detail.append(renderStatefulScenarioPanel(route, statefulScenarioLoadError ? '读取状态读写配置失败：' + statefulScenarioLoadError : '', Boolean(statefulScenarioLoadError)));

        const scenarioSummary = el('section', undefined, 'scenario-summary');
        scenarioSummary.append(el('h2', '接口响应场景', 'section-title'));
        const detailScenarioSelect = el('select');
        detailScenarioSelect.id = 'detail-scenario-select';
        detailScenarioSelect.setAttribute('aria-label', '接口详情中的响应场景');
        const detailScenarioHint = el('p', '', 'scenario-description');
        scenarioSummary.append(field('查看场景', detailScenarioSelect, ''), detailScenarioHint);
        detail.append(scenarioSummary);

        detail.append(el('h2', '试请求', 'section-title'));

        const firstRequestGuide = el('section', undefined, 'first-request-guide');
        firstRequestGuide.append(
          el('h3', '第一次试请求？'),
          el('p', '先用当前接口的请求示例看看模拟响应：'),
          el('code', route.method.toUpperCase() + ' ' + route.path, 'first-request-endpoint'),
          el('p', '发送后可在试请求结果中查看响应，并在“实际收到的请求”中查看记录。')
        );
        const exampleSendButton = el('button', '发送示例请求', 'send');
        exampleSendButton.type = 'button';
        const firstRequestActions = el('div', undefined, 'first-request-actions');
        firstRequestActions.append(exampleSendButton);
        firstRequestGuide.append(firstRequestActions);
        detail.append(firstRequestGuide);

        const requestExample = route.request_examples || { parameters: [] };
        const targetUrlInput = el('input');
        targetUrlInput.type = 'url';
        targetUrlInput.id = 'request-target-url';
        targetUrlInput.className = 'request-target-url';
        targetUrlInput.value = window.location.origin + route.path;
        detail.append(field('目标地址', targetUrlInput, '发送前可修改目标环境'));

        const parameters = requestExample.parameters || [];
        const requestParameters = parameters.filter(parameter => ['path', 'query', 'header', 'cookie'].includes(parameter.in));
        const requestFields = el('div', undefined, 'request-fields');
        const inputs = [];
        requestParameters.forEach(parameter => {
          const input = el('input');
          input.type = 'text';
          input.dataset.location = parameter.in;
          input.dataset.name = parameter.name;
          input.value = displayValue(parameter.value);
          input.placeholder = parameter.required ? '必填' : '可选';
          inputs.push({ parameter, input });
          const marker = parameter.required ? '（必填）' : '';
          const labels = { path: '路径参数 ', query: '查询参数 ', header: '请求头 ', cookie: 'Cookie 参数 ' };
          const cookieHint = parameter.in === 'cookie' ? '复制请求会包含此 Cookie，浏览器试请求使用当前站点 Cookie' : '';
          requestFields.append(field(labels[parameter.in] + parameter.name, input, [marker, parameter.description, cookieHint].filter(Boolean).join(' · ')));
        });
        detail.append(requestFields);

        const extraQueryInput = el('textarea');
        extraQueryInput.id = 'request-extra-query';
        extraQueryInput.value = '{}';
        detail.append(field('额外查询参数 JSON', extraQueryInput, '填写 JSON 对象，数组值会作为重复参数发送'));

        const extraHeadersInput = el('textarea');
        extraHeadersInput.id = 'request-extra-headers';
        extraHeadersInput.value = '{}';
        detail.append(field('额外请求头 JSON', extraHeadersInput, '填写 JSON 对象'));

        const bodyMediaType = requestExample.body_media_type || 'application/json';
        const bodyInput = el('textarea');
        bodyInput.id = 'request-body-input';
        bodyInput.value = requestExample.body_text || '';
        const requestBody = route.operation.requestBody || {};
        const bodyRequired = requestExample.body_required ?? requestBody.required;
        detail.append(field('请求体 ' + bodyMediaType, bodyInput, bodyRequired ? '（必填）' : ''));

        const routeId = routeIdentity(route);
        const routeHistoryPanel = el('section', undefined, 'route-request-history');
        routeHistoryPanel.id = 'route-request-history';
        routeHistoryPanel.append(el('h2', '实际收到的请求', 'section-title'));
        const routeHistoryStatusFilter = el('select');
        routeHistoryStatusFilter.id = 'route-request-history-status-filter';
        routeHistoryStatusFilter.setAttribute('aria-label', '按响应状态筛选请求记录');
        const routeHistoryToolbar = el('div', undefined, 'actions');
        routeHistoryToolbar.append(field('响应状态', routeHistoryStatusFilter, ''));
        const routeHistoryList = el('div', undefined, 'request-log-list');
        routeHistoryList.id = 'route-request-history-list';
        routeHistoryPanel.append(routeHistoryToolbar, routeHistoryList);

        let selectedRouteHistoryStatus = 'all';
        const renderRouteHistory = () => {
          const routeRows = requestLogRows.filter(request =>
            request.route === route.path || (!request.route && request.path === route.path)
          );
          const statusCodes = [...new Set(routeRows.map(requestResponseStatus).filter(value => value !== null))]
            .sort((left, right) => left - right);
          const statusOptions = [['all', '全部状态'], ...statusCodes.map(value => ['status:' + value, 'HTTP ' + value])];
          routeHistoryStatusFilter.replaceChildren();
          statusOptions.forEach(([value, label]) => {
            const option = el('option', label);
            option.value = value;
            routeHistoryStatusFilter.append(option);
          });
          if (!statusOptions.some(([value]) => value === selectedRouteHistoryStatus)) selectedRouteHistoryStatus = 'all';
          routeHistoryStatusFilter.value = selectedRouteHistoryStatus;

          const expandedIds = new Set(
            [...routeHistoryList.querySelectorAll('.route-request-record[open]')].map(record => record.dataset.requestId)
          );
          const visibleRows = routeRows.filter(request => {
            if (selectedRouteHistoryStatus === 'all') return true;
            return requestResponseStatus(request) === Number(selectedRouteHistoryStatus.slice(7));
          });
          routeHistoryList.replaceChildren();
          if (!visibleRows.length) {
            routeHistoryList.append(el('div', '还没有收到此接口的请求。', 'empty'));
            return;
          }
          visibleRows.forEach(request => {
            const record = document.createElement('details');
            record.className = 'request-record route-request-record';
            record.dataset.requestId = String(request.id);
            record.open = expandedIds.has(String(request.id));
            const statusCode = requestResponseStatus(request);
            const originalResponse = requestHistoryResponse(request);
            const summary = document.createElement('summary');
            summary.append(
              el('span', request.method, 'method'),
              el('span', request.path, 'request-record-path'),
              el('span', statusCode === null ? '状态未知' : 'HTTP ' + statusCode,
                'request-record-response-status' + (statusCode !== null && statusCode >= 400 ? ' error' : '')),
              el('span', '响应耗时：' + requestLogResponseDuration(originalResponse), 'request-record-response-duration'),
              el('time', new Date(request.timestamp).toLocaleString(), 'request-record-time')
            );
            record.append(summary);
            const content = el('div', undefined, 'request-record-content');
            const addDetail = (title, value) => {
              const section = el('section', undefined, 'request-log-detail');
              section.append(el('h3', title), el('pre', formatRequestLogValue(value)));
              content.append(section);
            };
            addDetail('查询参数', request.query);
            addDetail('请求头', request.headers);
            addDetail('请求体', request.body);
            addDetail('响应状态', requestResponseStatus(request) === null ? '状态未知' : 'HTTP ' + requestResponseStatus(request));
            appendRequestHistoryResponse(content, '原始响应', originalResponse, '历史记录中没有保存响应体');
            if (request.ordered_playback_step !== undefined && request.ordered_playback_step !== null) {
              const playbackMode = request.ordered_playback_mode === 'loop' ? '循环播放' : '完成后保持最后一步';
              addDetail('顺序播放进度', '第 ' + request.ordered_playback_step + ' 步 / ' + request.ordered_playback_step_total
                + ' · 本步第 ' + request.ordered_playback_request_in_step + ' 次请求 · ' + playbackMode);
            }
            const replayAvailable = requestReplayRouteIndex(request) >= 0;
            const replayButton = el('button', replayAvailable ? '填入试请求' : '无对应接口', 'secondary request-log-replay');
            replayButton.type = 'button';
            replayButton.disabled = !replayAvailable;
            if (!replayAvailable) replayButton.title = '没有相同方法和路径的接口定义';
            replayButton.addEventListener('click', () => replayRequestInTryIt(request));
            appendRequestCurlPreview(content, request);
            content.append(replayButton);
            appendRequestRuleCapture(content, request);
            appendRequestHistoryDirectReplay(content, request);
            appendRequestHistoryEditor(content, request);
            record.append(content);
            routeHistoryList.append(record);
          });
        };
        routeHistoryStatusFilter.addEventListener('change', () => {
          selectedRouteHistoryStatus = routeHistoryStatusFilter.value;
          renderRouteHistory();
        });
        activeRouteHistoryRefresh = renderRouteHistory;
        renderRouteHistory();
        detail.append(routeHistoryPanel);

        const hasConfiguredRules = () => Boolean(requestRules.get(routeId)?.configured);
        let wasConfiguredRules = hasConfiguredRules();
        const initialPlaybackState = orderedPlaybackRoutes.get(routeId);
        const playbackIsConfigured = state => Boolean(
          state && (state.configured || state.enabled) && Array.isArray(state.steps) && state.steps.length
        );
        let wasPlaybackConfigured = playbackIsConfigured(initialPlaybackState);
        const extension = route.operation['x-mockdock-scenarios'] || {};
        const configuredScenarios = extension.scenarios;
        const rawScenarios = configuredScenarios && typeof configuredScenarios === 'object' && !Array.isArray(configuredScenarios)
          ? configuredScenarios
          : {};
        const scenarioStatus = scenario => {
          if (!scenario || typeof scenario !== 'object' || Array.isArray(scenario)) return null;
          let status = scenario.status === undefined ? 200 : scenario.status;
          if (typeof status === 'string' && /^\d+$/.test(status)) status = Number(status);
          return Number.isInteger(status) && status >= 100 && status <= 599 ? status : null;
        };
        const scenarioLatencyLabel = scenario => {
          if (scenario.latency_mode === 'random') {
            return ' · 随机延迟 ' + (scenario.latency_min_ms ?? 0) + '–' + (scenario.latency_max_ms ?? 0) + ' 毫秒';
          }
          return scenario.latency_ms ? ' · 延迟 ' + scenario.latency_ms + ' 毫秒' : '';
        };
        let savedVariants = responseVariants.get(routeId);
        let scenarios = new Map();
        if (savedVariants && Array.isArray(savedVariants.variants) && savedVariants.variants.length) {
          savedVariants.variants.forEach(variant => {
            const status = scenarioStatus(variant);
            if (status !== null) scenarios.set(String(variant.id), { ...variant, status });
          });
        } else {
          Object.keys(rawScenarios).forEach(name => {
            const status = scenarioStatus(rawScenarios[name]);
            if (status !== null) scenarios.set(name, { ...rawScenarios[name], id: name, name, enabled: true, latency_ms: 0, status });
          });
        }
        let allScenarioNames = Array.from(scenarios.keys());
        let scenarioNames = allScenarioNames.filter(name => scenarios.get(name).enabled !== false);
        const configuredDefaultName = savedVariants && savedVariants.selected != null
          ? String(savedVariants.selected)
          : (extension.default == null ? null : String(extension.default));
        let configuredDefault = configuredDefaultName !== null && scenarios.has(configuredDefaultName)
          ? configuredDefaultName
          : null;
        let openAPIDefaultName = 'default';
        if (scenarios.has(openAPIDefaultName)) {
          openAPIDefaultName = 'openapi-default';
          let suffix = 2;
          while (scenarios.has(openAPIDefaultName)) {
            openAPIDefaultName = 'openapi-default-' + suffix++;
          }
        }
        let hasOpenAPIDefault = !savedVariants && scenarioNames.length > 0 && !configuredDefault;
        const globalValue = route.document['x-mockdock-global-scenario'];
        const globalScenario = globalValue == null ? null : String(globalValue);
        let initialScenario = [globalScenario, configuredDefault].find(name => name && scenarioNames.includes(name));
        const scenarioSelect = el('select');
        scenarioSelect.id = 'scenario-select';
        scenarioSelect.setAttribute('aria-label', '响应场景');
        let baseScenarioValue = initialScenario || (hasOpenAPIDefault ? openAPIDefaultName : scenarioNames[0]);
        if (scenarioNames.length) {
          if (wasPlaybackConfigured || hasConfiguredRules()) {
            const automaticOption = el('option', wasPlaybackConfigured ? '按顺序播放' : '按请求规则和默认场景自动选择');
            automaticOption.value = '';
            scenarioSelect.append(automaticOption);
          }
          if (hasOpenAPIDefault) {
            const option = el('option', 'OpenAPI 默认响应');
            option.value = openAPIDefaultName;
            scenarioSelect.append(option);
          }
          allScenarioNames.forEach(name => {
            const scenario = scenarios.get(name);
            const disabledLabel = scenario.enabled === false ? ' · 已停用' : '';
            const option = el('option', (scenario.name || name) + ' · HTTP ' + scenario.status +
              scenarioLatencyLabel(scenario) +
              (scenario.description ? ' · ' + scenario.description : '') + disabledLabel);
            option.value = name;
            option.disabled = scenario.enabled === false;
            scenarioSelect.append(option);
          });
          scenarioSelect.value = wasPlaybackConfigured || hasConfiguredRules()
            ? ''
            : (initialScenario || baseScenarioValue);
        } else {
          scenarioSelect.append(el('option', '默认响应'));
          scenarioSelect.disabled = true;
        }
        Array.from(scenarioSelect.options).forEach(option => {
          detailScenarioSelect.append(option.cloneNode(true));
        });
        detailScenarioSelect.value = scenarioSelect.value;
        detailScenarioSelect.disabled = scenarioSelect.disabled;
        const scenarioField = field('响应场景', scenarioSelect, scenarioNames.length ? '' : '（此接口未配置具名场景）');
        const scenarioFieldLabel = scenarioField.querySelector('label');
        detail.append(scenarioField);
        const scenarioHint = el('p', '', 'scenario-hint');
        scenarioHint.setAttribute('aria-live', 'polite');
        const updateScenarioHint = () => {
          if (playbackIsConfigured(orderedPlaybackRoutes.get(routeId)) && scenarioSelect.value === '') {
            const message = '本次试请求将按顺序播放；真实请求会推进此路由的响应序列';
            scenarioHint.textContent = message;
            detailScenarioHint.textContent = message;
            return;
          }
          if (hasConfiguredRules() && scenarioSelect.value === '') {
            const message = '本次试请求将先按请求规则选择响应，未命中时使用默认场景';
            scenarioHint.textContent = message;
            detailScenarioHint.textContent = message;
            return;
          }
          const selected = hasOpenAPIDefault && scenarioSelect.value === openAPIDefaultName
            ? null
            : scenarios.get(scenarioSelect.value);
          if (!selected) {
            const message = hasOpenAPIDefault && scenarioSelect.value === openAPIDefaultName
              ? '使用 OpenAPI 文档中的默认响应'
              : '此接口未配置具名场景，将使用 OpenAPI 默认响应';
            scenarioHint.textContent = message;
            detailScenarioHint.textContent = message;
            return;
          }
          const status = selected.status || 200;
          const latency = scenarioLatencyLabel(selected);
          const description = selected.description ? ' · ' + selected.description : '';
          scenarioHint.textContent = '本次试请求将返回 HTTP ' + status + latency + description;
          detailScenarioHint.textContent = 'HTTP ' + status + latency + description + (configuredDefault === scenarioSelect.value ? ' · 接口默认场景' : '');
        };
        activeScenarioSelectionSync = (forcePlaybackSelection = false, selectDefaultScenario = false) => {
          if (routes[active] !== route) return;
          const selectionBeforeSync = scenarioSelect.value;
          savedVariants = responseVariants.get(routeId);
          scenarios = new Map();
          if (savedVariants && Array.isArray(savedVariants.variants) && savedVariants.variants.length) {
            savedVariants.variants.forEach(variant => {
              const status = scenarioStatus(variant);
              if (status !== null) scenarios.set(String(variant.id), { ...variant, status });
            });
          } else {
            Object.keys(rawScenarios).forEach(name => {
              const status = scenarioStatus(rawScenarios[name]);
              if (status !== null) scenarios.set(name, { ...rawScenarios[name], id: name, name, enabled: true, latency_ms: 0, status });
            });
          }
          allScenarioNames = Array.from(scenarios.keys());
          scenarioNames = allScenarioNames.filter(name => scenarios.get(name).enabled !== false);
          const latestDefaultName = savedVariants && savedVariants.selected != null
            ? String(savedVariants.selected)
            : (extension.default == null ? null : String(extension.default));
          configuredDefault = latestDefaultName !== null && scenarios.has(latestDefaultName)
            ? latestDefaultName
            : null;
          openAPIDefaultName = 'default';
          if (scenarios.has(openAPIDefaultName)) {
            openAPIDefaultName = 'openapi-default';
            let suffix = 2;
            while (scenarios.has(openAPIDefaultName)) openAPIDefaultName = 'openapi-default-' + suffix++;
          }
          hasOpenAPIDefault = !savedVariants && scenarioNames.length > 0 && !configuredDefault;
          initialScenario = [globalScenario, configuredDefault].find(name => name && scenarioNames.includes(name));
          baseScenarioValue = initialScenario || (hasOpenAPIDefault ? openAPIDefaultName : scenarioNames[0]);
          const playbackConfigured = playbackIsConfigured(orderedPlaybackRoutes.get(routeId));
          const rulesConfigured = hasConfiguredRules();
          const rulesJustConfigured = rulesConfigured && !wasConfiguredRules;
          const rulesJustCleared = !rulesConfigured && wasConfiguredRules;
          scenarioSelect.replaceChildren();
          if (scenarioNames.length) {
            if (playbackConfigured || rulesConfigured) {
              const automaticOption = el('option', playbackConfigured ? '按顺序播放' : '按请求规则和默认场景自动选择');
              automaticOption.value = '';
              scenarioSelect.append(automaticOption);
            }
            if (hasOpenAPIDefault) {
              const option = el('option', 'OpenAPI 默认响应');
              option.value = openAPIDefaultName;
              scenarioSelect.append(option);
            }
            allScenarioNames.forEach(name => {
              const scenario = scenarios.get(name);
              const disabledLabel = scenario.enabled === false ? ' · 已停用' : '';
              const option = el('option', (scenario.name || name) + ' · HTTP ' + scenario.status +
                scenarioLatencyLabel(scenario) +
                (scenario.description ? ' · ' + scenario.description : '') + disabledLabel);
              option.value = name;
              option.disabled = scenario.enabled === false;
              scenarioSelect.append(option);
            });
          } else {
            scenarioSelect.append(el('option', '默认响应'));
          }
          scenarioSelect.disabled = !scenarioNames.length;
          const requestedSelection = selectDefaultScenario
            ? ((playbackConfigured || rulesConfigured) ? '' : baseScenarioValue)
            : selectionBeforeSync;
          const requestedOption = Array.from(scenarioSelect.options).find(option => option.value === requestedSelection && !option.disabled);
          scenarioSelect.value = requestedOption ? requestedSelection : baseScenarioValue;
          if (!scenarioNames.length) scenarioSelect.value = '';
          scenarioFieldLabel.textContent = '响应场景' + (scenarioNames.length ? '' : ' （此接口未配置具名场景）');

          const playbackJustConfigured = playbackConfigured && !wasPlaybackConfigured;
          const playbackJustCleared = !playbackConfigured && wasPlaybackConfigured;
          if (scenarioNames.length && (forcePlaybackSelection || playbackJustConfigured || rulesJustConfigured)) {
            scenarioSelect.value = '';
          } else if ((playbackJustCleared || rulesJustCleared) && selectionBeforeSync === '' && !rulesConfigured && !playbackConfigured) {
            scenarioSelect.value = baseScenarioValue;
          } else if (!playbackConfigured && !rulesConfigured && scenarioSelect.value === '') {
            scenarioSelect.value = baseScenarioValue;
          }
          wasPlaybackConfigured = playbackConfigured;
          wasConfiguredRules = rulesConfigured;

          detailScenarioSelect.replaceChildren(...Array.from(scenarioSelect.options, option => option.cloneNode(true)));
          detailScenarioSelect.value = scenarioSelect.value;
          detailScenarioSelect.disabled = scenarioSelect.disabled;
          updateScenarioHint();
        };
        scenarioSelect.addEventListener('change', updateScenarioHint);
        detailScenarioSelect.addEventListener('change', () => {
          scenarioSelect.value = detailScenarioSelect.value;
          scenarioSelect.dispatchEvent(new Event('change'));
        });
        updateScenarioHint();
        detail.append(scenarioHint);

        const fillButton = el('button', '填入请求示例', 'secondary');
        fillButton.type = 'button';
        const copyButton = el('button', '复制请求', 'secondary');
        copyButton.type = 'button';
        const sendButton = el('button', '发送请求', 'send');
        sendButton.id = 'request-send-button';
        sendButton.type = 'button';
        const status = el('span', '请求尚未发送', 'status');
        const actions = el('div', undefined, 'actions');
        actions.append(fillButton, copyButton, sendButton, status);
        detail.append(actions);

        const codeExamplesSection = el('section', undefined, 'code-examples');
        codeExamplesSection.id = 'request-code-examples';
        const codeExamplesToolbar = el('div', undefined, 'code-example-toolbar');
        codeExamplesToolbar.append(el('h2', '调用代码示例', 'section-title'));
        const codeLanguage = el('select');
        codeLanguage.id = 'request-code-language';
        codeLanguage.setAttribute('aria-label', '代码示例语言');
        [['curl', 'cURL'], ['python', 'Python'], ['javascript', 'JavaScript']].forEach(([value, label]) => {
          const option = el('option', label);
          option.value = value;
          codeLanguage.append(option);
        });
        codeExamplesToolbar.append(codeLanguage);
        const codePreview = el('pre', '正在生成调用示例…', 'code-example-preview');
        codePreview.id = 'request-code-preview';
        codePreview.tabIndex = 0;
        const codeExampleActions = el('div', undefined, 'code-example-actions');
        const copyCurlExampleButton = el('button', '复制 cURL', 'secondary');
        copyCurlExampleButton.id = 'copy-curl-example';
        const copyPythonExampleButton = el('button', '复制 Python', 'secondary');
        copyPythonExampleButton.id = 'copy-python-example';
        const copyJavascriptExampleButton = el('button', '复制 JavaScript', 'secondary');
        copyJavascriptExampleButton.id = 'copy-javascript-example';
        const downloadCodeExampleButton = el('button', '下载示例', 'secondary');
        downloadCodeExampleButton.id = 'download-code-example';
        const codeExampleStatus = el('span', '正在生成调用示例…', 'status');
        codeExampleStatus.setAttribute('role', 'status');
        codeExampleActions.append(
          copyCurlExampleButton,
          copyPythonExampleButton,
          copyJavascriptExampleButton,
          downloadCodeExampleButton,
          codeExampleStatus
        );
        codeExamplesSection.append(codeExamplesToolbar, codePreview, codeExampleActions);
        detail.append(codeExamplesSection);

        fillButton.addEventListener('click', () => {
          inputs.forEach(({ parameter, input }) => {
            input.value = displayValue(parameter.value);
          });
          if (bodyInput) bodyInput.value = requestExample.body_text || '';
          refreshCodeExamples();
          updateRequestStatus('已填入 OpenAPI 请求示例');
          status.className = '';
        });

        let replayingRecordedRequest = false;

        function extraObjectValue(input, label) {
          let value;
          try {
            value = JSON.parse(input.value || '{}');
          } catch (_) {
            throw new Error(label + '必须是有效 JSON 对象');
          }
          if (!value || Array.isArray(value) || typeof value !== 'object') {
            throw new Error(label + '必须是 JSON 对象');
          }
          return value;
        }

        function appendExtraQuery(query, values) {
          Object.entries(values).forEach(([name, value]) => {
            const items = Array.isArray(value) ? value : [value];
            items.forEach(item => {
              if (item === undefined) return;
              const text = item === null
                ? ''
                : (typeof item === 'object' ? JSON.stringify(item) : String(item));
              query.append(name, text);
            });
          });
        }

        function currentRequest() {
          const target = new URL(targetUrlInput.value.trim() || route.path, window.location.href);
          let path = target.pathname || route.path;
          const query = new URLSearchParams();
          const options = { method: route.method.toUpperCase(), headers: {} };
          const cookies = [];
          target.searchParams.forEach((value, name) => query.append(name, value));
          if (bodyInput && bodyInput.value.trim()) {
            options.headers['Content-Type'] = bodyMediaType;
            options.body = bodyInput.value;
          }
          inputs.forEach(({ parameter, input }) => {
            const value = parameterValue(parameter, input);
            if (value === '') return;
            if (parameter.in === 'path') {
              const replacement = pathParameterValue(parameter, value);
              const placeholder = '{' + parameter.name + '}';
              path = path.split(placeholder).join(replacement);
              path = path.split(encodeURIComponent(placeholder)).join(replacement);
            } else if (parameter.in === 'query') {
              queryEntries(parameter, value).forEach(([name, item]) => query.append(name, item));
            } else if (parameter.in === 'header') {
              options.headers[parameter.name] = simpleParameterValue(parameter, value);
            } else if (parameter.in === 'cookie') {
              queryEntries(parameter, value).forEach(([name, item]) => cookies.push(name + '=' + item));
            }
          });
          appendExtraQuery(query, extraObjectValue(extraQueryInput, '额外查询参数'));
          Object.entries(extraObjectValue(extraHeadersInput, '额外请求头')).forEach(([name, value]) => {
            if (value === null || value === undefined) return;
            const existing = Object.keys(options.headers).find(key => key.toLowerCase() === name.toLowerCase());
            if (existing) delete options.headers[existing];
            options.headers[name] = Array.isArray(value)
              ? value.map(item => item === null ? '' : String(item)).join(', ')
              : (typeof value === 'object' ? JSON.stringify(value) : String(value));
          });
          if (!replayingRecordedRequest && scenarioNames.length && scenarioSelect.value) {
            query.set('__scenario', scenarioSelect.value);
          }
          target.pathname = path;
          target.search = query.toString();
          return { url: target.href, options, cookie: cookies.join('; ') };
        }

        activeRequestReplay = request => {
          targetUrlInput.value = new URL(request.path || route.path, window.location.origin).href;
          inputs.forEach(({ parameter, input }) => {
            if (parameter.in === 'query' || parameter.in === 'header') input.value = '';
          });
          extraQueryInput.value = JSON.stringify(request.query || {}, null, 2);
          extraHeadersInput.value = JSON.stringify(request.headers || {}, null, 2);
          bodyInput.value = request.body === null || request.body === undefined
            ? ''
            : (typeof request.body === 'string' ? request.body : JSON.stringify(request.body, null, 2));
          replayingRecordedRequest = true;
          refreshCodeExamples();
          updateRequestStatus('已填入实际请求，可编辑后发送');
          status.className = '';
        }

        let generatedCodeExamples = null;
        let codeExampleRevision = 0;
        const codeExampleButtons = [
          copyCurlExampleButton,
          copyPythonExampleButton,
          copyJavascriptExampleButton,
          downloadCodeExampleButton
        ];

        function showSelectedCodeExample() {
          codePreview.textContent = generatedCodeExamples
            ? generatedCodeExamples[codeLanguage.value]
            : '正在生成调用示例…';
        }

        async function refreshCodeExamples() {
          const revision = ++codeExampleRevision;
          generatedCodeExamples = null;
          codeExampleButtons.forEach(button => { button.disabled = true; });
          codePreview.textContent = '正在生成调用示例…';
          codeExampleStatus.textContent = '正在生成调用示例…';
          codeExampleStatus.className = 'status';
          const request = currentRequest();
          const headers = { ...request.options.headers };
          if (request.cookie) {
            const cookieHeader = Object.keys(headers).find(name => name.toLowerCase() === 'cookie');
            headers.Cookie = [cookieHeader ? headers[cookieHeader] : '', request.cookie].filter(Boolean).join('; ');
            if (cookieHeader && cookieHeader !== 'Cookie') delete headers[cookieHeader];
          }
          const payload = {
            method: request.options.method,
            url: request.url,
            headers
          };
          if (request.options.body !== undefined) payload.body = request.options.body;
          try {
            const response = await fetch('/_mockdock/code-examples', {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify(payload)
            });
            const result = await response.json();
            if (!response.ok) throw new Error(result.error || ('HTTP ' + response.status));
            if (revision !== codeExampleRevision) return;
            generatedCodeExamples = result.examples;
            showSelectedCodeExample();
            codeExampleButtons.forEach(button => { button.disabled = false; });
            codeExampleStatus.textContent = '示例已更新';
          } catch (error) {
            if (revision !== codeExampleRevision) return;
            codePreview.textContent = '无法生成调用示例';
            codeExampleStatus.textContent = '生成失败：' + error.message;
            codeExampleStatus.className = 'status error';
          }
        }

        async function copyCodeExample(language) {
          if (!generatedCodeExamples) return;
          try {
            await navigator.clipboard.writeText(generatedCodeExamples[language]);
            codeExampleStatus.textContent = language === 'curl'
              ? 'cURL 示例已复制'
              : language === 'python' ? 'Python 示例已复制' : 'JavaScript 示例已复制';
            codeExampleStatus.className = 'status';
          } catch (error) {
            codeExampleStatus.textContent = '复制失败：' + error.message;
            codeExampleStatus.className = 'status error';
          }
        }

        function downloadCodeExample() {
          if (!generatedCodeExamples) return;
          const blob = new Blob([generatedCodeExamples[codeLanguage.value]], { type: 'text/plain;charset=utf-8' });
          const downloadUrl = URL.createObjectURL(blob);
          const link = document.createElement('a');
          const routeName = (route.operation.operationId || route.method + '-' + route.path)
            .replace(/[\\/:*?"<>|{}]+/g, '-')
            .replace(/-+/g, '-')
            .replace(/^-|-$/g, '');
          link.href = downloadUrl;
          link.download = 'mockdock-' + (routeName || 'request') + '-' + codeLanguage.value + '.txt';
          link.click();
          setTimeout(() => URL.revokeObjectURL(downloadUrl), 1000);
          codeExampleStatus.textContent = '示例文件已下载';
          codeExampleStatus.className = 'status';
        }

        codeLanguage.addEventListener('change', showSelectedCodeExample);
        copyCurlExampleButton.addEventListener('click', () => copyCodeExample('curl'));
        copyPythonExampleButton.addEventListener('click', () => copyCodeExample('python'));
        copyJavascriptExampleButton.addEventListener('click', () => copyCodeExample('javascript'));
        downloadCodeExampleButton.addEventListener('click', downloadCodeExample);
        inputs.forEach(({ input }) => input.addEventListener('input', refreshCodeExamples));
        [targetUrlInput, extraQueryInput, extraHeadersInput, bodyInput].forEach(input => {
          if (input) input.addEventListener('input', refreshCodeExamples);
        });
        scenarioSelect.addEventListener('change', refreshCodeExamples);
        refreshCodeExamples();

        copyButton.addEventListener('click', async () => {
          try {
            const request = currentRequest();
            const lines = ['curl -X ' + shellQuote(request.options.method) + ' ' + shellQuote(request.url)];
            Object.entries(request.options.headers).forEach(([name, value]) => lines.push('  -H ' + shellQuote(name + ': ' + value)));
            if (request.cookie) lines.push('  -b ' + shellQuote(request.cookie));
            if (request.options.body !== undefined) lines.push('  --data-raw ' + shellQuote(request.options.body));
            await navigator.clipboard.writeText(lines.join(' \\\n'));
            updateRequestStatus('请求内容已复制');
            status.className = '';
          } catch (error) {
            updateRequestStatus('复制失败：' + error.message);
            status.className = 'error';
          }
        });

        function selectedScenarioName() {
          if (!scenarioNames.length) return '默认响应';
          if (playbackIsConfigured(orderedPlaybackRoutes.get(routeId)) && scenarioSelect.value === '') return '按顺序播放';
          if (hasConfiguredRules() && scenarioSelect.value === '') return '自动选择请求规则或默认场景';
          if (hasOpenAPIDefault && scenarioSelect.value === openAPIDefaultName) return 'OpenAPI 默认响应';
          return scenarioSelect.value;
        }

        function updateRequestStatus(message) {
          status.textContent = message + '（场景：' + selectedScenarioName() + '）';
        }

        updateRequestStatus('请求尚未发送');
        const response = el('section', undefined, 'response');
        const responseHead = el('div', undefined, 'response-head');
        const responseStatus = el('span', '响应结果', '');
        responseStatus.id = 'response-status';
        const duration = el('span', '', 'hint');
        duration.setAttribute('aria-label', '试请求实际耗时');
        responseHead.append(responseStatus, duration);
        const ruleOutcome = el('div', '等待请求结果', 'response-rule-info');
        const responseBody = el('pre', '等待请求');
        response.append(responseHead, ruleOutcome, responseBody);
        detail.append(response);

        detail.append(renderResponseTemplatePanel(
          route,
          requestExample,
          bodyMediaType,
          currentRequest,
          scenarioSelect
        ));

        async function sendRequest() {
          let request;
          try {
            request = currentRequest();
          } catch (error) {
            updateRequestStatus('请求配置无效');
            responseStatus.textContent = '请求无效';
            responseStatus.className = 'error';
            responseBody.textContent = error.message;
            status.className = 'error';
            return;
          }
          sendButton.disabled = true;
          scenarioSelect.disabled = true;
          detailScenarioSelect.disabled = true;
          updateRequestStatus('正在发送…');
          status.className = '';
          responseStatus.textContent = '请求中';
          duration.textContent = '等待响应…';
          ruleOutcome.textContent = '等待请求结果';
          responseBody.textContent = '';
          const started = performance.now();
          try {
            const result = await fetch(request.url, request.options);
            const text = await result.text();
            let display = text;
            try { display = JSON.stringify(JSON.parse(text), null, 2); } catch (_) {}
            const decodeHeader = value => {
              if (!value) return '';
              try { return decodeURIComponent(value); } catch (_) { return value; }
            };
            const matchedRule = decodeHeader(result.headers.get('X-Mockdock-Matched-Rule'));
            const matchSource = decodeHeader(result.headers.get('X-Mockdock-Match-Source'));
            const responseName = decodeHeader(result.headers.get('X-Mockdock-Response-Name'));
            const matchedScenario = decodeHeader(result.headers.get('X-Mockdock-Scenario-Name'));
            const matchedScenarioId = decodeHeader(result.headers.get('X-Mockdock-Scenario-Id'));
            const ruleId = decodeHeader(result.headers.get('X-Mockdock-Matched-Rule-Id'));
            const sourceLabel = {
              rule: '命中规则', default: hasConfiguredRules() ? '未命中规则，使用默认响应' : '使用默认响应',
              explicit: '使用显式选择的响应', sequence: '使用顺序播放响应'
            }[matchSource];
            ruleOutcome.textContent = (sourceLabel || (matchedRule ? '命中规则' : '命中响应')) +
              (matchedRule ? '：' + matchedRule + (ruleId ? '（规则 ID：' + ruleId + '）' : '') : '') +
              (matchedScenario
                ? ' · 命中场景：' + matchedScenario + (matchedScenarioId && matchedScenarioId !== matchedScenario ? '（' + matchedScenarioId + '）' : '')
                : ' · 响应场景：' + selectedScenarioName()) +
              (responseName && responseName !== matchedScenario ? ' · 返回响应：' + responseName : '');
            responseStatus.textContent = result.status + ' ' + result.statusText;
            responseStatus.className = result.ok ? '' : 'error';
            responseBody.textContent = display || '(空响应)';
            updateRequestStatus('已完成');
          } catch (error) {
            responseStatus.textContent = '请求失败';
            responseStatus.className = 'error';
            responseBody.textContent = error.message;
            updateRequestStatus('无法连接到本地模拟服务');
            status.className = 'error';
          } finally {
            duration.textContent = '耗时 ' + Math.round(performance.now() - started) + ' 毫秒';
            sendButton.disabled = false;
            sendButton.textContent = '重新发送请求';
            scenarioSelect.disabled = !scenarioNames.length;
            detailScenarioSelect.disabled = !scenarioNames.length;
          }
        }

        sendButton.addEventListener('click', sendRequest);
        exampleSendButton.addEventListener('click', () => {
          fillButton.click();
          sendRequest();
        });
        scenarioSelect.addEventListener('change', () => {
          replayingRecordedRequest = false;
          sendRequest();
        });
      }

      function editorStep(step = {}, number = sequenceDraft.length + 1) {
        return {
          id: step.id || 'step_' + number,
          name: step.name || '',
          method: (step.method || 'GET').toUpperCase(),
          path: step.path || (routes[0] && routes[0].path) || '/',
          headersText: JSON.stringify(step.headers || {}, null, 2),
          queryText: JSON.stringify(step.query || {}, null, 2),
          bodyText: step.body === undefined ? '' : JSON.stringify(step.body, null, 2),
          scenario: step.scenario || ''
        };
      }

      function parseEditorSteps() {
        return sequenceDraft.map((step, index) => {
          const parseObject = (value, label) => {
            const parsed = JSON.parse(value || '{}');
            if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) {
              throw new Error('第 ' + (index + 1) + ' 步的' + label + '必须是 JSON 对象');
            }
            return parsed;
          };
          return {
            id: step.id.trim(), name: step.name.trim(), method: step.method,
            path: step.path.trim(), headers: parseObject(step.headersText, '请求头'),
            query: parseObject(step.queryText, '查询参数'),
            body: JSON.parse(step.bodyText.trim() ? step.bodyText : 'null'), scenario: step.scenario.trim()
          };
        });
      }

      function renderSequenceSteps() {
        sequenceSteps.replaceChildren();
        if (!sequenceDraft.length) {
          sequenceSteps.append(el('div', '请添加接口步骤，或导入一个流程 JSON 文件。', 'empty'));
          return;
        }
        sequenceDraft.forEach((step, index) => {
          const card = el('section', undefined, 'step-card');
          const title = el('div', undefined, 'step-title');
          title.append(el('span', '步骤 ' + (index + 1)));
          const controls = el('div', undefined, 'step-actions');
          [['上移', -1], ['下移', 1]].forEach(([label, offset]) => {
            const button = el('button', label);
            button.type = 'button';
            button.disabled = index + offset < 0 || index + offset >= sequenceDraft.length;
            button.addEventListener('click', () => {
              [sequenceDraft[index], sequenceDraft[index + offset]] = [sequenceDraft[index + offset], sequenceDraft[index]];
              renderSequenceSteps();
            });
            controls.append(button);
          });
          const remove = el('button', '删除');
          remove.type = 'button';
          remove.addEventListener('click', () => {
            sequenceDraft.splice(index, 1);
            renderSequenceSteps();
          });
          controls.append(remove);
          title.append(controls);
          card.append(title);

          const fields = el('div', undefined, 'step-fields');
          const addInput = (labelText, property, value, options) => {
            const input = options && options.select ? el('select') : el('input');
            if (options && options.select) {
              options.select.forEach(method => {
                const option = el('option', method);
                option.value = method;
                input.append(option);
              });
              input.value = value;
            } else {
              input.type = 'text';
              input.value = value;
            }
            input.addEventListener('input', () => { step[property] = input.value; });
            fields.append(field(labelText, input));
            return input;
          };
          addInput('步骤 ID', 'id', step.id);
          addInput('步骤名称', 'name', step.name);
          addInput('请求方法', 'method', step.method, { select: methods.map(method => method.toUpperCase()) });
          addInput('请求路径', 'path', step.path);
          addInput('场景名称', 'scenario', step.scenario);
          [['请求头 JSON', 'headersText'], ['查询参数 JSON', 'queryText'], ['请求体 JSON', 'bodyText']].forEach(([labelText, property]) => {
            const textarea = el('textarea');
            textarea.value = step[property];
            textarea.addEventListener('input', () => { step[property] = textarea.value; });
            const wrapper = field(labelText, textarea);
            wrapper.classList.add('wide');
            fields.append(wrapper);
          });
          card.append(fields);
          sequenceSteps.append(card);
        });
      }

      function fillSequence(sequence) {
        sequenceName.value = sequence.name || '新建流程';
        sequenceDraft = (sequence.steps || []).map((step, index) => editorStep(step, index + 1));
        sequenceStatus.textContent = '';
        sequenceResults.replaceChildren();
        renderSequenceSteps();
      }

      function showSequenceResults(result) {
        sequenceResults.replaceChildren(el('h2', '执行结果'));
        (result.steps || []).forEach((item, index) => {
          const response = item.response || {};
          const title = (item.name || item.id || '步骤 ' + (index + 1)) + ' · ' + (item.error ? '失败' : response.status || '完成');
          const card = el('details', undefined, 'sequence-result');
          card.open = Boolean(item.error) || index === 0;
          card.append(el('summary', (index + 1) + '. ' + title));
          const content = el('div', undefined, 'sequence-result-content');
          const requestPanel = el('div');
          requestPanel.append(el('p', '实际请求', 'result-label'));
          requestPanel.append(el('pre', JSON.stringify(item.request || {}, null, 2)));
          const responsePanel = el('div');
          responsePanel.append(el('p', item.error ? '错误' : '响应', 'result-label'));
          responsePanel.append(el('pre', JSON.stringify(item.error ? { error: item.error, response } : response, null, 2)));
          content.append(requestPanel, responsePanel);
          card.append(content);
          sequenceResults.append(card);
        });
      }

      async function loadSavedSequences(selectedName) {
        const response = await fetch('/_mockdock/sequences');
        if (!response.ok) throw new Error('HTTP ' + response.status);
        const data = await response.json();
        savedSequences = data.sequences || [];
        const select = document.querySelector('#saved-sequences');
        select.replaceChildren(el('option', '选择已保存流程'));
        select.firstChild.value = '';
        savedSequences.forEach((sequence, index) => {
          const option = el('option', sequence.name || '流程 ' + (index + 1));
          option.value = String(index);
          select.append(option);
        });
        if (selectedName) {
          const selectedIndex = savedSequences.findIndex(sequence => sequence.name === selectedName);
          if (selectedIndex >= 0) select.value = String(selectedIndex);
        }
      }

      document.querySelector('#add-step').addEventListener('click', () => {
        const usedIds = new Set(sequenceDraft.map(step => step.id));
        let stepNumber = sequenceDraft.length + 1;
        while (usedIds.has('step_' + stepNumber)) stepNumber += 1;
        sequenceDraft.push(editorStep({ id: 'step_' + stepNumber, name: '新步骤' }));
        renderSequenceSteps();
      });
      document.querySelector('#saved-sequences').addEventListener('change', event => {
        if (!event.target.value) return;
        const sequence = savedSequences[Number(event.target.value)];
        if (sequence) fillSequence(sequence);
      });
      document.querySelector('#import-sequence').addEventListener('click', () => document.querySelector('#sequence-file').click());
      document.querySelector('#sequence-file').addEventListener('change', async event => {
        const file = event.target.files[0];
        if (!file) return;
        try {
          const imported = JSON.parse(await file.text());
          const sequence = imported.sequence || imported;
          if (!Array.isArray(sequence.steps)) throw new Error('文件中缺少 steps 数组');
          fillSequence(sequence);
          sequenceStatus.textContent = '已导入 ' + file.name;
          sequenceStatus.className = '';
        } catch (error) {
          sequenceStatus.textContent = '导入失败：' + error.message;
          sequenceStatus.className = 'error';
        } finally {
          event.target.value = '';
        }
      });
      document.querySelector('#save-sequence').addEventListener('click', async event => {
        const button = event.currentTarget;
        button.disabled = true;
        try {
          const sequence = { name: sequenceName.value.trim(), steps: parseEditorSteps() };
          if (!sequence.name) throw new Error('请填写流程名称');
          const response = await fetch('/_mockdock/sequences', {
            method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(sequence)
          });
          const data = await response.json();
          if (!response.ok) throw new Error(data.error || 'HTTP ' + response.status);
          const saved = data.sequence || sequence;
          fillSequence(saved);
          await loadSavedSequences(saved.name);
          sequenceStatus.textContent = '已保存流程';
          sequenceStatus.className = '';
        } catch (error) {
          sequenceStatus.textContent = '保存失败：' + error.message;
          sequenceStatus.className = 'error';
        } finally {
          button.disabled = false;
        }
      });
      document.querySelector('#run-sequence').addEventListener('click', async event => {
        const button = event.currentTarget;
        button.disabled = true;
        sequenceStatus.textContent = '正在按顺序执行…';
        sequenceStatus.className = '';
        sequenceResults.replaceChildren();
        try {
          const steps = parseEditorSteps();
          const response = await fetch('/_mockdock/run-sequence', {
            method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ steps })
          });
          const result = await response.json();
          if (!response.ok) throw new Error(result.error || 'HTTP ' + response.status);
          showSequenceResults(result);
          sequenceStatus.textContent = (result.steps || []).some(item => item.error) ? '流程执行中有步骤失败' : '流程执行完成';
          sequenceStatus.className = (result.steps || []).some(item => item.error) ? 'error' : '';
        } catch (error) {
          sequenceStatus.textContent = '流程执行失败：' + error.message;
          sequenceStatus.className = 'error';
        } finally {
          button.disabled = false;
        }
      });
      sequenceDraft.push(editorStep({ id: 'step_1', name: '步骤 1' }));
      renderSequenceSteps();

      async function loadDocument() {
        try {
          const [documentResponse, routesResponse] = await Promise.all([
            fetch('/__mockdock/openapi'),
            fetch('/_mockdock/routes')
          ]);
          if (!documentResponse.ok) throw new Error('HTTP ' + documentResponse.status);
          if (!routesResponse.ok) throw new Error('HTTP ' + routesResponse.status);
          const document = await documentResponse.json();
          const examples = await routesResponse.json();
          try {
            const variantResult = await responseVariantApi('/_mockdock/response-variants');
            responseVariants = new Map((variantResult.routes || []).map(route => [route.id, route]));
            responseVariantLoadError = '';
          } catch (error) {
            responseVariantLoadError = error.message;
          }
          try {
            await refreshRouteDelays();
          } catch (error) {
            routeDelayLoadError = error.message;
          }
          try {
            const ruleResult = await requestResponseRuleApi();
            requestRules = new Map((ruleResult.routes || []).map(route => [route.id, route]));
            requestRuleDrafts.clear();
            requestRuleLoadError = '';
          } catch (error) {
            requestRuleLoadError = error.message;
          }
          try {
            const statefulResult = await statefulScenarioApi();
            statefulScenarios = new Map((statefulResult.routes || []).map(route => [route.id, route]));
            statefulScenarioLoadError = '';
          } catch (error) {
            statefulScenarioLoadError = error.message;
          }
          await refreshResponseTemplates();
          const byRoute = new Map(examples.routes.map(route => [route.method + ' ' + route.path, route.request_examples]));
          activeDocument = document;
          if (globalScenarioState) activeDocument['x-mockdock-global-scenario'] = globalScenarioState.scenario;
          documentRoutes = [];
          Object.entries(document.paths || {}).forEach(([path, pathItem]) => {
            methods.forEach(method => {
              const operation = pathItem[method];
              if (operation) documentRoutes.push({ document, path, method, operation, request_examples: byRoute.get(method.toUpperCase() + ' ' + path) });
            });
          });
          refreshServiceRoutes(examples.routes || []);
          await refreshOrderedPlaybackStatus(true);
          if (documentRoutes.length && sequenceDraft.length === 1 && sequenceDraft[0].path === '/') {
            sequenceDraft[0].path = documentRoutes[0].path;
            sequenceDraft[0].method = documentRoutes[0].method.toUpperCase();
            renderSequenceSteps();
          }
          if (routes.length) {
            const firstImported = routes.findIndex(route => route.isOpenApiImport);
            showRoute(firstImported >= 0 ? firstImported : 0);
          }
        } catch (error) {
          routeList.replaceChildren(el('div', 'OpenAPI 文档读取失败：' + error.message, 'empty error'));
          detail.replaceChildren(el('div', '请确认模拟服务已启动并提供 /__mockdock/openapi。', 'empty'));
        }
      }
      document.querySelector('#save-webhook').addEventListener('click', async () => {
        const button = document.querySelector('#save-webhook');
        const status = document.querySelector('#webhook-config-status');
        const url = document.querySelector('#webhook-url').value.trim();
        button.disabled = true;
        try {
          const result = await webhookApi('/_mockdock/webhook/config', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ url }) });
          webhookConfig = result.config || result;
          status.textContent = webhookConfig.url ? '配置已保存：' + webhookConfig.url : '已清除回调地址';
          status.className = 'hint';
        } catch (error) {
          status.textContent = '保存失败：' + error.message;
          status.className = 'hint error';
        } finally { button.disabled = false; }
      });
      document.querySelector('#save-playground-config').addEventListener('click', async () => {
        const button = document.querySelector('#save-playground-config');
        const status = document.querySelector('#playground-config-status');
        button.disabled = true;
        try {
          playgroundConfig = await webhookApi('/_mockdock/webhook/playground/config', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ url: document.querySelector('#playground-url').value.trim() })
          });
          status.textContent = playgroundConfig.url ? '接收地址已保存：' + playgroundConfig.url : '已清除接收地址';
          status.className = 'playground-status';
        } catch (error) {
          status.textContent = '保存失败：' + error.message;
          status.className = 'playground-status error';
        } finally { button.disabled = false; }
      });
      document.querySelector('#send-playground-event').addEventListener('click', async () => {
        const button = document.querySelector('#send-playground-event');
        const status = document.querySelector('#playground-editor-status');
        try {
          const event = playgroundEditorValue();
          button.disabled = true;
          button.textContent = '正在发送…';
          status.textContent = '';
          const result = await webhookApi('/_mockdock/webhook/playground/events', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(event)
          });
          selectedPlaygroundEventId = result.id;
          await refreshPlaygroundEvents();
          status.textContent = '事件已发送，接收端返回 HTTP ' + (result.response_status || '无响应');
          status.className = 'playground-status';
        } catch (error) {
          status.textContent = '发送失败：' + error.message;
          status.className = 'playground-status error';
        } finally {
          button.disabled = false;
          button.textContent = '发送事件';
        }
      });
      document.querySelector('#save-playground-payload').addEventListener('click', () => {
        const status = document.querySelector('#playground-editor-status');
        const name = document.querySelector('#saved-playground-name').value.trim();
        if (!name) {
          status.textContent = '请填写常用载荷名称';
          status.className = 'playground-status error';
          return;
        }
        try {
          const event = playgroundEditorValue();
          const saved = savedPlaygroundPayloads();
          const existing = saved.find(item => item.name === name);
          const item = {
            id: existing ? existing.id : (crypto.randomUUID ? crypto.randomUUID() : String(Date.now())),
            name,
            ...event
          };
          const next = existing ? saved.map(entry => entry.id === existing.id ? item : entry) : [...saved, item];
          localStorage.setItem('mockdock.webhook-playground.payloads', JSON.stringify(next));
          renderSavedPlaygroundPayloads(item.id);
          status.textContent = '常用载荷已保存';
          status.className = 'playground-status';
        } catch (error) {
          status.textContent = '保存失败：' + error.message;
          status.className = 'playground-status error';
        }
      });
      document.querySelector('#delete-playground-payload').addEventListener('click', () => {
        const select = document.querySelector('#saved-playground-payloads');
        const status = document.querySelector('#playground-editor-status');
        const saved = savedPlaygroundPayloads();
        const next = saved.filter(item => item.id !== select.value);
        if (next.length === saved.length) {
          status.textContent = '请先选择要删除的常用载荷';
          status.className = 'playground-status error';
          return;
        }
        localStorage.setItem('mockdock.webhook-playground.payloads', JSON.stringify(next));
        renderSavedPlaygroundPayloads();
        status.textContent = '常用载荷已删除';
        status.className = 'playground-status';
      });
      document.querySelector('#saved-playground-payloads').addEventListener('change', event => {
        const saved = savedPlaygroundPayloads().find(item => item.id === event.target.value);
        if (!saved) return;
        document.querySelector('#saved-playground-name').value = saved.name;
        document.querySelector('#playground-event-name').value = saved.event_name;
        document.querySelector('#playground-headers').value = JSON.stringify(saved.headers, null, 2);
        document.querySelector('#playground-payload').value = JSON.stringify(saved.payload, null, 2);
        const status = document.querySelector('#playground-editor-status');
        status.textContent = '已载入常用载荷，可继续编辑';
        status.className = 'playground-status';
      });
      renderSavedPlaygroundPayloads();
      loadGlobalScenario();
      loadDocument();
      loadWebhookConfig();
      refreshWebhookEvents();
      setInterval(refreshWebhookEvents, 3000);
    })();
  </script>
</body>
</html>'''
