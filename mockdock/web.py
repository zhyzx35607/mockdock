"""静态浏览器界面。"""


def render_page() -> str:
    return r'''<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Mockdock · 本地接口</title>
  <style>
    :root {
      color-scheme: light;
      font-family: Inter, "Noto Sans CJK SC", "Microsoft YaHei", sans-serif;
      color: #172522;
      background: #f4f6f2;
      font-synthesis: none;
    }
    * { box-sizing: border-box; }
    body { margin: 0; min-width: 320px; }
    header {
      height: 68px; display: flex; align-items: center; justify-content: space-between;
      padding: 0 clamp(18px, 4vw, 56px); background: #fff; border-bottom: 1px solid #e4e9e2;
    }
    .brand { display: flex; align-items: center; gap: 11px; font-weight: 700; letter-spacing: -.03em; }
    .mark { width: 27px; height: 27px; border-radius: 8px; background: #155d4a; color: white; display: grid; place-items: center; font-size: 16px; }
    .brand small { color: #85918b; font-size: 12px; font-weight: 500; letter-spacing: 0; margin-left: 4px; }
    .local { display: flex; align-items: center; gap: 8px; color: #62716a; font-size: 12px; }
    .dot { height: 7px; width: 7px; border-radius: 50%; background: #28a178; box-shadow: 0 0 0 3px #e5f3ed; }
    main { max-width: 1440px; margin: 0 auto; padding: 36px clamp(18px, 4vw, 56px) 52px; }
    .intro { margin-bottom: 25px; }
    h1 { font-size: clamp(23px, 3vw, 31px); letter-spacing: -.045em; margin: 0 0 7px; }
    .intro p { margin: 0; color: #748078; font-size: 14px; }
    .workspace { display: grid; grid-template-columns: minmax(250px, 330px) minmax(0, 1fr); gap: 18px; align-items: start; }
    .panel { background: #fff; border: 1px solid #e4e9e2; border-radius: 12px; overflow: hidden; }
    .sidebar-head { padding: 17px 17px 13px; border-bottom: 1px solid #edf0ec; }
    .sidebar-title { display: flex; justify-content: space-between; align-items: center; font-size: 13px; font-weight: 650; margin-bottom: 13px; }
    .count { color: #76837c; font-size: 11px; font-weight: 500; }
    input[type="search"] { width: 100%; height: 35px; border: 1px solid #e3e9e3; border-radius: 7px; padding: 0 10px; color: #172522; font: inherit; font-size: 12px; outline: none; }
    input[type="search"]:focus, textarea:focus { border-color: #4b9b7e; box-shadow: 0 0 0 3px #e5f3ed; }
    .route-list { padding: 6px; max-height: 68vh; overflow: auto; }
    .route { width: 100%; display: block; text-align: left; padding: 11px 10px; border: 0; border-radius: 7px; background: transparent; color: inherit; cursor: pointer; }
    .route:hover { background: #f5f8f5; }
    .route.active { background: #edf5f0; }
    .route-top { display: flex; align-items: center; gap: 8px; margin-bottom: 5px; }
    .method { min-width: 43px; color: #276e58; font: 700 10px/1.8 "IBM Plex Mono", monospace; letter-spacing: .02em; }
    .route-path { overflow: hidden; white-space: nowrap; text-overflow: ellipsis; font: 12px "IBM Plex Mono", monospace; }
    .route-summary { padding-left: 51px; color: #7a8780; font-size: 11px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
    .detail { min-height: 510px; }
    .empty { padding: 64px 20px; color: #7a8780; text-align: center; font-size: 13px; }
    .detail-head { padding: 20px 22px; border-bottom: 1px solid #edf0ec; }
    .detail-title { display: flex; align-items: center; gap: 11px; flex-wrap: wrap; margin-bottom: 6px; }
    .detail-title .method { border-radius: 5px; padding: 1px 7px; background: #eaf4ee; text-align: center; }
    h2 { margin: 0; font: 500 17px "IBM Plex Mono", monospace; overflow-wrap: anywhere; }
    .summary { color: #748078; font-size: 13px; }
    .content { padding: 19px 22px 23px; }
    .section { margin-bottom: 21px; }
    .section-head { display: flex; align-items: center; justify-content: space-between; margin-bottom: 9px; }
    h3 { margin: 0; font-size: 12px; font-weight: 650; }
    .hint { color: #88938d; font-size: 11px; }
    pre, textarea { width: 100%; margin: 0; border: 1px solid #e8ece7; border-radius: 7px; background: #f8faf8; color: #35443d; font: 12px/1.6 "IBM Plex Mono", monospace; }
    pre { padding: 13px 14px; min-height: 67px; max-height: 230px; overflow: auto; white-space: pre-wrap; overflow-wrap: anywhere; }
    textarea { display: block; min-height: 105px; padding: 12px 14px; resize: vertical; outline: none; }
    .try-row { display: flex; align-items: center; gap: 12px; }
    button.send { border: 0; border-radius: 7px; padding: 9px 15px; color: white; background: #155d4a; font: inherit; font-size: 12px; font-weight: 600; cursor: pointer; }
    button.send:hover { background: #0e4c3b; }
    button.send:disabled { opacity: .65; cursor: wait; }
    .status { color: #748078; font-size: 11px; }
    .result { margin-top: 12px; }
    .result[hidden] { display: none; }
    .problem { color: #a34236; }
    @media (max-width: 760px) {
      header { height: 58px; }
      main { padding-top: 27px; }
      .workspace { grid-template-columns: 1fr; }
      .route-list { max-height: 240px; }
      .detail { min-height: 0; }
      .detail-head, .content { padding-left: 16px; padding-right: 16px; }
    }
  </style>
</head>
<body>
  <header>
    <div class="brand"><span class="mark">M</span><span>Mockdock <small>本地接口模拟</small></span></div>
    <div class="local"><span class="dot"></span>仅在本机运行</div>
  </header>
  <main>
    <div class="intro">
      <h1>接口浏览器</h1>
      <p>浏览文档中的路由，编辑请求示例并立即查看模拟响应。</p>
    </div>
    <div class="workspace">
      <aside class="panel" aria-label="接口列表">
        <div class="sidebar-head">
          <div class="sidebar-title"><span>可用接口</span><span class="count" id="count">加载中</span></div>
          <input id="search" type="search" placeholder="搜索路径或说明" aria-label="搜索接口">
        </div>
        <div class="route-list" id="routes"><div class="empty">正在读取接口…</div></div>
      </aside>
      <section class="panel detail" id="detail" aria-live="polite">
        <div class="empty">选择一个接口以查看示例</div>
      </section>
    </div>
  </main>
  <script>
    const routeList = document.getElementById('routes');
    const detail = document.getElementById('detail');
    const count = document.getElementById('count');
    const search = document.getElementById('search');
    let routes = [];
    let selected = -1;

    function pretty(value) {
      if (value === undefined || value === null) return '暂无示例';
      if (typeof value === 'string') {
        try { return JSON.stringify(JSON.parse(value), null, 2); }
        catch { return value; }
      }
      return JSON.stringify(value, null, 2);
    }

    function renderRoutes() {
      const query = search.value.trim().toLowerCase();
      const filtered = routes.map((route, index) => ({ route, index })).filter(({route}) =>
        !query || `${route.method} ${route.path} ${route.summary || ''}`.toLowerCase().includes(query));
      count.textContent = `${routes.length} 个`;
      routeList.replaceChildren();
      if (!filtered.length) {
        const empty = document.createElement('div');
        empty.className = 'empty';
        empty.textContent = routes.length ? '没有匹配的接口' : '文档中没有可用接口';
        routeList.append(empty);
        return;
      }
      for (const {route, index} of filtered) {
        const button = document.createElement('button');
        button.className = `route${selected === index ? ' active' : ''}`;
        button.type = 'button';
        const top = document.createElement('span');
        top.className = 'route-top';
        const method = document.createElement('span');
        method.className = 'method';
        method.textContent = String(route.method || '').toUpperCase();
        const path = document.createElement('span');
        path.className = 'route-path';
        path.textContent = route.path || '';
        top.append(method, path);
        const summary = document.createElement('span');
        summary.className = 'route-summary';
        summary.textContent = route.summary || '—';
        button.append(top, summary);
        button.addEventListener('click', () => selectRoute(index));
        routeList.append(button);
      }
    }

    function selectRoute(index) {
      selected = index;
      const route = routes[index];
      renderRoutes();
      detail.replaceChildren();

      const head = document.createElement('div');
      head.className = 'detail-head';
      const title = document.createElement('div');
      title.className = 'detail-title';
      const method = document.createElement('span');
      method.className = 'method';
      method.textContent = String(route.method || '').toUpperCase();
      const path = document.createElement('h2');
      path.textContent = route.path || '';
      title.append(method, path);
      const summary = document.createElement('div');
      summary.className = 'summary';
      summary.textContent = route.summary || '';
      head.append(title, summary);

      const content = document.createElement('div');
      content.className = 'content';
      content.append(makeSection('请求示例', route.request_example));
      const requestSection = document.createElement('div');
      requestSection.className = 'section';
      const requestHead = document.createElement('div');
      requestHead.className = 'section-head';
      const requestLabel = document.createElement('h3');
      requestLabel.textContent = '试发请求体';
      const requestHint = document.createElement('span');
      requestHint.className = 'hint';
      requestHint.textContent = '可编辑 JSON';
      requestHead.append(requestLabel, requestHint);
      const textarea = document.createElement('textarea');
      textarea.id = 'request-body';
      textarea.setAttribute('aria-label', '试发请求体 JSON');
      textarea.spellcheck = false;
      textarea.value = route.request_example == null ? '' : pretty(route.request_example);
      requestSection.append(requestHead, textarea);

      const tryRow = document.createElement('div');
      tryRow.className = 'try-row';
      const send = document.createElement('button');
      send.className = 'send';
      send.type = 'button';
      send.textContent = '发送试请求';
      const status = document.createElement('span');
      status.className = 'status';
      status.setAttribute('role', 'status');
      tryRow.append(send, status);

      const result = document.createElement('div');
      result.className = 'section result';
      result.hidden = true;
      const resultHead = document.createElement('div');
      resultHead.className = 'section-head';
      const resultLabel = document.createElement('h3');
      resultLabel.textContent = '试请求结果';
      resultHead.append(resultLabel);
      const output = document.createElement('pre');
      result.append(resultHead, output);

      send.addEventListener('click', async () => {
        let body;
        if (textarea.value.trim()) {
          try { body = JSON.parse(textarea.value); }
          catch {
            status.textContent = '请求体不是有效 JSON';
            status.className = 'status problem';
            return;
          }
        }
        send.disabled = true;
        status.className = 'status';
        status.textContent = '请求中…';
        result.hidden = false;
        output.textContent = '';
        try {
          const response = await fetch('/_mockdock/try', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({method: route.method, path: route.path, body})
          });
          const data = await response.json();
          output.textContent = pretty(data);
          status.textContent = response.ok ? `已返回（HTTP ${response.status}）` : `请求失败（HTTP ${response.status}）`;
          if (!response.ok) status.className = 'status problem';
        } catch (error) {
          output.textContent = String(error);
          status.textContent = '无法连接模拟服务';
          status.className = 'status problem';
        } finally {
          send.disabled = false;
        }
      });

      content.append(requestSection, tryRow, result);
      detail.append(head, content);
    }

    function makeSection(label, value) {
      const section = document.createElement('div');
      section.className = 'section';
      const head = document.createElement('div');
      head.className = 'section-head';
      const title = document.createElement('h3');
      title.textContent = label;
      head.append(title);
      const pre = document.createElement('pre');
      pre.textContent = pretty(value);
      section.append(head, pre);
      return section;
    }

    search.addEventListener('input', renderRoutes);
    fetch('/_mockdock/routes').then(response => {
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      return response.json();
    }).then(data => {
      routes = Array.isArray(data.routes) ? data.routes : [];
      renderRoutes();
      if (routes.length) selectRoute(0);
    }).catch(error => {
      count.textContent = '读取失败';
      routeList.replaceChildren();
      const message = document.createElement('div');
      message.className = 'empty';
      message.textContent = `无法读取接口列表：${error.message}`;
      routeList.append(message);
    });
  </script>
</body>
</html>'''
