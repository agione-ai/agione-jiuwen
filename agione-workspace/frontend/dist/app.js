(() => {
  'use strict';
  const el = id => document.getElementById(id);
  const hosts = new Set(['127.0.0.1', 'localhost', '[::1]']);
  const local = url => ['http:', 'https:'].includes(url.protocol) && hosts.has(url.hostname);
  const socketPath = '/ws/agione-workspace/v1';
  const actions = ['model', 'system'];
  const pageSize = 15;
  let connections = {model: false, system: false};
  let busy = false;
  let deleting = '';
  let modelData = null;
  let page = 0;
  let origin = '';
  const selected = new Set();
  const protocols = new Map();
  const quotaLabels = {UNAVAILABLE: '暂不可用', EXHAUSTED: '已用完', OVERDRAFT_IN_USE: '正在使用超额额度', WARNING: '接近上限', NORMAL: '正常', UNLIMITED: '不限额'};
  const layerLabels = {KEY: '模型密钥', MEMBER: '成员', PROJECT: '项目'};
  const cycleLabels = {DAILY: '每天重置', WEEKLY: '每周重置', MONTHLY: '每月重置', QUARTERLY: '每季度重置', YEARLY: '每年重置'};
  const weekdays = ['周日', '周一', '周二', '周三', '周四', '周五', '周六'];
  const alerts = {NORMAL: '正常', LOW: '余额偏低', CRITICAL: '余额告急', EMPTY: '余额不足'};
  const messages = {
    invalid_site: '请输入受信任的 HTTPS 站点地址，不要附带账户信息、查询参数或其他路径。',
    site_changed: '站点已在另一个页面切换。请重新打开 AGIOne 后再操作。',
    site_store_unavailable: '无法读取本机的站点设置。',
    invalid_model_selection: '请选择 1 至 16 个模型。',
    selection_not_visible: '选中的模型已不在这把密钥的可用范围。请刷新目录后重选。',
    credential_conflict: '平台暂不能为这把密钥确定唯一的额度，请在 AGIOne 中检查密钥配置。',
    transport: '无法连接本机应用。请从 WorkSwarm 个人桌面版左栏打开 AGIOne；如仍失败，请完全退出后重新启动。',
    invalid_model_key: '未发往 AGIOne：请输入一整条模型调用密钥，不要保留空格或换行。',
    not_a_model_key: '未发往 AGIOne：这是签名密钥或已保存的系统访问密钥。请从「模型调用密钥」复制。',
    invalid_system_pair: '未发往 AGIOne：两个字段格式都不符。请从同一组系统访问密钥复制访问密钥（AK）和签名密钥（SK）。',
    invalid_system_ak: '未发往 AGIOne：访问密钥（AK）格式不符。请核对是否复制完整，并填在左侧。',
    invalid_system_sk: '未发往 AGIOne：签名密钥（SK）格式不符。请核对是否复制完整，并填在右侧。',
    model_key_in_system_form: '未发往 AGIOne：这里填的是已保存的模型调用密钥。请换成与签名密钥同组的系统访问密钥。',
    no_quota_record: 'AGIOne 已响应，但没有返回这个成员的个人额度记录，未保存这组密钥。',
    missing_model_key: '尚未配置模型调用密钥。',
    missing_system_pair: '尚未配置系统访问密钥和签名密钥。',
    authentication_rejected: 'AGIOne 拒绝了身份验证（401）。请核对密钥类型、有效期及来源。',
    not_permitted: 'AGIOne 未授予这组凭据查询权限（403）。请检查该账户的授权。',
    route_unavailable: 'AGIOne 暂未开放此查询地址。请检查当前部署与开放范围。',
    rate_limited: 'AGIOne 查询过于频繁，请稍后再手动刷新。',
    timed_out: '查询超时。请检查网络后再手动刷新。',
    network_error: '本机无法连接 AGIOne，请检查网络。',
    service_unavailable: 'AGIOne 暂时无法完成查询。',
    invalid_response: 'AGIOne 返回的数据与预期格式不一致，未更新结果。',
    unexpected_redirect: 'AGIOne 查询发生了意外跳转，应用未跟随该地址。',
    credential_store_unavailable: '无法访问当前 Windows 用户的加密凭据文件。请确认 WorkSwarm 由同一 Windows 用户启动。',
    busy: '另一项查询正在执行，完成后再试。',
    unexpected_error: '本次操作未完成。',
  };

  function inLocalWorkspace() {
    if (!local(location) || window.top === window) return false;
    const origins = location.ancestorOrigins;
    if (origins && origins.length) {
      return Array.from(origins).every(origin => { try { return local(new URL(origin)); } catch { return false; } });
    }
    try { return local(window.top.location) && window.parent === window.top; } catch { return false; }
  }

  function rpc(action, fields = {}) {
    return new Promise((resolve, reject) => {
      const url = new URL(socketPath, location.origin);
      url.protocol = location.protocol === 'https:' ? 'wss:' : 'ws:';
      const ws = new WebSocket(url);
      const timer = setTimeout(() => finish(false), 14000);
      let finished = false;
      function finish(ok, value) {
        if (finished) return;
        finished = true;
        clearTimeout(timer);
        if (ws.readyState < WebSocket.CLOSING) ws.close();
        if (ok) resolve(value); else reject(new Error('transport'));
      }
      ws.addEventListener('open', () => {
        const binding = action === 'status' ? {} : {origin};
        try { ws.send(JSON.stringify({action, ...binding, ...fields})); } catch { finish(false); }
        for (const key of Object.keys(fields)) fields[key] = '';
      }, {once: true});
      ws.addEventListener('message', event => {
        try {
          const response = JSON.parse(event.data);
          if (typeof response?.ok !== 'boolean') { finish(false); return; }
          finish(true, response);
        } catch { finish(false); }
      }, {once: true});
      ws.addEventListener('error', () => finish(false), {once: true});
      ws.addEventListener('close', () => finish(false), {once: true});
    });
  }

  function setButtons() {
    for (const group of actions) {
      const configured = connections[group] === true;
      el(`${group}-state`).textContent = configured ? '已配置' : '未配置';
      el(`${group}-state`).dataset.configured = String(configured);
      el(`${group}-refresh`).disabled = busy || !configured;
      el(`${group}-remove`).hidden = !configured;
      el(`${group}-remove`).disabled = busy;
      for (const node of el(`${group}-form`).elements) node.disabled = busy;
    }
    for (const node of el('site-form').elements) node.disabled = busy;
    el('key-usage-refresh').disabled = busy || !connections.model;
    el('protocol-count').textContent = `已选 ${selected.size} / 16`;
    el('protocol-clear').disabled = busy || selected.size === 0;
    el('protocol-public').disabled = busy || !connections.model || selected.size === 0;
    el('protocol-signed').disabled = el('protocol-public').disabled || !connections.system;
    for (const box of el('model-rows').querySelectorAll('input')) box.disabled = busy || (!box.checked && selected.size >= 16);
  }

  function notice(group, text, error = false) {
    const node = el(`${group}-message`);
    node.textContent = text;
    node.hidden = !text;
    node.dataset.kind = error ? 'error' : 'info';
  }

  function markTime(group, timestamp) {
    const date = new Date(timestamp);
    el(`${group}-time`).textContent = Number.isNaN(date.getTime()) ? '' :
      `最后成功查询：${new Intl.DateTimeFormat('zh-CN', {dateStyle: 'medium', timeStyle: 'medium'}).format(date)}`;
  }

  function modelRows() {
    const rows = modelData?.models ?? [];
    const query = el('model-filter').value.trim().toLowerCase();
    const matches = rows.filter(row => row.model_id.toLowerCase().includes(query) || row.display_name?.toLowerCase().includes(query));
    const max = Math.max(1, Math.ceil(matches.length / pageSize));
    page = Math.max(0, Math.min(page, max - 1));
    const tbody = el('model-rows');
    tbody.replaceChildren();
    const label = val => val === true ? '支持' : val === false ? '不支持' : '未声明';
    for (const row of matches.slice(page * pageSize, (page + 1) * pageSize)) {
      const tr = tbody.insertRow();
      const box = document.createElement('input');
      box.type = 'checkbox';
      box.setAttribute('aria-label', `选择 ${row.model_id}`);
      box.checked = selected.has(row.model_id);
      box.disabled = busy || (!box.checked && selected.size >= 16);
      box.addEventListener('change', () => {
        if (box.checked) selected.add(row.model_id);
        else selected.delete(row.model_id);
        setButtons();
      });
      tr.insertCell().append(box);
      const model = tr.insertCell();
      if (row.display_name) {
        const name = document.createElement('strong');
        name.textContent = row.display_name;
        model.append(name);
      }
      const id = document.createElement('code');
      id.textContent = row.model_id;
      model.append(id);
      tr.insertCell().textContent = label(row.text_to_text);
      tr.insertCell().textContent = label(row.tool_calling);
      const detail = protocols.get(row.model_id);
      tr.insertCell().textContent = !detail ? '未查询' : detail.status === 'verified' ?
        (detail.protocol === 'openai/responses' ? 'OpenAI Responses' : 'OpenAI Chat Completions') :
        detail.status === 'unsupported' ? '首选协议不在支持范围' : '未核实';
    }
    el('model-count').textContent = `显示 ${matches.length} / ${rows.length} 个模型`;
    el('page-number').textContent = `第 ${page + 1} / ${max} 页`;
    el('prev-page').disabled = page === 0;
    el('next-page').disabled = page + 1 >= max;
  }

  function showAmount(node, value, {unit = 'credits', unlimited = false, inline = false} = {}) {
    node.replaceChildren();
    if (unlimited || typeof value !== 'string' || !/^-?[0-9]+(?:\.[0-9]+)?$/.test(value)) {
      node.textContent = unlimited ? '不限额' : '—';
      return;
    }
    // Only group the integer part. Do not round, abbreviate, or convert to Number.
    const sign = value.startsWith('-') ? '-' : '';
    const [integer, fraction] = value.slice(sign.length).split('.');
    const grouped = integer.replace(/\B(?=(\d{3})+(?!\d))/g, ',');
    const text = `${sign}${grouped}${fraction === undefined ? '' : `.${fraction}`}`;
    const readout = document.createElement('span');
    readout.className = inline ? 'amount-readout amount-readout-inline' : 'amount-readout';
    const number = document.createElement('span');
    number.className = 'amount-number';
    number.textContent = text;
    if (text.length > 18) {
      number.tabIndex = 0;
      number.title = `${text} ${unit}`;
    }
    const suffix = document.createElement('span');
    suffix.className = 'amount-unit';
    suffix.textContent = unit;
    readout.append(number, suffix);
    node.append(readout);
  }

  function clock(value) {
    if (!value) return '—';
    const dt = new Date(value);
    return Number.isNaN(dt.getTime()) ? '—' : new Intl.DateTimeFormat('zh-CN', {dateStyle: 'medium', timeStyle: 'medium'}).format(dt);
  }

  function friendlyDay(value, dateOnly = false) {
    if (!value) return '';
    const date = new Date(dateOnly ? `${value}T00:00:00Z` : value);
    if (Number.isNaN(date.getTime())) return '';
    const [year, month, day, dow] = dateOnly ?
      [date.getUTCFullYear(), date.getUTCMonth(), date.getUTCDate(), date.getUTCDay()] :
      [date.getFullYear(), date.getMonth(), date.getDate(), date.getDay()];
    const displayDay = `${year}年${month + 1}月${day}日（${weekdays[dow]}）`;
    if (dateOnly) return displayDay;
    const pad = part => String(part).padStart(2, '0');
    const seconds = date.getSeconds();
    return `${displayDay} ${pad(date.getHours())}:${pad(date.getMinutes())}${seconds ? `:${pad(seconds)}` : ''}`;
  }

  function timeNode(value, text) {
    const node = document.createElement('time');
    node.dateTime = value;
    node.textContent = text;
    return node;
  }

  function layerSchedule(layer) {
    const panel = document.createElement('div');
    panel.className = 'layer-schedule';
    const next = friendlyDay(layer.next_reset_at);
    const start = friendlyDay(layer.period_started_at);
    const line = document.createElement('p');
    const label = document.createElement('strong');
    label.className = 'schedule-next';
    const cycle = cycleLabels[layer.reset_cycle];
    label.textContent = next ? '下次重置' : layer.reset_cycle === 'NONE' ? '不重置' : '暂无重置时间';
    line.append(label);
    if (next) line.append(timeNode(layer.next_reset_at, next));
    if (cycle || (next && !layer.reset_cycle)) {
      const cadence = document.createElement('span');
      cadence.className = 'schedule-cycle';
      cadence.textContent = cycle ?? '周期未提供';
      line.append(cadence);
    }
    panel.append(line);
    const from = document.createElement('p');
    from.className = 'help schedule-start';
    from.append('本期开始：', start ? timeNode(layer.period_started_at, start) : '—');
    panel.append(from);
    return panel;
  }

  function showKeyUsage(data) {
    showAmount(el('key-usage-effective'), data.effective_remaining, {unlimited: data.status === 'UNLIMITED', inline: true});
    const limited = data.limiting_layers.map(type => layerLabels[type]).join('、');
    el('key-usage-state').textContent = `${data.key_type === 'PROJECT' ? '项目密钥' : '个人密钥'} · ${quotaLabels[data.status]}${limited ? ` · 受限于${limited}额度` : ''}`;
    const list = el('key-usage-layers');
    list.replaceChildren();
    for (const layer of data.layers) {
      const item = document.createElement('section');
      item.className = 'quota-layer';
      const title = document.createElement('h3');
      title.textContent = `${layerLabels[layer.type]}额度 · ${quotaLabels[layer.status]}`;
      const schedule = layerSchedule(layer);
      const values = document.createElement('dl');
      values.className = 'quota-values';
      for (const [label, value] of [['已用', layer.used], ['配置上限', layer.configured_limit], ['停止调用上限', layer.hard_limit], ['距停止调用', layer.remaining]]) {
        const pair = document.createElement('div');
        const dt = document.createElement('dt');
        const dd = document.createElement('dd');
        dt.textContent = label;
        showAmount(dd, value);
        pair.append(dt, dd);
        values.append(pair);
      }
      item.append(title, schedule, values);
      list.append(item);
    }
    const balance = data.tenant_balance;
    const balanceNode = el('key-usage-balance');
    balanceNode.hidden = !balance;
    balanceNode.replaceChildren();
    if (balance?.fetch_status === 'OK') {
      const number = document.createElement('strong');
      showAmount(number, balance.balance, {unit: ['CREDIT', 'CREDITS'].includes(balance.currency) ? 'credits' : balance.currency, inline: true});
      balanceNode.append('租户余额：', number, ` · ${alerts[balance.alert_level]} · 截至 ${clock(balance.as_of)}（非密钥额度）`);
    } else if (balance) {
      balanceNode.textContent = '租户余额未能读取，不影响密钥额度。';
    }
    el('key-usage-time').textContent = `平台数据截至：${clock(data.as_of)}（本机时间）`;
    el('key-usage-results').hidden = false;
  }

  function clearGroup(group) {
    if (group === 'model') {
      modelData = null; page = 0; selected.clear(); protocols.clear();
      el('model-results').hidden = true;
      el('model-rows').replaceChildren();
      el('model-filter').value = '';
      el('key-usage-results').hidden = true;
      el('key-usage-balance').hidden = true;
      el('key-usage-layers').replaceChildren();
      for (const id of ['key-usage-effective', 'key-usage-state', 'key-usage-time', 'key-usage-balance']) el(id).textContent = '';
      notice('key-usage', '');
      notice('protocol', '');
    } else {
      protocols.clear();
      if (modelData) modelRows();
      notice('protocol', '');
      el('credits-results').hidden = true;
      el('quota-period-banner').hidden = true;
      delete el('quota-period-banner').dataset.known;
      for (const id of ['quota-limit', 'quota-used', 'quota-remaining', 'quota-period', 'quota-period-start']) el(id).textContent = '';
      el('quota-period-start').hidden = true;
    }
    el(`${group}-time`).textContent = '';
  }

  function showSite(state) {
    if (origin !== state.site) {
      for (const group of actions) {
        clearGroup(group);
        notice(group, '');
        el(`${group}-form`).reset();
        el(`${group}-config`).open = !state.connections[group];
      }
    }
    origin = state.site;
    connections = state.connections;
    el('current-site').textContent = origin;
    el('site-input').value = origin;
  }

  async function queryExtra(group, action, fields = {}) {
    if (busy) return;
    busy = true;
    setButtons();
    if (group === 'protocol') {
      for (const id of fields.ids) protocols.delete(id);
      modelRows();
    }
    notice(group, group === 'site' ? '正在切换本机站点…' : '正在查询 AGIOne…');
    try {
      const result = await rpc(action, fields);
      if (!result.ok) {
        const previous = group === 'key-usage' && !el('key-usage-results').hidden ? ' 仍显示上一次成功的额度。' : '';
        notice(group, (messages[result.code] || messages.unexpected_error) + previous, true);
        return;
      }
      if (group === 'site') {
        showSite(result);
        el('site-config').open = false;
        notice(group, '已切换。此操作未向站点发起请求。');
      } else if (group === 'key-usage') {
        showKeyUsage(result.data);
        notice(group, '模型密钥额度已更新。');
      } else {
        for (const row of result.data) protocols.set(row.model_id, row);
        modelRows();
        const verified = result.data.filter(row => row.status === 'verified').length;
        notice(group, `已核实 ${verified} / ${result.data.length} 个首选协议。未核实不表示不可调用。`);
      }
    } catch {
      notice(group, group === 'site' ? '连接中断，无法确认是否已切换。请重新打开应用核对站点。' : messages.transport, true);
    } finally {
      busy = false;
      setButtons();
    }
  }

  function showResults(group, data, stamp) {
    markTime(group, stamp);
    if (group === 'model') {
      modelData = data;
      page = 0;
      selected.clear();
      protocols.clear();
      notice('protocol', '');
      el('model-results').hidden = false;
      modelRows();
      if (data.omitted_nonstandard_ids) return `查询成功；${data.omitted_nonstandard_ids} 条异常模型标识未显示。`;
      return data.models.length ? '模型目录已更新。' : '这把密钥当前没有可见模型。';
    }
    const noRecord = data.status === 'no_quota_record';
    el('credits-results').hidden = noRecord;
    const periodBanner = el('quota-period-banner');
    periodBanner.hidden = noRecord;
    const end = friendlyDay(data.period?.end, true);
    const start = friendlyDay(data.period?.start, true);
    const knownPeriod = !noRecord && Boolean(end && start);
    periodBanner.dataset.known = String(knownPeriod);
    el('quota-period-label').textContent = knownPeriod ? '本期截至' : '额度周期';
    el('quota-period').replaceChildren(knownPeriod ? timeNode(data.period.end, end) : noRecord ? '' : '平台未提供周期');
    el('quota-period-start').hidden = !knownPeriod;
    el('quota-period-start').replaceChildren(...(knownPeriod ? ['本期开始：', timeNode(data.period.start, start)] : []));
    if (noRecord) return 'AGIOne 未返回成员额度记录；这不等于零或不限额。';
    showAmount(el('quota-limit'), data.quota_limit, {unlimited: data.unlimited});
    showAmount(el('quota-used'), data.used);
    showAmount(el('quota-remaining'), data.remaining, {unlimited: data.unlimited});
    return '个人额度已更新。';
  }

  async function run(group, action, fields = {}) {
    if (busy) return;
    busy = true;
    setButtons();
    notice(group, action.endsWith('_remove') ? '正在移除本机配置…' : '正在查询 AGIOne…');
    try {
      const result = await rpc(action, fields);
      if (!result.ok) {
        const preserve = action.endsWith('_save') ? ' 原配置未更改；输入框已清空，请重新粘贴。' :
          el(`${group}-time`).textContent ? ' 仍显示上一次成功查询的结果。' : '';
        notice(group, (messages[result.code] || messages.unexpected_error) + preserve, true);
        return;
      }
      connections = result.connections;
      if (action.endsWith('_remove')) {
        clearGroup(group);
        el(`${group}-config`).open = true;
        notice(group, '已从本机移除，不会撤销 AGIOne 上的密钥。');
      } else {
        if (action.endsWith('_save')) clearGroup(group);
        const summary = showResults(group, result.data, result.checked_at);
        if (action.endsWith('_save')) el(`${group}-config`).open = false;
        notice(group, (action.endsWith('_save') ? '已验证并加密保存。' : '') + summary);
      }
    } catch {
      notice(group, action.endsWith('_save') || action.endsWith('_remove') ?
        '连接中断，无法确认操作是否完成。请重新打开页面查看当前配置状态。' : messages.transport, true);
    } finally {
      for (const key of Object.keys(fields)) fields[key] = '';
      busy = false;
      setButtons();
    }
  }

  function bind() {
    el('site-form').addEventListener('submit', event => {
      event.preventDefault();
      void queryExtra('site', 'site_select', {site: el('site-input').value.trim()});
    });
    el('site-official').addEventListener('click', () => void queryExtra('site', 'site_select', {site: 'https://agione.pro'}));
    el('key-usage-refresh').addEventListener('click', () => void queryExtra('key-usage', 'key_usage'));
    el('protocol-public').addEventListener('click', () => void queryExtra('protocol', 'protocols', {ids: Array.from(selected), signed: false}));
    el('protocol-signed').addEventListener('click', () => void queryExtra('protocol', 'protocols', {ids: Array.from(selected), signed: true}));
    el('protocol-clear').addEventListener('click', () => { selected.clear(); modelRows(); setButtons(); });
    el('model-form').addEventListener('submit', event => {
      event.preventDefault();
      const key = el('model-key').value.trim();
      el('model-key').value = '';
      void run('model', 'model_save', {key});
    });
    el('system-form').addEventListener('submit', event => {
      event.preventDefault();
      const ak = el('system-ak').value.trim();
      const sk = el('system-sk').value.trim();
      el('system-ak').value = '';
      el('system-sk').value = '';
      void run('system', 'system_save', {ak, sk});
    });
    el('model-refresh').addEventListener('click', () => void run('model', 'models_refresh'));
    el('system-refresh').addEventListener('click', () => void run('system', 'credits_refresh'));
    el('model-filter').addEventListener('input', () => { page = 0; modelRows(); });
    el('prev-page').addEventListener('click', () => { page--; modelRows(); });
    el('next-page').addEventListener('click', () => { page++; modelRows(); });
    for (const group of actions) el(`${group}-remove`).addEventListener('click', () => {
      deleting = group;
      el('remove-description').textContent = group === 'model' ?
        '这会移除本机保存的模型调用密钥，个人额度连接不变。' : '这会移除本机保存的系统 AK/SK，模型目录连接不变。';
      el('remove-dialog').showModal();
    });
    el('remove-cancel').addEventListener('click', () => el('remove-dialog').close());
    el('remove-confirm').addEventListener('click', () => {
      const group = deleting;
      el('remove-dialog').close();
      if (actions.includes(group)) void run(group, `${group}_remove`);
    });
  }

  async function start() {
    if (!inLocalWorkspace()) { el('link-status').textContent = messages.transport; return; }
    try {
      const status = await rpc('status');
      if (!status.ok) { el('link-status').textContent = messages[status.code] || messages.unexpected_error; return; }
      showSite(status);
      el('link-status').textContent = '本机应用已连接 · 仅在你主动操作时查询 AGIOne';
      el('panels').hidden = false;
      bind();
      for (const group of actions) el(`${group}-config`).open = !connections[group];
      setButtons();
    } catch { el('link-status').textContent = messages.transport; }
  }
  void start();
})();
