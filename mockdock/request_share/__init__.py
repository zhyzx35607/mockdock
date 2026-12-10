"""Standalone browser page for trying a Mockdock route."""


def render_share_page() -> str:
    """Return the self-contained Chinese share-and-try page."""
    return _PAGE


_PAGE = r'''<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Mockdock 分享试调用</title>
  <style>
    :root { color-scheme: light; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "Microsoft YaHei", sans-serif; color: #263642; background: #f4f7f8; }
    * { box-sizing: border-box; }
    body { margin: 0; padding: 28px 18px 48px; }
    main { max-width: 940px; margin: 0 auto; }
    header { margin: 0 0 20px; }
    h1 { margin: 0 0 6px; font-size: 22px; font-weight: 680; }
    header p, .help, .subtle { color: #70808e; font-size: 13px; line-height: 1.6; }
    header p { margin: 0; }
    section { margin: 14px 0; padding: 20px; border: 1px solid #e1e7eb; border-radius: 9px; background: #fff; box-shadow: 0 3px 12px #10203008; }
    .route-line { display: grid; grid-template-columns: 90px minmax(0, 1fr); gap: 12px; align-items: center; }
    #share-method { color: #14765b; font: 700 13px/1.5 ui-monospace, SFMono-Regular, Menlo, monospace; }
    input, textarea { display: block; width: 100%; min-height: 40px; padding: 9px 11px; border: 1px solid #cfd7dd; border-radius: 6px; color: #263642; background: #fff; font: 13px/1.55 inherit; }
    textarea { min-height: 92px; resize: vertical; font-family: ui-monospace, SFMono-Regular, Menlo, monospace; }
    #share-body { min-height: 148px; }
    label { display: block; margin: 15px 0 6px; color: #445563; font-size: 13px; font-weight: 650; }
    .help { margin: 5px 0 0; }
    .actions { display: flex; flex-wrap: wrap; align-items: center; gap: 10px; margin-top: 17px; }
    button { min-height: 39px; padding: 0 15px; border: 1px solid #cfd7dd; border-radius: 6px; color: #344754; background: #fff; font-size: 13px; font-weight: 620; cursor: pointer; }
    button:hover { background: #f4f7f8; }
    button.primary { border-color: #167b60; color: #fff; background: #167b60; }
    button.primary:hover { background: #10664f; }
    button:disabled { opacity: .6; cursor: wait; }
    #share-status { min-height: 20px; color: #70808e; font-size: 13px; }
    #share-status[data-kind="error"] { color: #ae3434; }
    #share-status[data-kind="success"] { color: #14765b; }
    .result-heading { display: flex; align-items: baseline; gap: 12px; margin: 0 0 11px; }
    .result-heading h2 { margin: 0; font-size: 15px; }
    #share-response-status { color: #14765b; font: 700 13px ui-monospace, SFMono-Regular, Menlo, monospace; }
    .result-block { margin-top: 14px; }
    .result-block h3 { margin: 0 0 6px; color: #445563; font-size: 12px; }
    pre { min-height: 36px; max-height: 340px; overflow: auto; margin: 0; padding: 12px; border-radius: 6px; color: #dce9ee; background: #172a3a; font: 12px/1.65 ui-monospace, SFMono-Regular, Menlo, monospace; white-space: pre-wrap; overflow-wrap: anywhere; }
    #share-curl { min-height: 58px; }
    .subtle { margin: 10px 0 0; }
    @media (max-width: 600px) { body { padding: 18px 12px 30px; } section { padding: 15px; } .route-line { grid-template-columns: 1fr; gap: 4px; } }
  </style>
</head>
<body>
  <main>
    <header>
      <h1>Mock 接口分享试调用</h1>
      <p>填写请求参数后直接调用当前 Mock 服务。试调用会正常写入服务的请求日志。</p>
    </header>
    <section aria-label="请求设置">
      <div class="route-line">
        <strong id="share-method">读取中</strong>
        <input id="share-path" aria-label="请求路径" type="text" spellcheck="false" placeholder="/api/example">
      </div>
      <label for="share-query">查询参数</label>
      <textarea id="share-query" spellcheck="false" placeholder="每行一个参数，格式为 key=value"></textarea>
      <p class="help">每行填写一个参数，重复参数可以分行填写，例如 <code>tag=a</code>。</p>
      <label for="share-headers">请求头</label>
      <textarea id="share-headers" spellcheck="false" placeholder="每行一个请求头，格式为 Name: value"></textarea>
      <p class="help">浏览器会自动管理 Cookie、Host 和 Content-Length 等受限请求头。</p>
      <label for="share-body">请求体</label>
      <textarea id="share-body" spellcheck="false" placeholder="可选；JSON 请求体请填写有效 JSON"></textarea>
      <div class="actions">
        <button id="share-send" class="primary" type="button">发送请求</button>
        <button id="share-copy-link" type="button">复制分享链接</button>
        <span id="share-status" role="status" aria-live="polite">正在读取路由示例…</span>
      </div>
    </section>
    <section aria-label="调用结果">
      <div class="result-heading"><h2>实际响应</h2><span id="share-response-status"></span></div>
      <div class="result-block"><h3>响应头</h3><pre id="share-response-headers">发送请求后显示响应头</pre></div>
      <div class="result-block"><h3>响应体</h3><pre id="share-response-body">发送请求后显示响应体</pre></div>
      <div class="result-block">
        <h3>curl</h3>
        <pre id="share-curl">发送请求后生成对应的 curl 命令</pre>
        <div class="actions"><button id="share-copy-curl" type="button">复制 curl</button></div>
      </div>
      <p class="subtle">curl 命令使用当前页面的服务地址和表单内容。</p>
    </section>
  </main>
  <script>
  (() => {
    const params = new URLSearchParams(window.location.search);
    const method = (params.get('method') || '').toUpperCase();
    const sharedPath = params.get('path') || '';
    const methodNode = document.querySelector('#share-method');
    const pathNode = document.querySelector('#share-path');
    const queryNode = document.querySelector('#share-query');
    const headersNode = document.querySelector('#share-headers');
    const bodyNode = document.querySelector('#share-body');
    const sendButton = document.querySelector('#share-send');
    const statusNode = document.querySelector('#share-status');
    const responseStatusNode = document.querySelector('#share-response-status');
    const responseHeadersNode = document.querySelector('#share-response-headers');
    const responseBodyNode = document.querySelector('#share-response-body');
    const curlNode = document.querySelector('#share-curl');
    const standardMethods = new Set(['GET', 'POST', 'PUT', 'PATCH', 'DELETE', 'OPTIONS', 'HEAD']);
    let resolvedMethod = method;
    let resolvedPath = '';

    function setStatus(message, kind) {
      statusNode.textContent = message;
      statusNode.dataset.kind = kind || '';
    }

    function scalar(value) {
      if (value == null) return '';
      if (typeof value === 'object') return JSON.stringify(value);
      return String(value);
    }

    function parameterLines(examples, location) {
      return (examples.parameters || [])
        .filter(item => item.in === location)
        .map(item => [item.name, scalar(item.value)].join(location === 'query' ? '=' : ': '))
        .join('\n');
    }

    function pathWithExamples(template, examples) {
      return template.replace(/\{([^/{}]+)\}/g, (placeholder, name) => {
        const item = (examples.parameters || []).find(value => value.in === 'path' && value.name === name);
        return item ? encodeURIComponent(scalar(item.value)) : placeholder;
      });
    }

    function routePatternMatches(template, path) {
      const pieces = template.split(/(\{[^/{}]+\})/g);
      const pattern = pieces.map(piece => /^\{[^/{}]+\}$/.test(piece)
        ? '[^/]+'
        : piece.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('');
      return new RegExp('^' + pattern + '/?$').test(path);
    }

    function pagePath(value) {
      if (!value.startsWith('/') || value.startsWith('//')) throw new Error('分享链接中的路径必须是站内绝对路径');
      const url = new URL(value, window.location.origin);
      if (url.origin !== window.location.origin) throw new Error('分享链接中的路径无效');
      const pathname = url.pathname.replace(/%7B/gi, '{').replace(/%7D/gi, '}');
      return { pathname, searchParams: url.searchParams };
    }

    function mergeQuery(examples, sharedQuery) {
      const lines = parameterLines(examples, 'query').split('\n').filter(Boolean);
      for (const [name, value] of sharedQuery) lines.push(name + '=' + value);
      return lines.join('\n');
    }

    function shellQuote(value) {
      return "'" + String(value).replace(/'/g, "'\\''") + "'";
    }

    function readLines(text, separator, label) {
      const values = [];
      for (const rawLine of text.split(/\r?\n/)) {
        const line = rawLine.trim();
        if (!line) continue;
        const index = line.indexOf(separator);
        if (index < 1) throw new Error(label + '格式错误：' + line);
        values.push([line.slice(0, index).trim(), line.slice(index + separator.length).trim()]);
      }
      return values;
    }

    function makeQuery(text) {
      const query = new URLSearchParams();
      for (const [name, value] of readLines(text, '=', '查询参数')) query.append(name, value);
      return query;
    }

    function makeHeaders(text) {
      const headers = new Headers();
      for (const [name, value] of readLines(text, ':', '请求头')) headers.append(name, value);
      return headers;
    }

    async function copyText(text, successMessage) {
      try {
        await navigator.clipboard.writeText(text);
      } catch (_) {
        const field = document.createElement('textarea');
        field.value = text;
        field.style.position = 'fixed';
        field.style.opacity = '0';
        document.body.append(field);
        field.select();
        const copied = document.execCommand('copy');
        field.remove();
        if (!copied) throw new Error('浏览器未允许复制，请手动选择内容');
      }
      setStatus(successMessage, 'success');
    }

    async function loadExample() {
      methodNode.textContent = method || '未知方法';
      if (!standardMethods.has(method)) throw new Error('分享链接缺少可在浏览器中使用的请求方法');
      if (!sharedPath) throw new Error('分享链接缺少路由路径');
      const initial = pagePath(sharedPath);
      const response = await fetch('/_mockdock/routes');
      if (!response.ok) throw new Error('读取路由失败（HTTP ' + response.status + '）');
      const data = await response.json();
      const routes = Array.isArray(data.routes) ? data.routes : [];
      const route = routes.find(item => item.method === method && item.path === initial.pathname)
        || routes.find(item => item.method === method && routePatternMatches(item.path, initial.pathname));
      if (!route) throw new Error('当前 Mock 服务中没有找到 ' + method + ' ' + initial.pathname);

      resolvedMethod = route.method;
      const examples = route.request_examples || { parameters: [] };
      resolvedPath = initial.pathname === route.path && route.path.includes('{')
        ? pathWithExamples(route.path, examples)
        : initial.pathname;
      pathNode.value = resolvedPath;
      queryNode.value = mergeQuery(examples, initial.searchParams);
      headersNode.value = parameterLines(examples, 'header');
      if (Object.prototype.hasOwnProperty.call(examples, 'body')) {
        bodyNode.value = examples.body_text == null ? scalar(examples.body) : examples.body_text;
      }
      if (examples.body_media_type && !headersNode.value.split(/\r?\n/).some(line => /^content-type\s*:/i.test(line))) {
        headersNode.value = (headersNode.value ? headersNode.value + '\n' : '') + 'Content-Type: ' + examples.body_media_type;
      }
      setStatus('已载入路由示例，可以编辑后发送请求', '');
    }

    sendButton.addEventListener('click', async () => {
      sendButton.disabled = true;
      responseStatusNode.textContent = '';
      responseHeadersNode.textContent = '请求中…';
      responseBodyNode.textContent = '请求中…';
      try {
        const targetPath = pathNode.value.trim();
        if (!targetPath.startsWith('/') || targetPath.startsWith('//')) throw new Error('请求路径必须以 / 开头');
        const target = new URL(targetPath, window.location.origin);
        if (target.origin !== window.location.origin) throw new Error('请求路径必须属于当前 Mock 服务');
        const query = makeQuery(queryNode.value);
        for (const [name, value] of target.searchParams) query.append(name, value);
        target.search = query.toString();
        const headers = makeHeaders(headersNode.value);
        const hasBody = !['GET', 'HEAD'].includes(resolvedMethod) && bodyNode.value !== '';
        const options = { method: resolvedMethod, headers, credentials: 'same-origin' };
        if (hasBody) options.body = bodyNode.value;
        const curlParts = ['curl', '-X', shellQuote(resolvedMethod)];
        headers.forEach((value, name) => curlParts.push('-H', shellQuote(name + ': ' + value)));
        if (hasBody) curlParts.push('--data-raw', shellQuote(bodyNode.value));
        const requestUrl = window.location.origin + target.pathname + (target.search || '');
        curlParts.push(shellQuote(requestUrl));
        curlNode.textContent = curlParts.join(' ');
        setStatus('正在调用 ' + resolvedMethod + ' ' + target.pathname, '');
        const response = await fetch(target.href, options);
        const responseText = await response.text();
        responseStatusNode.textContent = response.status + ' ' + response.statusText;
        responseHeadersNode.textContent = Array.from(response.headers.entries())
          .map(([name, value]) => name + ': ' + value).join('\n') || '（无响应头）';
        responseBodyNode.textContent = responseText || '（空响应体）';
        setStatus('请求完成，HTTP ' + response.status, response.ok ? 'success' : 'error');
      } catch (error) {
        responseStatusNode.textContent = '请求失败';
        responseHeadersNode.textContent = '（无响应头）';
        responseBodyNode.textContent = error.message || String(error);
        setStatus(error.message || String(error), 'error');
      } finally {
        sendButton.disabled = false;
      }
    });

    document.querySelector('#share-copy-curl').addEventListener('click', () => {
      if (!curlNode.textContent.startsWith('curl ')) return setStatus('请先发送请求以生成 curl 命令', 'error');
      copyText(curlNode.textContent, '已复制 curl 命令').catch(error => setStatus(error.message || String(error), 'error'));
    });
    document.querySelector('#share-copy-link').addEventListener('click', () => {
      copyText(window.location.href, '已复制分享链接').catch(error => setStatus(error.message || String(error), 'error'));
    });

    loadExample().catch(error => setStatus(error.message || String(error), 'error'));
  })();
  </script>
</body>
</html>'''
