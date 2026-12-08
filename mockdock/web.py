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
    input, select, textarea { width: 100%; min-height: 40px; padding: 9px 11px; border: 1px solid #cfd7dd; border-radius: 6px; color: #263642; background: #fff; font: 13px/1.5 inherit; }
    textarea { min-height: 150px; resize: vertical; font-family: "IBM Plex Mono", monospace; }
    .request-fields { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 0 16px; }
    .actions { display: flex; align-items: center; gap: 12px; margin-top: 21px; }
    button.send { min-height: 40px; padding: 0 18px; border: 0; border-radius: 6px; color: #fff; background: #167b60; font-weight: 650; cursor: pointer; }
    button.send:hover { background: #10664f; }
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

      function el(tag, text, className) {
        const node = document.createElement(tag);
        if (text !== undefined) node.textContent = text;
        if (className) node.className = className;
        return node;
      }

      function field(labelText, input, hint) {
        const wrap = el('div', undefined, 'field');
        const label = el('label', labelText + (hint ? ' ' + hint : ''));
        wrap.append(label, input);
        return wrap;
      }

      function sampleFor(schema) {
        if (!schema || typeof schema !== 'object') return '';
        if (Object.prototype.hasOwnProperty.call(schema, 'example')) return schema.example;
        if (schema.default !== undefined) return schema.default;
        if (schema.enum && schema.enum.length) return schema.enum[0];
        if (schema.type === 'object') {
          const result = {};
          Object.entries(schema.properties || {}).forEach(([key, value]) => {
            const sample = sampleFor(value);
            if (sample !== '') result[key] = sample;
          });
          return result;
        }
        if (schema.type === 'array') return [sampleFor(schema.items)];
        if (schema.type === 'integer' || schema.type === 'number') return 0;
        if (schema.type === 'boolean') return false;
        if (schema.type === 'string') return '';
        return '';
      }

      function paramSample(parameter) {
        if (parameter.example !== undefined) return parameter.example;
        const examples = parameter.examples;
        if (examples && Object.keys(examples).length) {
          const first = examples[Object.keys(examples)[0]];
          if (first && first.value !== undefined) return first.value;
        }
        return sampleFor(parameter.schema || {});
      }

      function operationParameters(route) {
        const pathLevel = route.document.paths[route.path].parameters || [];
        return pathLevel.concat(route.operation.parameters || []);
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

        const pathParameters = operationParameters(route).filter(parameter => parameter.in === 'path');
        const queryParameters = operationParameters(route).filter(parameter => parameter.in === 'query');
        const requestFields = el('div', undefined, 'request-fields');
        const inputs = [];
        pathParameters.concat(queryParameters).forEach(parameter => {
          const input = el('input');
          input.type = 'text';
          input.dataset.location = parameter.in;
          input.dataset.name = parameter.name;
          input.value = paramSample(parameter) ?? '';
          input.placeholder = parameter.required ? '必填' : '可选';
          inputs.push(input);
          const marker = parameter.required ? '（必填）' : '';
          requestFields.append(field((parameter.in === 'path' ? '路径参数 ' : '查询参数 ') + parameter.name, input, marker));
        });
        detail.append(requestFields);

        let bodyInput = null;
        const requestBody = route.operation.requestBody;
        if (requestBody) {
          const content = requestBody.content || {};
          const media = Object.keys(content).find(type => type.includes('json'));
          if (media) {
            const mediaType = content[media];
            bodyInput = el('textarea');
            const example = mediaType.example !== undefined ? mediaType.example : sampleFor(mediaType.schema);
            bodyInput.value = typeof example === 'string' ? example : JSON.stringify(example, null, 2);
            detail.append(field('请求体 JSON', bodyInput, requestBody.required ? '（必填）' : ''));
          }
        }

        const extension = route.operation['x-mockdock-scenarios'] || {};
        const scenarios = extension.scenarios || {};
        const scenarioNames = Object.keys(scenarios);
        const scenarioSelect = el('select');
        scenarioSelect.id = 'scenario-select';
        if (scenarioNames.length) {
          scenarioNames.forEach(name => {
            const option = el('option', name + (scenarios[name].description ? ' · ' + scenarios[name].description : ''));
            option.value = name;
            scenarioSelect.append(option);
          });
          const globalScenario = route.document['x-mockdock-global-scenario'];
          const initialScenario = [globalScenario, extension.default].find(name => name && scenarios[name]);
          scenarioSelect.value = initialScenario || scenarioNames[0];
        } else {
          scenarioSelect.append(el('option', '默认响应'));
          scenarioSelect.disabled = true;
        }
        detail.append(field('响应场景', scenarioSelect, scenarioNames.length ? '' : '（此接口未配置具名场景）'));

        const sendButton = el('button', '发送请求', 'send');
        sendButton.type = 'button';
        const status = el('span', '请求尚未发送', 'status');
        const actions = el('div', undefined, 'actions');
        actions.append(sendButton, status);
        detail.append(actions);

        const response = el('section', undefined, 'response');
        const responseHead = el('div', undefined, 'response-head');
        const responseStatus = el('span', '响应结果', '');
        responseStatus.id = 'response-status';
        const duration = el('span', '', 'hint');
        responseHead.append(responseStatus, duration);
        const responseBody = el('pre', '等待请求');
        response.append(responseHead, responseBody);
        detail.append(response);

        sendButton.addEventListener('click', async () => {
          let path = route.path;
          const query = new URLSearchParams();
          inputs.forEach(input => {
            const value = input.value.trim();
            if (input.dataset.location === 'path') {
              path = path.replace('{' + input.dataset.name + '}', encodeURIComponent(value));
            } else if (value !== '') {
              query.set(input.dataset.name, value);
            }
          });
          if (scenarioNames.length) query.set('__scenario', scenarioSelect.value);
          const url = path + (query.size ? '?' + query.toString() : '');
          const options = { method: route.method.toUpperCase(), headers: {} };
          if (bodyInput && ['POST', 'PUT', 'PATCH'].includes(options.method) && bodyInput.value.trim()) {
            options.headers['Content-Type'] = 'application/json';
            options.body = bodyInput.value;
          }
          sendButton.disabled = true;
          status.textContent = '正在发送…';
          status.className = '';
          responseStatus.textContent = '请求中';
          responseBody.textContent = '';
          const started = performance.now();
          try {
            const result = await fetch(url, options);
            const text = await result.text();
            let display = text;
            try { display = JSON.stringify(JSON.parse(text), null, 2); } catch (_) {}
            responseStatus.textContent = result.status + ' ' + result.statusText;
            responseStatus.className = result.ok ? '' : 'error';
            duration.textContent = Math.round(performance.now() - started) + ' 毫秒';
            responseBody.textContent = display || '(空响应)';
            status.textContent = '已完成';
          } catch (error) {
            responseStatus.textContent = '请求失败';
            responseStatus.className = 'error';
            responseBody.textContent = error.message;
            status.textContent = '无法连接到本地模拟服务';
            status.className = 'error';
          } finally {
            sendButton.disabled = false;
          }
        });
      }

      async function loadDocument() {
        try {
          const response = await fetch('/__mockdock/openapi');
          if (!response.ok) throw new Error('HTTP ' + response.status);
          const document = await response.json();
          Object.entries(document.paths || {}).forEach(([path, pathItem]) => {
            methods.forEach(method => {
              const operation = pathItem[method];
              if (operation) routes.push({ document, path, method, operation });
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
