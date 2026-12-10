
    (() => {
      const methods = ['get', 'post', 'put', 'patch', 'delete', 'head', 'options', 'trace'];
      const routeList = document.querySelector('#routes');
      const detail = document.querySelector('#detail');
      const sequenceView = document.querySelector('#sequence-view');
      const sequenceSteps = document.querySelector('#sequence-steps');
      const sequenceStatus = document.querySelector('#sequence-status');
      const sequenceResults = document.querySelector('#sequence-results');
      const sequenceName = document.querySelector('#sequence-name');
      const comparisonPage = document.querySelector('#comparison-page');
      const comparisonTab = document.querySelector('#comparison-tab');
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
      let active = -1;
      let contractChanges = [];
      let comparedFileNames = { before: '', after: '' };
      let fieldCounter = 0;
      let webhookConfig = { url: '' };
      let selectedEventId = null;
      let webhookEvents = [];
      let sequenceDraft = [];
      let savedSequences = [];
      let responseVariants = new Map();
      let requestRules = new Map();
      const requestRuleDrafts = new Map();
      const creatingVariantFor = new Set();
      let responseVariantLoadError = '';
      let requestRuleLoadError = '';
      const routesPage = document.querySelector('#routes-page');
      const sequencesTab = document.querySelector('#sequences-tab');
      const importPage = document.querySelector('#import-page');
      const routesTab = document.querySelector('#routes-tab');
      const importTab = document.querySelector('#import-tab');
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

      function el(tag, text, className) {
        const node = document.createElement(tag);
        if (text !== undefined) node.textContent = text;
        if (className) node.className = className;
        return node;
      }

      function showPage(page) {
        routesPage.hidden = page !== 'routes';
        sequenceView.hidden = page !== 'sequences';
        comparisonPage.hidden = page !== 'comparison';
        importPage.hidden = page !== 'import';
        routesTab.classList.toggle('active', page === 'routes');
        sequencesTab.classList.toggle('active', page === 'sequences');
        comparisonTab.classList.toggle('active', page === 'comparison');
        importTab.classList.toggle('active', page === 'import');
      }

      routesTab.addEventListener('click', () => showPage('routes'));
      comparisonTab.addEventListener('click', () => showPage('comparison'));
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
          harEntries.firstChild.firstChild.colSpan = 7;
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
          row.append(el('td', undefined));
          const preview = el('pre', entry.response_preview || '无响应体', 'har-preview');
          row.lastChild.append(preview);
          row.append(el('td', entry.selectable ? '可导入 JSON' : (entry.reason || '不可导入'), entry.selectable ? 'har-ok' : 'har-reason'));
          harEntries.append(row);
        });
        harSelectAll.checked = entries.some(entry => entry.selectable) && entries.filter(entry => entry.selectable).every(entry => {
          const checkbox = harEntries.querySelector('input[data-index="' + entry.index + '"]');
          return checkbox && checkbox.checked;
        });
        updateImportControls();
      }

      async function selectHarFile(file) {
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
        harEntries.firstChild.firstChild.colSpan = 7;
        harStatus.textContent = file ? '正在读取 HAR 文件…' : '选择 HAR 文件后即可预览。';
        harStatus.className = '';
        if (file) {
          try {
            const contents = await file.text();
            if (chosenHarFile !== file) return;
            harText = contents;
            harPreviewButton.disabled = false;
            harStatus.textContent = '文件已就绪。';
          } catch (error) {
            if (chosenHarFile !== file) return;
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
          if (!response.ok) throw new Error(result.error || 'HTTP ' + response.status);
          harPreviewRows = result.entries || [];
          renderHarRows(harPreviewRows);
          const eligible = harPreviewRows.filter(entry => entry.selectable).length;
          const missing = harPreviewRows.filter(entry => !entry.has_response_body).length;
          harStatus.textContent = '已读取 ' + harPreviewRows.length + ' 条记录，可导入 ' + eligible + ' 条 JSON 接口，其中 ' + missing + ' 条缺少响应体。';
        } catch (error) {
          harDocument = null;
          harPreviewRows = [];
          renderHarRows([]);
          harStatus.textContent = error instanceof SyntaxError ? 'HAR 文件不是有效的 JSON。' : '读取失败：' + error.message;
          harStatus.className = 'error';
        } finally {
          harPreviewButton.disabled = !harText;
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
          button.addEventListener('click', () => showRoute(index));
          routeList.append(button);
        });
      }

      function importedRoute(route) {
        return {
          method: route.method.toLowerCase(),
          path: route.path,
          summary: 'HAR 导入接口 · ' + route.status,
          status: route.status,
          responsePreview: route.response_preview,
          matchQuery: route.match_query || {},
          matching: route.query_matching || '精确匹配查询参数',
          isHar: true
        };
      }

      async function refreshHarRoutes() {
        const response = await fetch('/_mockdock/routes');
        if (!response.ok) throw new Error('HTTP ' + response.status);
        const result = await response.json();
        routes = routes.filter(route => !route.isHar).concat((result.routes || []).filter(route => route.is_har).map(importedRoute));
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

      function renderResponseVariantPanel(route, notice = '', failed = false) {
        const routeId = route.method.toUpperCase() + ' ' + route.path;
        const saved = responseVariants.get(routeId);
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
        const enabledVariants = variants.filter(item => item.enabled !== false);
        variants.forEach(variant => {
          const option = el('option', variant.name + ' · HTTP ' + variant.status + (variant.enabled === false ? ' · 已停用' : ''));
          option.value = variant.id;
          option.selected = variant.id === saved.selected;
          option.disabled = variant.enabled === false;
          selection.append(option);
        });
        selection.disabled = !saved || enabledVariants.length === 0;
        const addButton = el('button', saved
          ? (creatingVariantFor.has(routeId) ? '取消新增' : '新增场景')
          : '重新加载配置', 'secondary');
        addButton.id = 'response-variant-create';
        addButton.type = 'button';
        toolbar.append(selection, addButton);
        panel.append(title, help, toolbar);

        const status = el('p', notice || (saved ? '' : '无法读取此接口的响应变体配置：' + (responseVariantLoadError || '请重试加载。')), 'variant-status' + (failed || !saved ? ' error' : ''));
        status.id = 'response-variant-status';
        status.setAttribute('role', 'status');
        panel.append(status);

        const creating = creatingVariantFor.has(routeId);
        if (saved && (selected || creating)) {
          let generatedId = 'variant_' + Date.now().toString(36);
          while (variants.some(item => item.id === generatedId)) generatedId += 'x';
          const source = creating ? (selected || variants[0]) : selected;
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

          const latencyInput = el('input');
          latencyInput.id = 'response-variant-latency';
          latencyInput.type = 'number';
          latencyInput.min = '0';
          latencyInput.max = '120000';
          latencyInput.step = '1';
          latencyInput.value = creating ? '0' : String(source.latency_ms || 0);
          fields.append(field('响应延迟（毫秒）', latencyInput, '（0–120000）'));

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
                renderResponseVariantPanel(route, '响应场景已删除');
                refreshRequestRulePanel(route, '响应场景已删除');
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
              if (!Number.isInteger(latency) || latency < 0 || latency > 120000) {
                throw new Error('响应延迟必须是 0 到 120000 之间的整数毫秒');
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
                latency_ms: latency,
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
                renderResponseVariantPanel(route, '场景已创建，可从上方设为默认场景');
                refreshRequestRulePanel(route, '响应场景已创建');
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
                renderResponseVariantPanel(route, '响应场景已保存');
                refreshRequestRulePanel(route, '响应场景已保存');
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
          renderResponseVariantPanel(route);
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
            creatingVariantFor.delete(routeId);
            renderResponseVariantPanel(route, '当前响应已保存并生效');
            refreshRequestRulePanel(route, '当前响应已保存并生效');
          } catch (error) {
            selection.disabled = false;
            status.textContent = '切换失败：' + error.message;
            status.className = 'variant-status error';
          }
        });
        return panel;
      }

      async function requestResponseRuleApi(options) {
        const response = await fetch('/_mockdock/request-response-rules', options || {});
        let result = {};
        try { result = await response.json(); } catch (_) {}
        if (!response.ok) throw new Error(result.error || ('HTTP ' + response.status));
        return result;
      }

      function refreshRequestRulePanel(route, notice = '') {
        const current = document.querySelector('#request-response-rules');
        if (current && routes[active] === route) {
          current.replaceWith(renderRequestResponseRulesPanel(route, notice));
        }
      }

      function renderRequestResponseRulesPanel(route, notice = '', failed = false) {
        const routeId = route.method.toUpperCase() + ' ' + route.path;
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
        panel.append(el('p', '按顺序检查查询参数、请求头和 JSON 字段；一条规则中的条件必须全部满足。规则选择已有响应变体，未命中时使用默认响应。', 'scenario-description'));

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
              sourceChoice.addEventListener('change', () => {
                condition.source = sourceChoice.value;
                key.placeholder = condition.source === 'json' ? '例如 account.state' : '条件名称';
                expected.placeholder = condition.source === 'json' ? '比较值；JSON 数字或布尔值可直接输入' : '比较值';
                if (condition.op === 'equals') {
                  if (condition.source === 'json') {
                    try { condition.value = JSON.parse(expected.value); }
                    catch (_) { condition.value = expected.value; }
                  } else {
                    condition.value = expected.value;
                  }
                }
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
              [['equals', '等于'], ['missing', '不存在']].forEach(([value, label]) => {
                const option = el('option', label);
                option.value = value;
                option.selected = condition.op === value;
                operation.append(option);
              });
              const expected = el('input');
              expected.type = 'text';
              expected.placeholder = condition.source === 'json' ? '比较值；JSON 数字或布尔值可直接输入' : '比较值';
              expected.value = condition.value === undefined ? '' : (typeof condition.value === 'string' ? condition.value : JSON.stringify(condition.value));
              expected.disabled = condition.op === 'missing';
              expected.setAttribute('aria-label', '条件比较值');
              expected.addEventListener('input', () => {
                if (condition.source !== 'json') condition.value = expected.value;
                else {
                  try { condition.value = JSON.parse(expected.value); }
                  catch (_) { condition.value = expected.value; }
                }
              });
              operation.addEventListener('change', () => {
                condition.op = operation.value;
                expected.disabled = operation.value === 'missing';
              });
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
              rules: result.rules || draft,
              selected: result.default_response_id || defaultResponseId
            });
            requestRuleDrafts.delete(routeId);
            if (responseVariants.has(routeId)) {
              responseVariants.set(routeId, { ...responseVariants.get(routeId), selected: defaultResponseId });
            }
            refreshRequestRulePanel(route, '规则和默认响应已保存');
            const variantPanel = document.querySelector('#response-variants');
            if (variantPanel && routes[active] === route) {
              variantPanel.replaceWith(renderResponseVariantPanel(route, '默认响应已同步'));
            }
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

      function showImportedRoute(route) {
        detail.replaceChildren();
        const title = el('h1', route.summary);
        const subtitle = el('p', route.method.toUpperCase() + ' ' + route.path, 'subtitle');
        const matching = el('p', '匹配方式：方法、路径和查询参数精确匹配。', 'label');
        const queryPreview = el('pre', queryText(route.matchQuery));
        queryPreview.className = 'har-preview';
        const matchDetails = el('div', undefined, 'field');
        matchDetails.append(matching, queryPreview);
        detail.append(title, subtitle, matchDetails);

        const sendButton = el('button', '按记录参数发送', 'send');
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
          const query = new URLSearchParams();
          Object.entries(route.matchQuery).forEach(([name, values]) => {
            (Array.isArray(values) ? values : [values]).forEach(value => query.append(name, value));
          });
          const url = route.path + (query.size ? '?' + query.toString() : '');
          sendButton.disabled = true;
          status.textContent = '正在发送…';
          status.className = '';
          responseStatus.textContent = '请求中';
          responseBody.textContent = '';
          const started = performance.now();
          try {
            const result = await fetch(url, { method: route.method.toUpperCase() });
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

      function showRoute(index) {
        active = index;
        const route = routes[index];
        renderRoutes();
        if (route.isHar) {
          showImportedRoute(route);
          return;
        }
        detail.replaceChildren();
        const title = el('h1', route.operation.summary || route.path);
        const subtitle = el('p', route.method.toUpperCase() + ' ' + route.path + (route.operation.description ? ' · ' + route.operation.description : ''), 'subtitle');
        detail.append(title, subtitle);
        detail.append(renderResponseVariantPanel(route, responseVariantLoadError ? '读取响应变体配置失败：' + responseVariantLoadError : '', Boolean(responseVariantLoadError)));
        detail.append(renderRequestResponseRulesPanel(route, requestRuleLoadError ? '读取请求响应规则失败：' + requestRuleLoadError : '', Boolean(requestRuleLoadError)));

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

        const routeId = route.method.toUpperCase() + ' ' + route.path;
        const configuredRuleState = requestRules.get(routeId);
        const hasConfiguredRules = Boolean(configuredRuleState && Array.isArray(configuredRuleState.rules) && configuredRuleState.rules.length);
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
        const savedVariants = responseVariants.get(routeId);
        const scenarios = new Map();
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
        const allScenarioNames = Array.from(scenarios.keys());
        const scenarioNames = allScenarioNames.filter(name => scenarios.get(name).enabled !== false);
        const configuredDefaultName = savedVariants && savedVariants.selected != null
          ? String(savedVariants.selected)
          : (extension.default == null ? null : String(extension.default));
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
        const hasOpenAPIDefault = !savedVariants && scenarioNames.length > 0 && !configuredDefault;
        const scenarioSelect = el('select');
        scenarioSelect.id = 'scenario-select';
        scenarioSelect.setAttribute('aria-label', '响应场景');
        if (scenarioNames.length) {
          if (hasConfiguredRules) {
            const automaticOption = el('option', '按请求规则和默认场景自动选择');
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
              (scenario.latency_ms ? ' · 延迟 ' + scenario.latency_ms + ' 毫秒' : '') +
              (scenario.description ? ' · ' + scenario.description : '') + disabledLabel);
            option.value = name;
            option.disabled = scenario.enabled === false;
            scenarioSelect.append(option);
          });
          const globalValue = route.document['x-mockdock-global-scenario'];
          const globalScenario = globalValue == null ? null : String(globalValue);
          const initialScenario = [configuredDefault, globalScenario].find(name => name && scenarioNames.includes(name));
          scenarioSelect.value = hasConfiguredRules
            ? ''
            : (initialScenario || (hasOpenAPIDefault ? openAPIDefaultName : scenarioNames[0]));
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
          if (hasConfiguredRules && scenarioSelect.value === '') {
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
          const latency = selected.latency_ms ? ' · 延迟 ' + selected.latency_ms + ' 毫秒' : '';
          const description = selected.description ? ' · ' + selected.description : '';
          scenarioHint.textContent = '本次试请求将返回 HTTP ' + status + latency + description;
          detailScenarioHint.textContent = 'HTTP ' + status + latency + description + (configuredDefault === scenarioSelect.value ? ' · 接口默认场景' : '');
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
          if (scenarioNames.length && scenarioSelect.value) query.set('__scenario', scenarioSelect.value);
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
          if (hasConfiguredRules && scenarioSelect.value === '') return '自动选择请求规则或默认场景';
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
        const ruleOutcome = el('div', '等待请求结果', 'response-rule-info');
        const responseBody = el('pre', '等待请求');
        response.append(responseHead, ruleOutcome, responseBody);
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
            const decodeHeader = value => {
              if (!value) return '';
              try { return decodeURIComponent(value); } catch (_) { return value; }
            };
            const matchedRule = decodeHeader(result.headers.get('X-Mockdock-Matched-Rule'));
            const responseName = decodeHeader(result.headers.get('X-Mockdock-Response-Name'));
            const matchedScenario = decodeHeader(result.headers.get('X-Mockdock-Scenario-Name'));
            const matchedScenarioId = decodeHeader(result.headers.get('X-Mockdock-Scenario-Id'));
            ruleOutcome.textContent = (matchedScenario
              ? '命中场景：' + matchedScenario + (matchedScenarioId ? '（' + matchedScenarioId + '）' : '')
              : '命中场景：' + selectedScenarioName()) +
              (matchedRule ? ' · 命中规则：' + matchedRule : '') +
              (responseName && responseName !== matchedScenario ? ' · 返回响应：' + responseName : '');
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
            sendButton.textContent = '重新发送请求';
            scenarioSelect.disabled = !scenarioNames.length;
            detailScenarioSelect.disabled = !scenarioNames.length;
          }
        }

        sendButton.addEventListener('click', sendRequest);
        scenarioSelect.addEventListener('change', sendRequest);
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
            const ruleResult = await requestResponseRuleApi();
            requestRules = new Map((ruleResult.routes || []).map(route => [route.id, route]));
            requestRuleDrafts.clear();
            requestRuleLoadError = '';
          } catch (error) {
            requestRuleLoadError = error.message;
          }
          const byRoute = new Map(examples.routes.map(route => [route.method + ' ' + route.path, route.request_examples]));
          Object.entries(document.paths || {}).forEach(([path, pathItem]) => {
            methods.forEach(method => {
              const operation = pathItem[method];
              if (operation) routes.push({ document, path, method, operation, request_examples: byRoute.get(method.toUpperCase() + ' ' + path) });
            });
          });
          if (routes.length && sequenceDraft.length === 1 && sequenceDraft[0].path === '/') {
            sequenceDraft[0].path = routes[0].path;
            sequenceDraft[0].method = routes[0].method.toUpperCase();
            renderSequenceSteps();
          }
          routes.push(...(examples.routes || []).filter(route => route.is_har).map(importedRoute));
          renderRoutes();
          if (routes.length) showRoute(0);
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
      loadDocument();
      loadWebhookConfig();
      refreshWebhookEvents();
      setInterval(refreshWebhookEvents, 3000);
    })();
  