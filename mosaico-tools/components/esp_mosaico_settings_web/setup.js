// SPDX-License-Identifier: Apache-2.0
// One profile describes one app form. The device owns validation and consent.
function mosaicoSetup(app) {
  const $ = id => document.getElementById(id);
  const ap = location.pathname === '/setup' && location.hostname === '192.168.4.1';
  const post = mosaicoSession(ap ? null : MosaicoLan.seal);
  let en = navigator.language.toLowerCase().startsWith('en');
  let present = false, missingNetwork = false, closed = false, waiting = false;
  const t = (zh, english) => en ? english : zh;
  const local = value => Array.isArray(value) ? t(...value) : value;
  const text = (id, value) => { $(id).textContent = local(value); };
  const bytes = value => new TextEncoder().encode(value).length;
  const fields = mosaicoFields($('appFields'), app.fields);
  const fieldLabels = new Map();
  for (const field of app.fields) {
    if (app.fields.length > 1) {
      const control = fields.get(field.id);
      const label = document.createElement('label');
      const caption = document.createElement('span');
      control.replaceWith(label);
      label.append(caption, control);
      fieldLabels.set(field.id, caption);
    }
  }
  $('appSettings').hidden = fields.size === 0;
  $('keyIcon').toggleAttribute('hidden', !app.fields.some(field => field.sensitive));
  $('systemSettings').hidden = !app.wifi && !app.language;
  $('wifi').hidden = !app.wifi;
  $('languageSetting').hidden = !app.language;

  function notice(message) {
    text('status', message);
    $('status').focus();
    window.scrollTo(0, 0);
  }

  function resetFields() {
    for (const input of fields.values()) input.value = '';
    $('password').value = $('ssid').value = '';
    $('nearby').value = $('locale').value = 'keep';
    $('network').hidden = true;
  }

  function end(message) {
    closed = true;
    resetFields();
    $('panel').hidden = $('review').hidden = $('language').hidden = $('mode').hidden = true;
    notice(message);
  }

  function labels() {
    document.documentElement.lang = en ? 'en' : 'zh-Hans';
    const title = t('应用与设备设置', 'App & device settings');
    document.title = 'Mosaico · ' + title;
    text('title', title);
    text('language', t('EN', '中文'));
    text('mode', ap ? t('设备热点', 'Hotspot') : t('局域网', 'Wi-Fi'));
    text('appScope', t('当前应用 · ', 'Current app · ') + local(app.name));
    text('appTitle', app.title || t('应用设置', 'App settings'));
    text('configured', present ? t('已配置', 'Configured') : t('未配置', 'Not set'));
    for (const field of app.fields) {
      const control = fields.get(field.id);
      const label = local(field.label);
      control.setAttribute('aria-label', label);
      if (fieldLabels.has(field.id)) fieldLabels.get(field.id).textContent = label;
      control.placeholder = local(present && field.replace || field.placeholder || field.label);
    }
    text('fieldHint', app.hint || t('留空保留原值。', 'Leave blank to keep the current value.'));
    $('remove').hidden = !app.remove || !present;
    text('remove', t('清除', 'Remove'));
    text('optional', t('系统网络', 'System Wi-Fi'));
    $('nearby').options[0].text = missingNetwork
      ? t('暂不联网', 'Stay offline') : t('保持当前网络（不修改）', 'Keep current Wi-Fi');
    $('nearby').options[1].text = t('手动输入网络名称', 'Enter a network name');
    $('ssid').placeholder = t('网络名称', 'Network name');
    $('password').placeholder = t('Wi-Fi 密码，开放网络留空', 'Password · blank for open Wi-Fi');
    text('label', t('系统语言', 'Language'));
    text('systemTitle', t('设备设置', 'Device settings'));
    text('scope', t('设备设置的更改会影响其他应用。', 'Device settings apply to other apps.'));
    $('locale').options[0].text = t('保持不变', 'No change');
    const transport = ap
      ? t('仅在可信环境使用。设备热点使用 HTTP。', 'Use a trusted environment. The hotspot uses HTTP.')
      : t('仅在可信 Wi-Fi 下使用。提交内容已加密，HTTP 网页无法验证身份。',
          'Use trusted Wi-Fi only. Submissions are encrypted, but the HTTP page is not authenticated.');
    text('privacy', [transport, local(app.privacy)].filter(Boolean).join(en ? ' ' : ''));
    $('more').hidden = false;
    text('detailsTitle', t('隐私与安全', 'Privacy and security'));
    text('detailsText', t('请核对设备编号。配置直接发送给当前设备，不经云端中转。',
                          'Check the device ID. Setup goes directly to this device. ') + local(app.details || ''));
    text('save', t('发送到设备', 'Send to device'));
    text('status', t('填写要更改的项目，发送后在设备上确认。',
                     'Change only what you need, then confirm on your device.'));
  }

  $('language').onclick = () => { en = !en; labels(); text('warning', ''); };
  $('nearby').onchange = () => {
    const choice = $('nearby').value;
    $('network').hidden = choice === 'keep';
    $('ssid').hidden = choice !== 'manual';
    $('ssid').value = choice === 'keep' || choice === 'manual' ? '' : $('nearby').selectedOptions[0].text;
    $('password').value = '';
  };

  async function showForm() {
    const peer = await post('identity');
    if (closed) return;
    if (!/^Mosaico-[0-9A-F]{4}$/.test(peer))
      return end(t('设备识别失败，请重新扫码。', 'Scan again to identify the device.'));
    text('peer', peer);
    $('peer').hidden = false;
    labels();
    $('language').hidden = $('mode').hidden = $('panel').hidden = false;
    mosaicoSetupSections($('panel'), $('systemSettings'), {direct: ap, hasNetwork: true});
    if (!app.wifi) return;
    try {
      const state = await post('wifi-state');
      if (waiting || closed || !$('review').hidden) return;
      if (state === 'missing') {
        missingNetwork = true;
        mosaicoSetupSections($('panel'), $('systemSettings'), {direct: true, hasNetwork: false});
        $('nearby').options[0].text = t('暂不联网', 'Stay offline');
      }
      const names = await post('networks');
      if (waiting || closed || !names.endsWith('\n')) return;
      for (const name of names.split('\n')) {
        if (name) $('nearby').add(new Option(name, 'scan-' + $('nearby').length));
      }
    } catch {
      // Manual entry remains available if optional network discovery fails.
    }
  }

  async function receive(body) {
    if (closed) return;
    try {
      const reply = await post(body);
      if (closed) return;
      if (reply === 'pending') {
        waiting = true;
        resetFields();
        $('panel').hidden = $('language').hidden = $('review').hidden = true;
        notice(t('请在设备上核对更改，点击「确认保存」。',
                 'Review the changes on the device and tap Confirm.'));
        setTimeout(() => receive('status'), 700);
        return;
      }
      if (reply === 'empty' || reply === 'present') {
        if (waiting) return end(t('状态已更改，请先检查设备。', 'Check the device before retrying.'));
        present = reply === 'present';
        await showForm();
        return;
      }
      if (reply === 'joining') return end(ap
        ? t('热点即将关闭。连接成功后才会保存，请在设备上查看保存结果。',
            'The hotspot will close. Settings are saved after Wi-Fi connects. Check the device for the result.')
        : t('设备正在切换 Wi-Fi，页面可能断开。连接成功后才会保存，请在设备上查看结果。',
            'Wi-Fi is changing. The page may disconnect. Check the result on the device.'));
      if (reply === 'failed') return end(t('设备未能保存，请检查设备。', 'Save failed. Check the device.'));
      if (['updated', 'removed', 'saved'].includes(reply)) {
        const message = reply === 'removed' ? app.removed : reply === 'updated' ? app.updated : null;
        return end(message || t('设备已确认，操作成功。', 'Saved on this device.'));
      }
      end(t('会话已失效或状态已变，请重新扫码。', 'Session expired. Scan again.'));
    } catch {
      if (!closed) end(waiting
        ? t('结果未确认，请先检查设备状态，勿重复发送。', 'Check the device before retrying.')
        : t('请检查手机网络并重新扫码。若同一 Wi-Fi 下打不开，可在设备上改用热点。',
            'Check your network and scan again. If Wi-Fi blocks access, use the device hotspot.'));
    }
  }

  function warn(message) {
    text('warning', message);
    $('warning').scrollIntoView({block: 'nearest'});
  }

  const maxBytes = Math.min(Math.max(app.maxBytes || 512, 1), 4096);
  function submit(body) {
    if (waiting || closed) return;
    if (typeof body !== 'string' || !body || bytes(body) > maxBytes || body.includes('\0'))
      return warn(t('请检查输入内容及长度。', 'Check input values and length.'));
    waiting = true;
    resetFields();
    $('panel').hidden = $('review').hidden = $('language').hidden = true;
    notice(t('正在发送…', 'Sending…'));
    receive(body);
  }

  $('save').onclick = () => {
    const language = app.language ? $('locale').value : 'keep';
    const changeWifi = app.wifi && $('nearby').value !== 'keep';
    const ssid = changeWifi ? $('ssid').value : '';
    const password = changeWifi ? $('password').value : '';
    const n = bytes(ssid), p = bytes(password);
    if (changeWifi && (!n || n > 32 || /[\r\n]/.test(ssid + password) ||
        (p && p < 8) || (p > 63 && !/^[a-fA-F0-9]{64}$/.test(password))))
      return warn(t('网络名称需为 1–32 字节，密码为 8–63 字节、64 位十六进制或留空。',
                    'SSID must be 1–32 bytes. Use 8–63 bytes, 64 hex digits or leave blank.'));
    const values = Object.create(null);
    for (const field of app.fields) {
      const raw = fields.get(field.id).value;
      const value = field.trim ? raw.trim() : raw;
      if (value && field.validate && !field.validate(value))
        return warn(field.error || t('请检查输入。', 'Check your input.'));
      values[field.id] = value;
    }
    if (!Object.values(values).some(Boolean) && !ssid && language === 'keep')
      return warn(t('请先修改一项设置。', 'Change at least one setting.'));
    submit(app.encode({values, present, ssid, password, language}));
  };

  $('remove').onclick = () => {
    if (!present || !app.remove || closed || waiting) return;
    resetFields();
    text('warning', '');
    $('panel').hidden = $('language').hidden = true;
    $('review').hidden = $('confirm').hidden = $('cancel').hidden = false;
    notice(app.remove.prompt);
    $('review').querySelector('p').textContent = local(app.remove.detail);
    text('cancel', t('返回', 'Back'));
    text('confirm', t('发送清除请求', 'Request removal'));
  };
  $('cancel').onclick = () => {
    if (closed || waiting) return;
    $('review').hidden = true;
    $('panel').hidden = $('language').hidden = false;
    labels();
  };
  $('confirm').onclick = () => {
    if (present && app.remove && !$('review').hidden) submit(app.remove.body);
  };
  setTimeout(() => {
    if (!closed) end(waiting ? t('请在设备上核对结果。', 'Check the result on the device.')
                              : t('会话已过期，请重新扫码。', 'Session expired. Scan again.'));
  }, 120000);
  window.addEventListener('pagehide', resetFields);
  labels();
  if (post) {
    notice(t('正在连接设备…', 'Connecting to device…'));
    receive('status');
  } else end(t('请扫描设备上的新二维码。', 'Scan a new QR code on the device.'));
}
