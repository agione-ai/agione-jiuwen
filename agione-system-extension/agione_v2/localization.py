"""WorkSwarm settings copy and a non-secret per-user display preference."""
from .agione_secrets import SecretStoreError, atomic_write, credential_root

LANGUAGES = ('zh', 'en')


def _path():
    return credential_root() / 'display-language.v1.txt'


def load_language():
    try:
        with _path().open('rb') as stream:
            return 'en' if stream.read(4) == b'en\n' else 'zh'
    except (OSError, SecretStoreError):
        return 'zh'


def save_language(language):
    if language not in LANGUAGES:
        raise ValueError('unsupported language')
    atomic_write(_path(), (language + '\n').encode('ascii'))


def translate(language, key, **values):
    # Require a translation entry even in Chinese, so missing UI copy fails in tests.
    english = EN[key]
    return (english if language == 'en' else key).format(**values)


EN = {
    '请输入可信且使用 HTTPS 的 AGIOne 站点地址。': 'Enter a trusted AGIOne site address that uses HTTPS.',
    '站点已在另一页面更改。请先点击载入本机配置。': 'The site changed in another view. Reload the local configuration first.',
    '无法访问本机加密配置。请确认 WorkSwarm 由同一 Windows 用户启动。': 'Cannot read the encrypted local configuration. Run WorkSwarm as the same Windows user who saved it.',
    '无法读取本机站点配置。': 'Cannot read the saved site on this computer.',
    '请填写完整的模型调用密钥，不要保留空格和换行。': 'Enter the full model API key with no spaces or line breaks.',
    '这不是模型调用密钥。请确认没有使用系统访问密钥或签名密钥。': 'Enter a model API key, not a system access key or signing key.',
    '请先配置模型调用密钥。': 'Set up a model API key first.',
    '请填写同一组有效的系统访问密钥和签名密钥。': 'Enter a valid pair of system access and signing keys.',
    '系统访问密钥格式不符。请核对后再试。': 'The system access key format is invalid. Check the key and try again.',
    '系统签名密钥格式不符。请核对后再试。': 'The system signing key format is invalid. Check the key and try again.',
    '请先配置系统访问密钥和签名密钥。': 'Set up the system access and signing keys first.',
    '请填写系统访问密钥，而不是模型调用密钥。': 'Enter a system access key, not a model API key.',
    '平台未返回成员额度记录，未保存这组密钥。': 'AGIOne returned no member quota record. The keys were not saved.',
    'AGIOne 拒绝了凭据。请核对站点、密钥类型及有效期。': 'AGIOne rejected the credentials. Check the site, key type, and expiration date.',
    '这组密钥没有查询权限。': 'These credentials do not have access to this query.',
    '当前站点未开放此查询地址。': 'This query is not available on the selected site.',
    '平台无法确定这把密钥的额度，请检查密钥配置。': 'AGIOne could not determine the quota for this key. Check the key configuration.',
    '该模型已不在当前密钥的可见范围，请重新查询目录。': 'This key can no longer see the model. Look up the model catalog again.',
    '站点返回了重定向，已停止查询。': 'The site returned a redirect. The query stopped.',
    '查询太频繁，请稍后重试。': 'Too many requests. Try again later.',
    '查询超时，未确认本次结果。请稍后手动重试。': 'The query timed out before the result could be confirmed. Try again later.',
    '无法安全连接 AGIOne，请核对网络和证书。': 'Cannot connect securely to AGIOne. Check the network and certificate.',
    '平台返回的内容不符合预期，未更新结果。': 'AGIOne returned an unexpected response. The result was not updated.',
    '本机配置无法读取。': 'Cannot read the local configuration.',
    '未完成本次操作。': 'The action could not be completed.',
    '无法保存界面语言。请检查本机配置目录是否可写。': 'Cannot save the display language. Check that the local configuration folder is writable.',
    '已验证并保存模型密钥。': 'Model API key verified and saved.',
    '已验证并保存系统密钥。': 'System credentials verified and saved.',
    '已移除本机模型密钥。': 'Model API key removed from this computer.',
    '已移除本机系统密钥。': 'System credentials removed from this computer.',
    '站点已切换；未向新站点发起查询。': 'Site switched. No query was sent to the new site.',
    '模型密钥': 'Model key', '成员': 'Member', '项目': 'Project', '个人': 'Personal',
    '不限额': 'Unlimited', '正常': 'Active', '接近上限': 'Near limit', '已用完': 'Depleted',
    '暂不可用': 'Unavailable', '正在使用超额额度': 'Using overage',
    '已保存': 'Saved', '未配置': 'Not configured', '可用模型': 'Available models',
    '支持': 'Supported', '不支持': 'Not supported', '未声明': 'Not declared',
    '显示 {shown} / {total} 个模型。只查目录，不验证推理；可用筛选查其余模型。': 'Showing {shown} of {total} models. This lists the catalog without testing inference. Refine the filter to find other models.',
    '{count} 条非标准标识未显示。': '{count} entries with nonstandard model IDs are hidden.',
    '文本输入与输出：{text} · 工具调用：{tools}': 'Text input and output: {text} · Tool calling: {tools}',
    '查公开协议': 'Look up public protocol', '用系统密钥查协议': 'Look up with system credentials',
    '发布协议': 'Published protocol',
    '首选发布协议不在本应用支持范围。': 'This extension does not recognize the first published protocol.',
    '未核实到匹配协议。': 'No matching protocol was verified.',
    '结果仅用于核对发布协议，不代表已验证推理。': 'This checks the published protocol. It does not test inference.',
    '当前有效剩余：{amount}': 'Effective amount remaining: {amount}',
    '{kind}密钥 · {status} · 数据时间：{time}（本机时间）': '{kind} key · {status} · Data as of {time} (local time)',
    '限制来自：{layers}': 'Limited by: {layers}',
    '、': ', ', '每天': 'Daily', '每周': 'Weekly', '每月': 'Monthly', '每季度': 'Quarterly', '每年': 'Yearly',
    '不定期重置': 'No fixed reset schedule', '周期未提供': 'Cycle not provided', '未提供时间': 'Not provided',
    '{layer}额度 · {status}': '{layer} quota · {status}',
    '{cycle} · 下次重置：{time}': '{cycle} · Next reset: {time}',
    '本期开始：{time}': 'Current period started: {time}',
    '已用': 'Used', '配置上限': 'Configured limit', '停止调用上限': 'Hard limit', '距停止调用': 'Remaining before calls stop',
    '{label}：{amount}': '{label}: {amount}',
    '租户余额（非密钥额度）：{amount} {unit}': 'Tenant balance (not the key quota): {amount} {unit}',
    '平台暂未返回租户余额。': 'AGIOne did not return the tenant balance.',
    '模型密钥额度 · 不是会话用量或账单': 'Model key quota · Not chat usage or a bill',
    '个人消费额度': 'Personal spending quota',
    '平台未返回成员额度记录。这不等于零或不限额。': 'AGIOne returned no member quota record. That does not mean the quota is zero or unlimited.',
    '个人消费额度 · 不是租户余额': 'Personal spending quota · Not the tenant balance',
    '额度周期：{start} 至 {end}': 'Quota period: {start} to {end}',
    '额度周期：平台未提供': 'Quota period: Not provided by AGIOne',
    '已用：{used} · 上限：{limit} · 剩余：{remaining}': 'Used: {used} · Limit: {limit} · Remaining: {remaining}',
    '模型调用密钥': 'Model API key', '按模型名称或标识筛选': 'Filter by model name or ID',
    '按模型名称或标识筛选（可选）': 'Filter by model name or ID (optional)',
    '查询可用模型': 'Look up available models', '查询模型密钥额度': 'Check model key quota',
    '更换模型密钥': 'Replace model API key', '移除本机模型密钥…': 'Remove local model API key…',
    '验证并保存模型密钥': 'Verify and save model API key', '取消更换': 'Cancel replacement',
    '从当前 AGIOne 站点复制': 'Copy from the current AGIOne site',
    '高级选项': 'Advanced options', '收起高级选项': 'Hide advanced options', '展开高级选项': 'Show advanced options',
    '系统访问密钥': 'System access key', '系统签名密钥': 'System signing key',
    '用于查询个人消费额度或签名核对协议。签名密钥只在本机签名。': 'Use system credentials to check personal spending quota or look up protocols with a signed request. The signing key stays on this computer.',
    '查询个人消费额度': 'Check personal spending quota', '更换系统密钥': 'Replace system credentials',
    '移除本机系统密钥…': 'Remove local system credentials…', '访问密钥（AK）': 'Access key (AK)',
    '签名密钥（SK）': 'Signing key (SK)', '验证并保存系统密钥': 'Verify and save system credentials',
    'AGIOne 仅支持 Windows 个人桌面版': 'AGIOne supports only the Windows personal desktop edition',
    '请从 WorkSwarm 桌面版设置打开。当前连接未通过本机校验，未读取或提交密钥。': 'Open the extension from WorkSwarm desktop Settings. This connection did not pass the local check. No keys were read or sent.',
    '仅查询目录、发布协议和额度，不添加模型或发起推理。': 'Look up the catalog, published protocols, and quotas. This extension does not add models or run inference.',
    '载入本机配置': 'Load local configuration', '打开设置不会访问 AGIOne。': 'Opening Settings does not contact AGIOne.',
    '当前 AGIOne 站点': 'Current AGIOne site', '重新载入本机配置': 'Reload local configuration',
    '站点地址': 'Site address', '输入 HTTPS 站点地址': 'Enter an HTTPS site address', '切换站点': 'Switch site',
    '仅移除此站点在本机保存的密钥': 'Remove keys saved for this site on this computer',
    '不会撤销 AGIOne 平台上的密钥。': 'This does not revoke the keys in AGIOne.',
    '确认移除': 'Confirm removal', '取消': 'Cancel', '界面语言': 'Display language',
    'English': 'Switch to Simplified Chinese',
}
