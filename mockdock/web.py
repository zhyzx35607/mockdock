"""Browser UI served by the local mock API."""


def index_html():
    """Return the self-contained route browser and request playground."""
    return r'''<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Mockdock · 本地接口</title>
  <style>
    :root { color-scheme: light; font-family: Inter, "Noto Sans SC", "Microsoft YaHei", sans-serif; color: #202b37; background: #f4f6f8; }
    * { box-sizing: border-box; }
    body { margin: 0; }
    header { display: flex; align-items: center; gap: 14px; padding: 18px 28px; color: #f8fafc; background: #172a3a; }
    header strong { font-size: 19px; letter-spacing: .02em; }
    header span { color: #bfd0dc; font-size: 13px; }
    main { display: grid; grid-template-columns: minmax(245px, 310px) minmax(0, 1fr); gap: 20px; max-width: 1440px; margin: 0 auto; padding: 22px; }
    aside, article { background: #fff; border: 1px solid #e2e7eb; border-radius: 10px; box-shadow: 0 3px 12px #10203008; }
    aside { overflow: hidden; align-self: start; }
    .side-title { padding: 16px 18px; border-bottom: 1px solid #edf0f2; font-weight: 650; }
    #routes { max-height: calc(100vh - 130px); overflow: auto; padding: 8px; }
    .route { display: flex; gap: 10px; width: 100%; padding: 11px 10px; border: 0; border-radius: 7px; text-align: left; color: inherit; background: transparent; cursor: pointer; }
    .route:hover, .route.active { background: #f0f5f7; }
    .route-path { overflow-wrap: anywhere; font: 13px/1.5 "IBM Plex Mono", monospace; }
    .method { flex: 0 0 48px; padding-top: 1px; color: #14765b; font: 700 11px/1.7 "IBM Plex Mono", monospace; }
    article { min-width: 0; padding: 24px; }
    h1 { margin: 0 0 5px; font-size: 21px; font-weight: 650; }
    .subtitle { margin: 0 0 24px; color: #70808e; font-size: 13px; }
    .field { display: grid; gap: 7px; margin: 16px 0; }
    label, .label { color: #445563; font-size: 13px; font-weight: 600; }
    .hint { color: #82909a; font-weight: 400; }
    .section-title { margin: 24px 0 4px; font-size: 15px; font-weight: 650; }
    .scenario-description { min-height: 20px; margin: -5px 0 16px; color: #70808e; font-size: 13px; }
    .scenario-summary { padding: 1px 14px 10px; border: 1px solid #e5eaed; border-radius: 7px; background: #fbfcfc; }
    .scenario-hint { margin: -8px 0 16px; color: #71808c; font-size: 12px; }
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
    .empty { padding: 18px; color: #778692; font-size: 13px; }
    .error { color: #ae3434 !important; }
    @media (max-width: 760px) { main { grid-template-columns: 1fr; padding: 12px; } #routes { max-height: 220px; } article { padding: 18px; } .request-fields { grid-template-columns: 1fr; } header { padding: 15px 18px; } }
  </style>
</head>
<body>
  <header><strong>Mockdock</strong><span>本地模拟接口与请求试跑</span></header>
  <main>
    <aside><div class="side-title">接口列表</div><nav id="routes"><div class="empty">正在读取 OpenAPI 文档…</div></nav></aside>
    <article id="detail">
      <div class="empty">请选择一个接口</div>
      <div class="field"><label for="scenario-select">响应场景</label><select id="scenario-select" disabled><option>加载接口后选择场景</option></select></div>
    </article>
  </main>
  <script>
    (() => {
      const methods = ['get', 'post', 'put', 'patch', 'delete', 'head', 'options'];
      const routeList = document.querySelector('#routes');
      const detail = document.querySelector('#detail');
      let routes = [];
      let active = -1;
      let fieldCounter = 0;

      function el(tag, text, className) {
        const node = document.createElement(tag);
        if (text !== undefined) node.textContent = text;
        if (className) node.className = className;
        return node;
      }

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
          button.addEventListener('click', () => showRoute(index));
          routeList.append(button);
        });
      }

      function showRoute(index) {
        active = index;
        const route = routes[index];
        renderRoutes();
        detail.replaceChildren();
        const title = el('h1', route.operation.summary || route.path);
        const subtitle = el('p', route.method.toUpperCase() + ' ' + route.path + (route.operation.description ? ' · ' + route.operation.description : ''), 'subtitle');
        detail.append(title, subtitle);

        const scenarioSummary = el('section', undefined, 'scenario-summary');
        scenarioSummary.append(el('h2', '接口响应场景', 'section-title'));
        const detailScenarioSelect = el('select');
        detailScenarioSelect.setAttribute('aria-label', '接口详情中的响应场景');
        const detailScenarioHint = el('p', '', 'scenario-description');
        scenarioSummary.append(field('查看场景', detailScenarioSelect, ''), detailScenarioHint);
        detail.append(scenarioSummary);

        detail.append(el('h2', '试请求', 'section-title'));

        const requestExample = route.request_examples || { parameters: [] };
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

        let bodyInput = null;
        const bodyMediaType = requestExample.body_media_type || 'application/json';
        if (Object.prototype.hasOwnProperty.call(requestExample, 'body')) {
          bodyInput = el('textarea');
          bodyInput.value = requestExample.body_text || '';
          const requestBody = route.operation.requestBody || {};
          detail.append(field('请求体 ' + bodyMediaType, bodyInput, requestBody.required ? '（必填）' : ''));
        }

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
        const scenarios = new Map();
        Object.keys(rawScenarios).forEach(name => {
          const status = scenarioStatus(rawScenarios[name]);
          if (status !== null) scenarios.set(name, { ...rawScenarios[name], status });
        });
        const scenarioNames = Array.from(scenarios.keys());
        const configuredDefaultName = extension.default == null ? null : String(extension.default);
        const configuredDefault = configuredDefaultName !== null && scenarios.has(configuredDefaultName)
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
        const hasOpenAPIDefault = scenarioNames.length > 0 && !configuredDefault;
        const scenarioSelect = el('select');
        scenarioSelect.id = 'scenario-select';
        scenarioSelect.setAttribute('aria-label', '响应场景');
        if (scenarioNames.length) {
          if (hasOpenAPIDefault) {
            const option = el('option', 'OpenAPI 默认响应');
            option.value = openAPIDefaultName;
            scenarioSelect.append(option);
          }
          scenarioNames.forEach(name => {
            const scenario = scenarios.get(name);
            const option = el('option', name + (scenario.description ? ' · ' + scenario.description : ''));
            option.value = name;
            scenarioSelect.append(option);
          });
          const globalValue = route.document['x-mockdock-global-scenario'];
          const globalScenario = globalValue == null ? null : String(globalValue);
          const initialScenario = [globalScenario, configuredDefault].find(name => name && scenarios.has(name));
          scenarioSelect.value = initialScenario || (hasOpenAPIDefault ? openAPIDefaultName : scenarioNames[0]);
        } else {
          scenarioSelect.append(el('option', '默认响应'));
          scenarioSelect.disabled = true;
        }
        Array.from(scenarioSelect.options).forEach(option => {
          detailScenarioSelect.append(option.cloneNode(true));
        });
        detailScenarioSelect.value = scenarioSelect.value;
        detailScenarioSelect.disabled = scenarioSelect.disabled;
        detail.append(field('响应场景', scenarioSelect, scenarioNames.length ? '' : '（此接口未配置具名场景）'));
        const scenarioHint = el('p', '', 'scenario-hint');
        scenarioHint.setAttribute('aria-live', 'polite');
        const updateScenarioHint = () => {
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
          scenarioHint.textContent = '本次试请求将返回 HTTP ' + status + (selected.description ? ' · ' + selected.description : '');
          detailScenarioHint.textContent = 'HTTP ' + status + (selected.description ? ' · ' + selected.description : '') + (configuredDefault === scenarioSelect.value ? ' · 接口默认场景' : '');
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
        sendButton.type = 'button';
        const status = el('span', '请求尚未发送', 'status');
        const actions = el('div', undefined, 'actions');
        actions.append(fillButton, copyButton, sendButton, status);
        detail.append(actions);

        fillButton.addEventListener('click', () => {
          inputs.forEach(({ parameter, input }) => {
            input.value = displayValue(parameter.value);
          });
          if (bodyInput) bodyInput.value = requestExample.body_text || '';
          updateRequestStatus('已填入 OpenAPI 请求示例');
          status.className = '';
        });

        function currentRequest() {
          let path = route.path;
          const query = new URLSearchParams();
          const options = { method: route.method.toUpperCase(), headers: {} };
          const cookies = [];
          if (bodyInput && bodyInput.value.trim()) {
            options.headers['Content-Type'] = bodyMediaType;
            options.body = bodyInput.value;
          }
          inputs.forEach(({ parameter, input }) => {
            const value = parameterValue(parameter, input);
            if (value === '') return;
            if (parameter.in === 'path') {
              const replacement = pathParameterValue(parameter, value);
              path = path.split('{' + parameter.name + '}').join(replacement);
            } else if (parameter.in === 'query') {
              queryEntries(parameter, value).forEach(([name, item]) => query.append(name, item));
            } else if (parameter.in === 'header') {
              options.headers[parameter.name] = simpleParameterValue(parameter, value);
            } else if (parameter.in === 'cookie') {
              queryEntries(parameter, value).forEach(([name, item]) => cookies.push(name + '=' + item));
            }
          });
          if (scenarioNames.length) query.set('__scenario', scenarioSelect.value);
          const url = path + (query.size ? '?' + query.toString() : '');
          return { url, options, cookie: cookies.join('; ') };
        }

        copyButton.addEventListener('click', async () => {
          const request = currentRequest();
          const lines = ['curl -X ' + shellQuote(request.options.method) + ' ' + shellQuote(window.location.origin + request.url)];
          Object.entries(request.options.headers).forEach(([name, value]) => lines.push('  -H ' + shellQuote(name + ': ' + value)));
          if (request.cookie) lines.push('  -b ' + shellQuote(request.cookie));
          if (request.options.body !== undefined) lines.push('  --data-raw ' + shellQuote(request.options.body));
          try {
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
        responseHead.append(responseStatus, duration);
        const responseBody = el('pre', '等待请求');
        response.append(responseHead, responseBody);
        detail.append(response);

        async function sendRequest() {
          const request = currentRequest();
          sendButton.disabled = true;
          scenarioSelect.disabled = true;
          detailScenarioSelect.disabled = true;
          updateRequestStatus('正在发送…');
          status.className = '';
          responseStatus.textContent = '请求中';
          responseBody.textContent = '';
          const started = performance.now();
          try {
            const result = await fetch(request.url, request.options);
            const text = await result.text();
            let display = text;
            try { display = JSON.stringify(JSON.parse(text), null, 2); } catch (_) {}
            responseStatus.textContent = result.status + ' ' + result.statusText;
            responseStatus.className = result.ok ? '' : 'error';
            duration.textContent = Math.round(performance.now() - started) + ' 毫秒';
            responseBody.textContent = display || '(空响应)';
            updateRequestStatus('已完成');
          } catch (error) {
            responseStatus.textContent = '请求失败';
            responseStatus.className = 'error';
            responseBody.textContent = error.message;
            updateRequestStatus('无法连接到本地模拟服务');
            status.className = 'error';
          } finally {
            sendButton.disabled = false;
            scenarioSelect.disabled = !scenarioNames.length;
            detailScenarioSelect.disabled = !scenarioNames.length;
          }
        }

        sendButton.addEventListener('click', sendRequest);
        scenarioSelect.addEventListener('change', sendRequest);
      }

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
          const byRoute = new Map(examples.routes.map(route => [route.method + ' ' + route.path, route.request_examples]));
          Object.entries(document.paths || {}).forEach(([path, pathItem]) => {
            methods.forEach(method => {
              const operation = pathItem[method];
              if (operation) routes.push({ document, path, method, operation, request_examples: byRoute.get(method.toUpperCase() + ' ' + path) });
            });
          });
          renderRoutes();
          if (routes.length) showRoute(0);
        } catch (error) {
          routeList.replaceChildren(el('div', 'OpenAPI 文档读取失败：' + error.message, 'empty error'));
          detail.replaceChildren(el('div', '请确认模拟服务已启动并提供 /__mockdock/openapi。', 'empty'));
        }
      }
      loadDocument();
    })();
  </script>
</body>
</html>'''
