"""Host-rendered application settings for WorkSwarm 0.2.10 Personal on Windows."""
from __future__ import annotations

import asyncio
from collections.abc import Mapping
from datetime import datetime
import ipaddress
import os

from agent_gateway.extensions_v2.webui.models import (
    RenderNode, RenderStatus, RenderTarget, UiActionInput, UiActionOutput, UiRenderInput,
)

from .agione_catalog_details import valid_selection
from .agione_secrets import SecretStoreError
from .localization import load_language, save_language, translate
from .service import Service

PACKAGE = 'agione.workswarm'
SLOT = 'application.settings'
INSTANCE = 'workspace'
IJ = ' — '
LANGUAGE_ACTIONS = {'language_zh': 'zh', 'language_en': 'en'}

FIELDS = {
    'status': (), 'site_select': ('site',), 'models_refresh': ('filter',), 'model_save': ('key',),
    'key_usage': (), 'system_save': ('ak', 'sk'), 'credits_refresh': (), 'model_remove': (),
    'system_remove': (), 'confirm_model': (), 'confirm_system': (), 'public_protocol': (), 'signed_protocol': (),
    'advanced_open': (), 'advanced_close': (), 'model_edit': (), 'model_cancel': (),
    'system_edit': (), 'system_cancel': (),
    **dict.fromkeys(LANGUAGE_ACTIONS, ()),
}
VIEW_ACTIONS = {
    'advanced_open': {'advanced': True}, 'advanced_close': {}, 'model_edit': {'editing_model': True},
    'model_cancel': {}, 'system_edit': {'advanced': True, 'editing_system': True},
    'system_cancel': {'advanced': True},
}
ADVANCED_ACTIONS = frozenset({'system_save', 'credits_refresh', 'system_remove', 'confirm_system'})
FIELD_LENGTH = {'site': 512, 'filter': 120, 'key': 512, 'ak': 128, 'sk': 128}
ERRORS = {
    'invalid_site': '请输入可信且使用 HTTPS 的 AGIOne 站点地址。',
    'site_changed': '站点已在另一页面更改。请先点击载入本机配置。',
    'credential_store_unavailable': '无法访问本机加密配置。请确认 WorkSwarm 由同一 Windows 用户启动。',
    'site_store_unavailable': '无法读取本机站点配置。',
    'invalid_model_key': '请填写完整的模型调用密钥，不要保留空格和换行。',
    'not_a_model_key': '这不是模型调用密钥。请确认没有使用系统访问密钥或签名密钥。',
    'missing_model_key': '请先配置模型调用密钥。',
    'invalid_system_pair': '请填写同一组有效的系统访问密钥和签名密钥。',
    'invalid_system_ak': '系统访问密钥格式不符。请核对后再试。',
    'invalid_system_sk': '系统签名密钥格式不符。请核对后再试。',
    'missing_system_pair': '请先配置系统访问密钥和签名密钥。',
    'model_key_in_system_form': '请填写系统访问密钥，而不是模型调用密钥。',
    'no_quota_record': '平台未返回成员额度记录，未保存这组密钥。',
    'authentication_rejected': 'AGIOne 拒绝了凭据。请核对站点、密钥类型及有效期。',
    'not_permitted': '这组密钥没有查询权限。',
    'route_unavailable': '当前站点未开放此查询地址。',
    'credential_conflict': '平台无法确定这把密钥的额度，请检查密钥配置。',
    'selection_not_visible': '该模型已不在当前密钥的可见范围，请重新查询目录。',
    'unexpected_redirect': '站点返回了重定向，已停止查询。',
    'rate_limited': '查询太频繁，请稍后重试。',
    'timed_out': '查询超时，未确认本次结果。请稍后手动重试。',
    'network_error': '无法安全连接 AGIOne，请核对网络和证书。',
    'invalid_response': '平台返回的内容不符合预期，未更新结果。',
}
LABELS = {'KEY': '模型密钥', 'MEMBER': '成员', 'PROJECT': '项目', 'PERSONAL': '个人',
          'UNLIMITED': '不限额', 'NORMAL': '正常', 'WARNING': '接近上限', 'EXHAUSTED': '已用完',
          'UNAVAILABLE': '暂不可用', 'OVERDRAFT_IN_USE': '正在使用超额额度'}


def _port(value):
    if not value or len(value) > 5 or not value.isascii() or not value.isdecimal():
        return None
    port = int(value)
    return port if 1 <= port <= 65535 and str(port) == value else None


def _bound_desktop(ws, env, platform):
    front, gateway = _port(env.get('FRONTEND_PORT')), _port(env.get('WEB_PORT'))
    if (platform != 'nt' or env.get('WEB_HOST') != '127.0.0.1'
            or env.get('JIUWENSWARM_RUNTIME_WORKSPACE_READY') != '1'
            or not env.get('JIUWENSWARM_RECOVERY_SESSION_ID') or not front or not gateway or front == gateway):
        return False
    try:
        addr = ws.remote_address
        headers = ws.request_headers
        return (ipaddress.ip_address(addr[0]).is_loopback
                and headers.getlist('host') == [f'127.0.0.1:{gateway}']
                and headers.getlist('origin') == [f'http://127.0.0.1:{front}']
                and headers.getlist('sec-fetch-site') in ([], ['same-origin']))
    except (AttributeError, IndexError, TypeError, ValueError):
        return False


def desktop_connection(connection):
    # Only trust the connection stored by Gateway for the host-assigned id.
    # The request context carried in the browser event can be client-supplied.
    from agent_gateway.enterprise import is_enterprise
    from agent_gateway.extensions_v2.assembly import get_gateway_runtime
    if is_enterprise():
        return False
    runtime = get_gateway_runtime()
    channel = getattr(runtime, 'channel', None)
    lookup = getattr(channel, 'ws_by_id', None)
    return _bound_desktop(lookup(connection), os.environ, os.name) if callable(lookup) else False


def _text(value, **props):
    return RenderNode('Text', {'value': value, **props})


def _box(*nodes):
    return RenderNode('Box', {'direction': 'column', 'gap': 'sm'}, nodes)


def _row(*nodes):
    return RenderNode('Box', {'direction': 'row', 'gap': 'sm', 'align': 'center', 'wrap': True}, nodes)


def _card(title, *nodes):
    heading = (_text(title, strong=True),) if title else ()
    return RenderNode('Card', {'size': 'small'}, (_box(*heading, *nodes),))


def _key_heading(L, title, configured):
    tag = RenderNode('Tag', {'children': L('已保存' if configured else '未配置'),
                            'color': 'success' if configured else 'default'})
    return _row(_text(L(title), strong=True), tag)


def _button(label, action, *, site=None, model_id=None, form=None, tone='default', danger=False):
    args = ({'origin': site} if site is not None else {}) | ({'model_id': model_id} if model_id is not None else {})
    props = {'value': label, 'size': 'small', 'block': False, 'type': tone} | ({'form': form} if form else {})
    if danger:
        props['danger'] = True
    return RenderNode('Button', props, events={'ui.click': {'id': action, **({'args': args} if args else {})}})


def _form(action, fields, *, compact=False):
    def field(name, caption, secret, placeholder):
        length = FIELD_LENGTH[name]
        props = {'ariaLabel': caption, 'placeholder': placeholder, 'autoComplete': 'off', 'maxLength': length}
        if secret:
            props['type'] = 'password'
        elif compact:
            props['size'] = 'small'
        label = {} if compact else {'label': caption}
        return RenderNode('Form.Item', {'name': name, **label,
                          'rules': [{'required': name != 'filter', 'max': length}]}, (RenderNode('Input', props),))
    return RenderNode('Form', {'name': action, 'layout': 'inline' if compact else 'vertical',
                               'requiredMark': False, 'ariaLabel': fields[0][1]}, tuple(field(*f) for f in fields))


def _credits(value):
    if value is None:
        return IJ.strip()
    head, dot, tail = value.partition('.')
    # Group the integer string, not a binary floating-point conversion.
    return f'{int(head):,}{dot}{tail} credits'


def _when(value):
    return datetime.fromisoformat(value).astimezone().strftime('%Y-%m-%d %H:%M:%S')


def _amount_line(L, data, fields):
    return _text(' · '.join(L('{label}：{amount}', label=L(label), amount=_credits(data.get(key)))
                            for label, key in fields))


def _result(L, action, result, filter_text=''):
    site, current, data = result['site'], result['connections'], result.get('data')
    if action in ('model_save', 'models_refresh'):
        rows = data['models']
        match = filter_text.strip().casefold()
        matches = [r for r in rows if match in r['model_id'].casefold() or match in r.get('display_name', '').casefold()]
        body = [_text(L('显示 {shown} / {total} 个模型。只查目录，不验证推理；可用筛选查其余模型。',
                        shown=min(len(matches), 12), total=len(matches)))]
        if data['omitted_nonstandard_ids']:
            body.append(_text(L('{count} 条非标准标识未显示。', count=data['omitted_nonstandard_ids'])))
        tag = {True: L('支持'), False: L('不支持'), None: L('未声明')}
        for row in matches[:12]:
            id_ = row['model_id']
            title = row.get('display_name') or id_
            buttons = []
            if valid_selection([id_]):
                buttons.append(_button(L('查公开协议'), 'public_protocol', site=site, model_id=id_))
                if current['system']:
                    buttons.append(_button(L('用系统密钥查协议'), 'signed_protocol', site=site, model_id=id_))
            details = [_text(id_, code=True)] if title != id_ else []
            details.append(_text(L('文本输入与输出：{text} · 工具调用：{tools}', text=tag[row['text_to_text']],
                                   tools=tag[row['tool_calling']]), type='secondary'))
            if buttons:
                details.append(_row(*buttons))
            body.append(_card(title, *details))
        return _card(L('可用模型'), *body)
    if action == 'key_usage':
        def label(value):
            return L(LABELS[value])
        effective = L('不限额') if data['status'] == 'UNLIMITED' else _credits(data['effective_remaining'])
        body = [_text(L('当前有效剩余：{amount}', amount=effective), strong=True), _text(L(
            '{kind}密钥 · {status} · 数据时间：{time}（本机时间）',
            kind=label(data['key_type']), status=label(data['status']), time=_when(data['as_of'])))]
        if data['limiting_layers']:
            body.append(_text(L('限制来自：{layers}', layers=L('、').join(label(v) for v in data['limiting_layers']))))
        for q in data['layers']:
            timestamp = q['next_reset_at']
            cycle = {'DAILY': '每天', 'WEEKLY': '每周', 'MONTHLY': '每月', 'QUARTERLY': '每季度',
                     'YEARLY': '每年', 'NONE': '不定期重置'}.get(q['reset_cycle'], '周期未提供')
            body.append(_card(L('{layer}额度 · {status}', layer=label(q['type']), status=label(q['status'])),
                _text(L('{cycle} · 下次重置：{time}', cycle=L(cycle),
                        time=_when(timestamp) if timestamp else L('未提供时间')), strong=True),
                _text(L('本期开始：{time}', time=_when(q['period_started_at']) if q['period_started_at'] else L('未提供时间'))),
                _amount_line(L, q, (('已用','used'),('配置上限','configured_limit'),
                                    ('停止调用上限','hard_limit'),('距停止调用','remaining')))))
        balance = data['tenant_balance']
        if balance and balance['fetch_status'] == 'OK':
            value = _credits(balance['balance'])
            unit = balance['currency'] if balance['currency'] in ('CNY', 'USD') else 'credits'
            body.append(_text(L('租户余额（非密钥额度）：{amount} {unit}', amount=value.removesuffix(' credits'), unit=unit)))
        elif balance:
            body.append(_text(L('平台暂未返回租户余额。')))
        return _card(L('模型密钥额度 · 不是会话用量或账单'), *body)
    if action in ('system_save', 'credits_refresh'):
        if data['status'] == 'no_quota_record':
            return _card(L('个人消费额度'), _text(L('平台未返回成员额度记录。这不等于零或不限额。')))
        period = data.get('period')
        return _card(L('个人消费额度 · 不是租户余额'), _text(
            L('额度周期：{start} 至 {end}', **period) if period else L('额度周期：平台未提供'), strong=True),
            _text(L('已用：{used} · 上限：{limit} · 剩余：{remaining}', used=_credits(data['used']),
                    limit=L('不限额') if data['unlimited'] else _credits(data['quota_limit']),
                    remaining=L('不限额') if data['unlimited'] else _credits(data['remaining']))))
    if action in ('public_protocol', 'signed_protocol'):
        row, = data
        verified = {'openai/chat_completions':'OpenAI Chat Completions','openai/responses':'OpenAI Responses'}
        detail = verified.get(row.get('protocol')) if row['status'] == 'verified' else None
        return _card(L('发布协议'), _text(row['model_id'], code=True), _text(detail or L(
            '首选发布协议不在本应用支持范围。' if row['status'] == 'unsupported' else '未核实到匹配协议。')),
            _text(L('结果仅用于核对发布协议，不代表已验证推理。')))
    return None


def _model_card(L, site, saved, editing):
    heading = _key_heading(L, '模型调用密钥', saved)
    if saved and not editing:
        query = _row(
            _form('models_refresh', [('filter',L('按模型名称或标识筛选'),False,L('按模型名称或标识筛选（可选）'))], compact=True),
            _button(L('查询可用模型'), 'models_refresh', site=site, form='models_refresh', tone='primary'),
            _button(L('查询模型密钥额度'), 'key_usage', site=site))
        manage = _row(_button(L('更换模型密钥'), 'model_edit', site=site, tone='text'),
                      _button(L('移除本机模型密钥…'), 'confirm_model', site=site, tone='text', danger=True))
        return _card(None, _row(*heading.children, *manage.children), query)
    actions = [_button(L('验证并保存模型密钥'), 'model_save', site=site, form='model_save', tone='primary')]
    if saved:
        actions.append(_button(L('取消更换'), 'model_cancel', site=site))
    return _card(None, heading, _form('model_save', [('key',L('模型调用密钥'),True,L('从当前 AGIOne 站点复制'))]),
                 _row(*actions))


def _advanced_card(L, site, saved, expanded, editing):
    heading = _row(_text(L('高级选项'), strong=True),
                   _button(L('收起高级选项' if expanded else '展开高级选项'),
                           'advanced_close' if expanded else 'advanced_open', site=site, tone='text'))
    if not expanded:
        return _card(None, heading)
    body = [_key_heading(L, '系统访问密钥', saved),
            _text(L('用于查询个人消费额度或签名核对协议。签名密钥只在本机签名。'), type='secondary')]
    if saved and not editing:
        body.append(_row(_button(L('查询个人消费额度'), 'credits_refresh', site=site),
                         _button(L('更换系统密钥'), 'system_edit', site=site, tone='text'),
                         _button(L('移除本机系统密钥…'), 'confirm_system', site=site, tone='text', danger=True)))
    else:
        body.append(_form('system_save', [('ak',L('系统访问密钥'),True,L('访问密钥（AK）')),
                                          ('sk',L('系统签名密钥'),True,L('签名密钥（SK）'))]))
        actions = [_button(L('验证并保存系统密钥'), 'system_save', site=site, form='system_save', tone='primary')]
        if saved:
            actions.append(_button(L('取消更换'), 'system_cancel', site=site))
        body.append(_row(*actions))
    return _card(None, heading, *body)


def _view(state=None, *, action='status', result=None, filter_text='', notice=None, language='zh',
          authorized=True, confirmation=None, advanced=False, editing_model=False, editing_system=False):
    def L(key, **values):
        return translate(language, key, **values)
    if not authorized:
        title = 'AGIOne 仅支持 Windows 个人桌面版'
        detail = '请从 WorkSwarm 桌面版设置打开。当前连接未通过本机校验，未读取或提交密钥。'
        return _card(title, _text(detail), _text(translate('en', title), strong=True), _text(translate('en', detail)))
    switcher = _row(_text(L('界面语言'), type='secondary', size='small'), _button(
        L('English'), 'language_zh' if language == 'en' else 'language_en', tone='text'))
    note = _text(L('仅查询目录、发布协议和额度，不添加模型或发起推理。'), type='secondary', size='small')
    if state is None:
        return _box(switcher, _row(_button(L('载入本机配置'), 'status', tone='primary'),
                                    _text(L('打开设置不会访问 AGIOne。'), type='secondary')),
                    note, *([_text(L(notice), type='danger')] if notice else []))
    site, connections = state['site'], state['connections']
    site_card = _card(None, _row(_text(L('当前 AGIOne 站点'), strong=True), _text(site, code=True),
                                _button(L('重新载入本机配置'), 'status', tone='text')),
                      _row(_form('site_select', [('site',L('站点地址'),False,L('输入 HTTPS 站点地址'))], compact=True),
                           _button(L('切换站点'), 'site_select', site=site, form='site_select')))
    children = [switcher, site_card, _model_card(L, site, connections['model'], editing_model)]
    if notice:
        children.append(_text(L(notice), type='warning'))
    if confirmation:
        children.append(_card(L('仅移除此站点在本机保存的密钥'),
            _text(L('不会撤销 AGIOne 平台上的密钥。')),
            _row(_button(L('确认移除'), confirmation, site=site, danger=True),
                 _button(L('取消'), 'advanced_open' if confirmation == 'system_remove' else 'model_cancel', site=site))))
    if result is not None:
        rendered = _result(L, action, result, filter_text)
        if rendered is not None:
            children.append(rendered)
    return _box(*children, _advanced_card(L, site, connections['system'], advanced, editing_system), note)


class Extension:
    def __init__(self, service=None, allow=desktop_connection):
        self.service = service if service is not None else Service()
        self.allow = allow
        self.active = asyncio.Lock()  # Same Windows credential store: serialize saves and queries.

    def register(self, registrar):
        match = {'target.package_id': PACKAGE, 'target.slot_id': SLOT, 'target.instance_key': INSTANCE}
        for event in ('ui.ready', 'ui.click'):
            registrar.register_event_handler(event, self.handle, match, 'user')

    async def _show(self, ops, status, **view):
        target = RenderTarget(session_id='', slot_id=SLOT, instance_key=INSTANCE, scope='application')
        receipt = await ops.ui.render(UiRenderInput(target=target, root=_view(**view)))
        accepted = receipt.status is RenderStatus.DELIVERED
        return UiActionOutput(accepted=accepted, status=status if accepted else 'render_failed')

    async def handle(self, event, ops, next_handler):
        req = event.event_input
        if not isinstance(req, UiActionInput) or ops is None:
            return await next_handler(event)
        t = req.target
        if (t.session_id or t.resolved_scope != 'application' or
                (t.package_id, t.slot_id, t.instance_key) != (PACKAGE, SLOT, INSTANCE)):
            return await next_handler(event)
        payload = req.payload
        if not t.connection_id or not self.allow(t.connection_id):
            return await self._show(ops, 'local_only', authorized=False)
        language = load_language()

        async def show(status, **view):
            return await self._show(ops, status, language=language, **view)

        if req.event_type == 'ui.ready':
            return await show('ready')
        if req.event_type != 'ui.click' or not isinstance(payload, Mapping):
            return UiActionOutput(accepted=False, status='invalid_action')
        action, args, data = payload.get('action_id'), payload.get('args'), payload.get('data')
        if not isinstance(action, str) or action not in FIELDS or not isinstance(args, Mapping) or not isinstance(data, Mapping):
            return UiActionOutput(accepted=False, status='invalid_action')
        fields = FIELDS[action]
        protocol = action in ('public_protocol', 'signed_protocol')
        expected_args = set() if action == 'status' or action in LANGUAGE_ACTIONS else {'origin', 'model_id'} if protocol else {'origin'}
        if (set(args) != expected_args or set(data) != set(fields)
                or any(not isinstance(data[k], str) or len(data[k]) > FIELD_LENGTH[k] for k in fields)
                or (protocol and not valid_selection([args['model_id']]))):
            return UiActionOutput(accepted=False, status='invalid_action')
        if self.active.locked():
            return UiActionOutput(accepted=False, status='busy')
        async with self.active:
            if action in LANGUAGE_ACTIONS:
                new_language = LANGUAGE_ACTIONS[action]
                try:
                    save_language(new_language)
                except (OSError, SecretStoreError):
                    return await show('error', notice='无法保存界面语言。请检查本机配置目录是否可写。')
                # Only the display preference is written; config/credentials stay untouched.
                return await self._show(ops, 'language_changed', language=new_language)
            try:
                async with asyncio.timeout(3.4):  # below Gateway's request deadline; never fall through with form data
                    state = await self.service._dispatch('status', {})
                    if not state['ok']:
                        return await show('error', notice=ERRORS.get(state['code'], '本机配置无法读取。'))
                    if action == 'status':
                        return await show('configured', state=state)
                    if args['origin'] != state['site']:
                        return await show('site_changed', state=state, notice=ERRORS['site_changed'])
                    if action in VIEW_ACTIONS:
                        return await show('view_changed', state=state, **VIEW_ACTIONS[action])
                    if action in ('confirm_model', 'confirm_system'):
                        return await show('confirmation', state=state,
                                                confirmation=action.split('_')[1]+'_remove', advanced=action in ADVANCED_ACTIONS)
                    values = {'origin': args['origin']}
                    values.update({k: data[k].strip() for k in fields if k != 'filter'})
                    if protocol:
                        values.update(ids=[args['model_id']], signed=action == 'signed_protocol')
                    result = await self.service._dispatch('protocols' if protocol else action, values)
                    if not result['ok']:
                        return await show('error', state=state, notice=ERRORS.get(result['code'], '未完成本次操作。'),
                                                advanced=action in ADVANCED_ACTIONS,
                                                editing_model=action == 'model_save', editing_system=action == 'system_save')
                    affected = {'model_save':'已验证并保存模型密钥。', 'system_save':'已验证并保存系统密钥。',
                                'model_remove':'已移除本机模型密钥。', 'system_remove':'已移除本机系统密钥。',
                                'site_select':'站点已切换；未向新站点发起查询。'}
                    return await show('ok', state=result, action=action, result=result,
                                            filter_text=data.get('filter',''), notice=affected.get(action),
                                            advanced=action in ADVANCED_ACTIONS)
            except TimeoutError:
                return await show('timeout', notice=ERRORS['timed_out'])
            except Exception:
                # Do not log raw event or exception objects: they may contain form values.
                return UiActionOutput(accepted=False, status='extension_error')


def create_extension():
    return Extension()
