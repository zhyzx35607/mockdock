"""Standalone read-only API catalog with real Mockdock requests."""


def render_api_console_page() -> str:
    """Return the self-contained Chinese API catalog page."""
    return _PAGE


_PAGE = r'''<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Mock 接口说明 | Mockdock</title>
  <style>
    :root { color-scheme: light; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "Microsoft YaHei", sans-serif; color: #263642; background: #f4f7f8; }
    * { box-sizing: border-box; }
    body { margin: 0; padding: 28px 18px 48px; }
    main { max-width: 1040px; margin: 0 auto; }
    header { margin: 0 0 20px; }
    h1 { margin: 0 0 6px; font-size: 23px; font-weight: 680; }
    header p, .subtle, .route-summary, .help { color: #70808e; font-size: 13px; line-height: 1.6; }
    header p { margin: 0; }
    #catalog-status { margin-top: 13px; color: #70808e; font-size: 13px; }
    #catalog-status[data-kind="error"] { color: #ae3434; }
    #catalog-status[data-kind="success"] { color: #14765b; }
    .route-card { margin: 14px 0; padding: 20px; border: 1px solid #e1e7eb; border-radius: 9px; background: #fff; box-shadow: 0 3px 12px #10203008; }
    .route-heading { display: flex; flex-wrap: wrap; gap: 8px 12px; align-items: baseline; }
    .method { color: #14765b; font: 700 12px/1.5 ui-monospace, SFMono-Regular, Menlo, monospace; }
    .route-path { overflow-wrap: anywhere; font: 600 15px/1.5 ui-monospace, SFMono-Regular, Menlo, monospace; }
    .route-summary { margin: 5px 0 16px; }
    .route-grid { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); gap: 16px; }
    .route-grid h3 { margin: 0 0 8px; color: #445563; font-size: 13px; }
    .response-list { margin: 0; padding: 0; list-style: none; }
    .response-list li { margin: 7px 0; padding: 9px 10px; border: 1px solid #e5eaed; border-radius: 6px; font-size: 12px; line-height: 1.55; }
    .response-list strong { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; }
    .response-list p { margin: 3px 0 0; color: #70808e; white-space: pre-wrap; overflow-wrap: anywhere; }
    label { display: block; margin: 12px 0 5px; color: #445563; font-size: 12px; font-weight: 650; }
    input, textarea { display: block; width: 100%; min-height: 38px; padding: 8px 10px; border: 1px solid #cfd7dd; border-radius: 6px; color: #263642; background: #fff; font: 13px/1.5 inherit; }
    textarea { min-height: 68px; resize: vertical; font-family: ui-monospace, SFMono-Regular, Menlo, monospace; }
    textarea.body-input { min-height: 106px; }
    .help { margin: 5px 0 0; font-size: 12px; }
    .actions { display: flex; flex-wrap: wrap; align-items: center; gap: 9px; margin-top: 14px; }
    button { min-height: 37px; padding: 0 13px; border: 1px solid #cfd7dd; border-radius: 6px; color: #344754; background: #fff; font-size: 12px; font-weight: 620; cursor: pointer; }
    button:hover { background: #f4f7f8; }
    button.primary { border-color: #167b60; color: #fff; background: #167b60; }
    button.primary:hover { background: #10664f; }
    button:disabled { opacity: .6; cursor: wait; }
    .request-status { color: #70808e; font-size: 12px; }
    .request-status[data-kind="error"] { color: #ae3434; }
    .request-status[data-kind="success"] { color: #14765b; }
    .actual-response, .route-logs { margin-top: 15px; padding-top: 13px; border-top: 1px solid #e5eaed; }
    .actual-response h3, .route-logs h3 { margin: 0 0 9px; color: #344754; font-size: 13px; }
    .response-status { margin-left: 8px; color: #14765b; font: 700 12px ui-monospace, SFMono-Regular, Menlo, monospace; }
    .result-block { margin-top: 10px; }
    .result-block h4 { margin: 0 0 5px; color: #70808e; font-size: 11px; }
    pre { min-height: 34px; max-height: 280px; overflow: auto; margin: 0; padding: 10px; border-radius: 6px; color: #dce9ee; background: #172a3a; font: 12px/1.6 ui-monospace, SFMono-Regular, Menlo, monospace; white-space: pre-wrap; overflow-wrap: anywhere; }
    .route-logs[hidden], .actual-response[hidden] { display: none; }
    .log-record { margin: 8px 0; padding: 10px; border: 1px solid #e5eaed; border-radius: 6px; }
    .log-record summary { cursor: pointer; font: 600 12px/1.5 ui-monospace, SFMono-Regular, Menlo, monospace; }
    .log-record pre { margin-top: 8px; }
    .empty { padding: 18px; border: 1px dashed #ccd6dc; border-radius: 8px; color: #70808e; font-size: 13px; }
    @media (max-width: 720px) { body { padding: 18px 12px 30px; } .route-card { padding: 15px; } .route-grid { grid-template-columns: 1fr; } }
  </style>
</head>
<body>
  <main id="api-console">
    <header>
      <h1>Mock 接口说明</h1>
      <p>浏览接口示例，直接向当前 Mock 服务发送真实请求，并查看该接口收到的请求记录。</p>
      <div id="catalog-status" role="status" aria-live="polite">正在读取接口目录…</div>
    </header>
    <section id="api-console-routes" aria-label="Mock 接口目录"></section>
  </main>
  <script>
  (() => {
    const list = document.querySelector('#api-console-routes');
    const catalogStatus = document.querySelector('#catalog-status');

    function setCatalogStatus(message, kind) {
      catalogStatus.textContent = message;
      catalogStatus.dataset.kind = kind || '';
    }

    function scalar(value) {
      if (value == null) return '';
      return typeof value === 'object' ? JSON.stringify(value) : String(value);
    }

    function linesFor(examples, location) {
      return (examples.parameters || [])
        .filter(item => item.in === location)
        .map(item => [item.name, scalar(item.value)].join(location === 'query' ? '=' : ': '))
        .join('\n');
    }

    function queryLines(query) {
      if (!query || typeof query !== 'object') return '';
      return Object.entries(query).flatMap(([name, values]) =>
        (Array.isArray(values) ? values : [values]).map(value => name + '=' + scalar(value))
      ).join('\n');
    }

    function examplePath(template, examples) {
      return template.replace(/\{([^/{}]+)\}/g, (placeholder, name) => {
        const parameter = (examples.parameters || []).find(item => item.in === 'path' && item.name === name);
        return encodeURIComponent(parameter ? scalar(parameter.value) : '1');
      });
    }

    function pretty(value) {
      if (typeof value === 'string') return value;
      return JSON.stringify(value, null, 2);
    }

    function appendText(parent, tagName, className, value) {
      const node = document.createElement(tagName);
      if (className) node.className = className;
      node.textContent = value == null ? '' : String(value);
      parent.append(node);
      return node;
    }

    function field(parent, labelText, tagName, value, id, className, helpText) {
      appendText(parent, 'label', '', labelText).htmlFor = id;
      const control = document.createElement(tagName);
      control.id = id;
      control.value = value || '';
      if (className) control.className = className;
      control.spellcheck = false;
      parent.append(control);
      if (helpText) appendText(parent, 'p', 'help', helpText);
      return control;
    }

    function appendResponseOptions(parent, route, variants) {
      appendText(parent, 'h3', '', '可用响应');
      const listNode = document.createElement('ul');
      listNode.className = 'response-list';
      const configured = variants && Array.isArray(variants.variants)
        ? variants.variants.filter(item => item.enabled)
        : [];
      const options = configured.length ? configured : [{
        id: 'default', name: '当前默认响应', status: route.status,
        description: '', body: route.response_example
      }];
      for (const option of options) {
        const item = document.createElement('li');
        const title = document.createElement('strong');
        title.textContent = option.status + ' · ' + (option.name || option.id || '响应');
        if (variants && variants.selected === option.id) title.textContent += '（当前）';
        item.append(title);
        if (option.description) appendText(item, 'p', '', option.description);
        appendText(item, 'p', '', pretty(option.body));
        listNode.append(item);
      }
      parent.append(listNode);
      if (route.is_har) {
        appendText(parent, 'p', 'help', 'HAR 路由会精确匹配下方示例中的查询参数。');
      }
    }

    function equalQuery(actual, expected) {
      const normalize = value => Object.fromEntries(Object.entries(value || {})
        .sort(([left], [right]) => left < right ? -1 : left > right ? 1 : 0)
        .map(([name, values]) => [name, (Array.isArray(values) ? values : [values]).map(scalar)]));
      return JSON.stringify(normalize(actual)) === JSON.stringify(normalize(expected));
    }

    async function showLogs(card, route, query, panel) {
      panel.hidden = false;
      panel.replaceChildren();
      appendText(panel, 'h3', '', '请求日志');
      const loading = appendText(panel, 'p', 'help', '正在读取请求记录…');
      try {
        const response = await fetch('/_mockdock/request-log');
        if (!response.ok) throw new Error('读取请求日志失败（HTTP ' + response.status + '）');
        const data = await response.json();
        const records = (data.requests || []).filter(item =>
          item.method === route.method && item.route === route.path &&
          (!route.is_har || equalQuery(item.query, query))
        );
        loading.remove();
        if (!records.length) {
          appendText(panel, 'p', 'help', '该接口还没有收到请求。发送一次试请求后可在此查看记录。');
          return;
        }
        for (const record of records) {
          const details = document.createElement('details');
          details.className = 'log-record';
          const summary = document.createElement('summary');
          summary.textContent = record.timestamp + ' · ' + record.method + ' ' + record.path;
          details.append(summary);
          for (const [heading, value] of [
            ['查询参数', record.query], ['请求头', record.headers], ['请求体', record.body]
          ]) {
            const section = document.createElement('div');
            section.className = 'result-block';
            appendText(section, 'h4', '', heading);
            appendText(section, 'pre', '', pretty(value));
            details.append(section);
          }
          panel.append(details);
        }
      } catch (error) {
        loading.textContent = error.message || String(error);
      }
    }

    function makeCard(route, index, variantMap) {
      const card = document.createElement('article');
      card.className = 'route-card';
      card.dataset.routeId = route.id;
      const examples = route.request_examples || { parameters: [] };
      const exactQuery = route.is_har && route.match_query && Object.keys(route.match_query).length
        ? route.match_query
        : null;
      const heading = document.createElement('div');
      heading.className = 'route-heading';
      appendText(heading, 'span', 'method', route.method);
      appendText(heading, 'code', 'route-path', route.path);
      card.append(heading);
      if (route.summary) appendText(card, 'p', 'route-summary', route.summary);

      const grid = document.createElement('div');
      grid.className = 'route-grid';
      const requestPanel = document.createElement('section');
      appendText(requestPanel, 'h3', '', '请求示例');
      const pathValue = field(
        requestPanel, '请求路径', 'input', examplePath(route.path, examples),
        'api-console-path-' + index, 'path-input'
      );
      const queryValue = field(
        requestPanel, '查询参数', 'textarea', exactQuery ? queryLines(exactQuery) : linesFor(examples, 'query'),
        'api-console-query-' + index, '',
        exactQuery ? 'HAR 路由要求查询参数与此示例完全一致，包含重复参数。' : '每行一个 key=value，可按需编辑。'
      );
      const headerValue = field(
        requestPanel, '请求头', 'textarea', linesFor(examples, 'header'),
        'api-console-headers-' + index, '', '每行一个 Name: value。'
      );
      const bodyValue = field(
        requestPanel, '请求体', 'textarea',
        Object.prototype.hasOwnProperty.call(examples, 'body')
          ? (examples.body_text == null ? pretty(examples.body) : examples.body_text)
          : '',
        'api-console-body-' + index, 'body-input'
      );
      const responsePanel = document.createElement('section');
      appendResponseOptions(responsePanel, route, variantMap.get(route.id));
      grid.append(requestPanel, responsePanel);
      card.append(grid);

      const actions = document.createElement('div');
      actions.className = 'actions';
      const sendButton = document.createElement('button');
      sendButton.id = 'api-console-send-' + index;
      sendButton.className = 'primary';
      sendButton.type = 'button';
      sendButton.textContent = '发送真实请求';
      actions.append(sendButton);
      const logsButton = document.createElement('button');
      logsButton.id = 'api-console-logs-toggle-' + index;
      logsButton.type = 'button';
      logsButton.textContent = '查看请求日志';
      actions.append(logsButton);
      const requestStatus = appendText(actions, 'span', 'request-status', '');
      requestStatus.setAttribute('role', 'status');
      requestStatus.setAttribute('aria-live', 'polite');
      card.append(actions);

      const resultPanel = document.createElement('section');
      resultPanel.id = 'api-console-response-' + index;
      resultPanel.className = 'actual-response';
      resultPanel.hidden = true;
      const resultHeading = document.createElement('h3');
      resultHeading.append(document.createTextNode('实际响应'));
      const resultStatus = document.createElement('span');
      resultStatus.id = 'api-console-response-status-' + index;
      resultStatus.className = 'response-status';
      resultHeading.append(resultStatus);
      resultPanel.append(resultHeading);
      const headersResult = document.createElement('pre');
      const bodyResult = document.createElement('pre');
      bodyResult.id = 'api-console-response-body-' + index;
      for (const [name, node] of [['响应头', headersResult], ['响应体', bodyResult]]) {
        const section = document.createElement('div');
        section.className = 'result-block';
        appendText(section, 'h4', '', name);
        section.append(node);
        resultPanel.append(section);
      }
      card.append(resultPanel);

      const logPanel = document.createElement('section');
      logPanel.id = 'api-console-logs-' + index;
      logPanel.className = 'route-logs';
      logPanel.hidden = true;
      card.append(logPanel);

      logsButton.addEventListener('click', () => showLogs(card, route, exactQuery, logPanel));
      sendButton.addEventListener('click', async () => {
        sendButton.disabled = true;
        resultPanel.hidden = false;
        resultStatus.textContent = '';
        headersResult.textContent = '请求中…';
        bodyResult.textContent = '请求中…';
        try {
          const enteredPath = pathValue.value.trim();
          if (!enteredPath.startsWith('/') || enteredPath.startsWith('//')) throw new Error('请求路径必须以 / 开头');
          const target = new URL(enteredPath, window.location.origin);
          if (target.origin !== window.location.origin) throw new Error('请求路径必须属于当前 Mock 服务');
          const query = new URLSearchParams();
          for (const line of queryValue.value.split(/\r?\n/)) {
            if (!line.trim()) continue;
            const separator = line.indexOf('=');
            if (separator < 1) throw new Error('查询参数格式错误：' + line);
            query.append(line.slice(0, separator).trim(), line.slice(separator + 1).trim());
          }
          for (const [name, value] of target.searchParams) query.append(name, value);
          target.search = query.toString();
          const headers = new Headers();
          for (const line of headerValue.value.split(/\r?\n/)) {
            if (!line.trim()) continue;
            const separator = line.indexOf(':');
            if (separator < 1) throw new Error('请求头格式错误：' + line);
            headers.append(line.slice(0, separator).trim(), line.slice(separator + 1).trim());
          }
          const hasBody = !['GET', 'HEAD'].includes(route.method) && bodyValue.value !== '';
          if (hasBody && examples.body_media_type && !headers.has('content-type')) {
            headers.set('Content-Type', examples.body_media_type);
          }
          const options = { method: route.method, headers, credentials: 'same-origin' };
          if (hasBody) options.body = bodyValue.value;
          requestStatus.textContent = '正在调用 ' + route.method + ' ' + target.pathname;
          requestStatus.dataset.kind = '';
          const response = await fetch(target.href, options);
          const responseText = await response.text();
          resultStatus.textContent = response.status + ' ' + response.statusText;
          headersResult.textContent = Array.from(response.headers.entries())
            .map(([name, value]) => name + ': ' + value).join('\n') || '（无响应头）';
          bodyResult.textContent = responseText || '（空响应体）';
          requestStatus.textContent = '请求完成，HTTP ' + response.status;
          requestStatus.dataset.kind = response.ok ? 'success' : 'error';
        } catch (error) {
          resultStatus.textContent = '请求失败';
          headersResult.textContent = '（无响应头）';
          bodyResult.textContent = error.message || String(error);
          requestStatus.textContent = error.message || String(error);
          requestStatus.dataset.kind = 'error';
        } finally {
          sendButton.disabled = false;
        }
      });
      return card;
    }

    async function loadCatalog() {
      const [routeResponse, variantResponse] = await Promise.all([
        fetch('/_mockdock/routes'), fetch('/_mockdock/response-variants')
      ]);
      if (!routeResponse.ok) throw new Error('读取路由失败（HTTP ' + routeResponse.status + '）');
      if (!variantResponse.ok) throw new Error('读取响应说明失败（HTTP ' + variantResponse.status + '）');
      const [routeData, variantData] = await Promise.all([routeResponse.json(), variantResponse.json()]);
      const variants = new Map((variantData.routes || []).map(item => [item.id, item]));
      const routes = Array.isArray(routeData.routes) ? routeData.routes : [];
      list.replaceChildren();
      if (!routes.length) {
        appendText(list, 'p', 'empty', '当前 Mock 服务还没有可用接口。');
      } else {
        routes.forEach((route, index) => list.append(makeCard(route, index, variants)));
      }
      setCatalogStatus('共 ' + routes.length + ' 个接口', 'success');
    }

    loadCatalog().catch(error => setCatalogStatus(error.message || String(error), 'error'));
  })();
  </script>
</body>
</html>'''
