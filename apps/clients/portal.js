(() => {
  'use strict';
  const $ = (id) => document.getElementById(id);
  const status = $('unlock-status');
  const decoder = new TextDecoder('utf-8', {fatal: true});
  let invitation = null;
  let bundle = null;
  let happMode = null; // A guide choice in memory, never a remote Happ setting.
  let ipCheck = null;
  const objectUrls = new Set();
  const pendingDownloads = new WeakSet();
  const b64 = (value) => Uint8Array.from(atob(value.replace(/-/g, '+').replace(/_/g, '/')), c => c.charCodeAt(0));
  // Also accept an original invite reopened in this living tab, without a reload.
  function readInvitation() {
    let next = null;
    try {
      const params = new URLSearchParams(location.hash.slice(1));
      const id = params.get('i');
      const encoded = params.get('k');
      if (/^[A-Za-z0-9_-]{32}$/.test(id || '') && /^[A-Za-z0-9_-]{43}$/.test(encoded || '')) {
        const key = b64(encoded);
        if (key.length === 32) next = {id, key};
      }
    } catch { /* Malformed invitations reveal no metadata. */ }
    try { history.replaceState(null, '', location.pathname); } catch { /* Some embedded browsers restrict history. */ }
    return next;
  }
  invitation = readInvitation();
  if (!invitation) status.textContent = 'Открой персональное приглашение, которое тебе прислали.';
  if (!window.crypto?.subtle) {
    status.textContent = 'Для защиты нужен современный браузер и HTTPS. Используй Safari, Chrome или защищённый PDF.';
    $('unlock-button').disabled = true;
  }

  function node(tag, className, text) {
    const element = document.createElement(tag);
    if (className) element.className = className;
    if (text) element.textContent = text;
    return element;
  }
  function external(text, href) {
    const link = node('a', '', text);
    link.href = href; link.target = '_blank'; link.rel = 'noopener noreferrer'; link.referrerPolicy = 'no-referrer';
    return link;
  }
  function detectedPlatform() {
    const ua = navigator.userAgent;
    if (/iPhone|iPad|iPod/.test(ua) || (/Macintosh/.test(ua) && navigator.maxTouchPoints > 1)) return 'ios';
    if (/Android/.test(ua)) return 'android';
    if (/Windows/.test(ua)) return 'windows';
    return 'macos';
  }
  const guides = {
    ios: {
      app: 'Shadowrocket', client: 'shadowrocket',
      links: [['Shadowrocket · App Store', 'https://apps.apple.com/app/shadowrocket/id932747118'],
              ['Happ · альтернатива', 'https://apps.apple.com/app/happ-proxy-utility/id6504287215'],
              ['AmneziaWG · App Store', 'https://apps.apple.com/app/amneziawg/id6478942365']],
      note: 'Shadowrocket: iOS 13+. Happ и AmneziaWG: iOS 15+. Нужна версия AWG 3.1. Доступность зависит от региона App Store.',
    },
    android: {
      app: 'Happ', client: 'happ',
      links: [['Happ · Google Play', 'https://play.google.com/store/apps/details?id=com.happproxy'],
              ['Happ · официальный APK', 'https://github.com/Happ-proxy/happ-android/releases/latest'],
              ['AmneziaWG · Google Play', 'https://play.google.com/store/apps/details?id=org.amnezia.awg'],
              ['AmneziaWG · официальный APK', 'https://github.com/amnezia-vpn/amneziawg-android/releases/latest']],
      note: 'Без Google Play: используй только указанные официальные APK. Разреши установку для браузера, затем отключи это разрешение. APK обновляются вручную. Для альтернативного маршрута нужна поддержка AWG 3.1.',
    },
    windows: {
      app: 'Happ', client: 'happ',
      links: [['Happ · Windows', 'https://github.com/Happ-proxy/happ-desktop/releases/latest'],
              ['AmneziaWG · Windows', 'https://github.com/amnezia-vpn/amneziawg-windows-client/releases/latest']],
      note: 'Установи подходящую Windows-сборку с официальной страницы Releases. Для альтернативного маршрута нужна поддержка AWG 3.1. Для настройки телефона раскрой QR на карточке ниже.',
    },
    macos: {
      app: 'Happ', client: 'happ',
      links: [['Happ · macOS', 'https://github.com/Happ-proxy/happ-desktop/releases/latest'],
              ['Shadowrocket · Mac App Store', 'https://apps.apple.com/app/shadowrocket/id932747118'],
              ['AmneziaWG · Mac App Store', 'https://apps.apple.com/app/amneziawg/id6478942365']],
      note: 'Для Happ выбери macOS-сборку под твой Mac на официальной странице Releases. Для альтернативного маршрута нужна поддержка AWG 3.1. Импорт на macOS ещё не проверен.',
    },
  };
  function download(file, result, button) {
    if (pendingDownloads.has(file)) return;
    pendingDownloads.add(file);
    const label = button.textContent;
    button.disabled = true; button.textContent = 'Скачивание запрошено ✓';
    let url;
    let link;
    try {
      // Android may append .txt to an unknown extension served as text/plain.
      // Keep the exact .conf filename; native iOS file sharing retains its MIME.
      const mime = file.name.endsWith('.conf') ? 'application/octet-stream' : file.mime;
      url = URL.createObjectURL(new Blob([file.content], {type: mime}));
      objectUrls.add(url);
      link = document.createElement('a');
      link.href = url; link.download = file.name; link.rel = 'noreferrer';
      document.body.append(link); link.click();
      const where = $('platform').value === 'android'
        ? 'Samsung: «Мои файлы» → «Загрузки»; или Chrome → ⋮ → «Загрузки».'
        : 'Проверь загрузки браузера или «Файлы» → «Загрузки».';
      const time = new Date().toLocaleTimeString('ru-RU');
      result.textContent = `Скачивание запрошено · ${time}. Файл: ${file.name}. Подтверди сохранение, если браузер спросит. Если окна нет, файл мог сохраниться автоматически. ${where}`;
      setTimeout(() => { URL.revokeObjectURL(url); objectUrls.delete(url); }, 60000);
      setTimeout(() => {
        pendingDownloads.delete(file);
        button.disabled = false; button.textContent = 'Скачать ещё раз ↓';
      }, 3000);
    } catch {
      if (url) { URL.revokeObjectURL(url); objectUrls.delete(url); }
      pendingDownloads.delete(file);
      button.disabled = false; button.textContent = label;
      result.textContent = 'Не удалось передать файл браузеру. Попробуй ещё раз или открой исходное приглашение во внешнем Chrome / Safari.';
    } finally {
      link?.remove();
    }
  }
  function showText(value, title = 'Скопируй весь текст') {
    $('copy-title').textContent = title;
    $('copy-status').textContent = '';
    $('copy-value').value = value;
    if (!$('copy-dialog').open) {
      if (typeof $('copy-dialog').showModal === 'function') $('copy-dialog').showModal();
      else $('copy-dialog').setAttribute('open', '');
    }
    $('copy-value').focus({preventScroll: true}); $('copy-value').select();
  }
  async function copy(value, result, app = '') {
    const currentBundle = bundle;
    try {
      await navigator.clipboard.writeText(value);
      if (!bundle || bundle !== currentBundle) return;
      result.textContent = app === 'Happ'
        ? 'Скопировано ✓ Открой Happ → «+» → импорт из буфера обмена.'
        : 'Скопировано. Теперь открой приложение и импортируй из буфера.';
    } catch {
      if (!bundle || bundle !== currentBundle) return;
      showText(value);
      result.textContent = 'Копирование ограничено браузером. Выдели и скопируй весь текст в открывшемся поле.'
        + (app === 'Happ' ? ' Затем открой Happ → «+» → импорт из буфера обмена.' : '');
    }
  }
  function closeCopy() {
    if (typeof $('copy-dialog').close === 'function' && $('copy-dialog').open) $('copy-dialog').close();
    $('copy-dialog').removeAttribute('open'); $('copy-value').value = ''; $('copy-status').textContent = '';
  }
  $('copy-close').addEventListener('click', closeCopy);
  $('copy-text').addEventListener('click', () => copy($('copy-value').value, $('copy-status')));
  $('copy-dialog').addEventListener('keydown', event => { if (event.key === 'Escape') closeCopy(); });
  $('copy-dialog').addEventListener('close', () => { $('copy-value').value = ''; });
  function action(label, css, callback) {
    const button = node('button', css, label); button.type = 'button'; button.addEventListener('click', callback); return button;
  }
  function ipStatus(state, title, detail) {
    $('ip-check-status').dataset.state = state;
    $('ip-check-title').textContent = title;
    $('ip-check-detail').textContent = detail;
  }
  function resetIpCheck() {
    ipCheck?.abort(); ipCheck = null;
    $('check-ip-button').disabled = false;
    const perApp = $('platform').value === 'android' && happMode !== 'all';
    $('check-ip-button').textContent = perApp ? 'Проверить IP браузера ↗' : 'Проверить подключение ↗';
    $('connection-check-title').textContent = perApp ? 'Проверим выбранные приложения' : 'Всё готово. Проверим связь?';
    $('connection-check-intro').textContent = perApp
      ? `После настройки открой Telegram и один невыбранный сервис. Повтори проверку с маршрутом «${bundle?.connections[1].name || 'запасной'}». Если браузер не выбран в Happ, его местный IP — это нормально.`
      : 'Включи один VPN-профиль и нажми кнопку. Мы проверим, идёт ли этот запрос через один из наших серверов.';
    ipStatus('idle', 'Ещё не проверяли', perApp ? 'IP браузера не показывает маршрут Telegram.' : 'Результат появится здесь.');
  }
  function renderAndroidGuide() {
    const android = $('platform').value === 'android';
    $('android-happ').hidden = !android;
    const recommended = bundle.android_happ?.default_mode === 'selected';
    $('happ-plan-recommendation').textContent = recommended
      ? 'Для этого телефона рекомендуем только выбранные приложения. Начни с Telegram; YouTube добавь, если нужен.'
      : 'Выбери удобный режим. Мы не выбираем его за тебя и не меняем настройки Happ.';
    for (const choice of document.querySelectorAll('input[name="happ-mode"]')) {
      choice.checked = choice.value === happMode;
      choice.closest('label').classList.toggle('is-selected', choice.checked);
    }
    $('happ-selected-guide').hidden = happMode !== 'selected';
    $('happ-all-guide').hidden = happMode !== 'all';
    $('happ-copy-status').textContent = '';
    resetIpCheck();
  }
  $('happ-copy-netcup').addEventListener('click', () => {
    const netcup = bundle?.connections.find(connection => connection.kind === 'xray');
    if (netcup) copy(netcup.imports.happ.uri, $('happ-copy-status'), 'Happ');
  });
  for (const choice of document.querySelectorAll('input[name="happ-mode"]')) {
    choice.addEventListener('change', () => { happMode = choice.value; renderAndroidGuide(); });
  }
  $('check-ip-button').addEventListener('click', async () => {
    if (!bundle || ipCheck) return;
    const currentBundle = bundle;
    const controller = new AbortController(); ipCheck = controller;
    const timeout = setTimeout(() => controller.abort(), 8000);
    $('check-ip-button').disabled = true;
    ipStatus('pending', 'Проверяем подключение…', 'Это займёт несколько секунд.');
    try {
      // Fixed public endpoint: no invitation, key, profile, cookies or referrer.
      const response = await fetch('https://api.ipify.org?format=json', {
        mode: 'cors', credentials: 'omit', cache: 'no-store', referrerPolicy: 'no-referrer',
        redirect: 'error', signal: controller.signal,
      });
      if (!response.ok) throw new Error('Unavailable');
      const {ip} = await response.json();
      if (typeof ip !== 'string' || !/^(\d{1,3}\.){3}\d{1,3}$/.test(ip) ||
          ip.split('.').some(part => Number(part) > 255)) throw new Error('Invalid IPv4');
      if (ipCheck !== controller || bundle !== currentBundle) return;
      const server = currentBundle.connections.find(connection => connection.ip === ip);
      const perApp = $('platform').value === 'android' && happMode !== 'all';
      const checkedAt = new Date().toLocaleTimeString('ru-RU', {hour: '2-digit', minute: '2-digit'});
      ipStatus(server ? 'connected' : perApp ? 'idle' : 'different',
        server ? `Соединение через ${server.name}` : perApp ? 'Браузер выходит через другой IP' : 'Запрос идёт не через наши серверы',
        `${ip} · проверено в ${checkedAt}. ${server ? 'Этот запрос прошёл через VPN.' : perApp
          ? 'Для невыбранного браузера это нормально. Проверь Telegram отдельно.' : 'Включи VPN и проверь ещё раз.'}`);
    } catch {
      if (ipCheck === controller && bundle === currentBundle) {
        ipStatus('unavailable', 'Не удалось проверить', 'Сервис не ответил. Это не означает, что VPN не работает. Попробуй ещё раз.');
      }
    } finally {
      clearTimeout(timeout);
      if (ipCheck === controller) {
        ipCheck = null; $('check-ip-button').disabled = false;
        $('check-ip-button').textContent = 'Проверить ещё раз ↗';
      }
    }
  });
  function render() {
    if (!bundle) return;
    const platform = $('platform').value;
    const guide = guides[platform];
    for (const label of document.querySelectorAll('[data-route]')) {
      label.textContent = bundle.connections[Number(label.dataset.route)].name;
    }
    renderAndroidGuide();
    $('app-guide').replaceChildren();
    $('app-guide').append(node('strong', '', platform === 'android'
      ? `Сначала установи Happ · маршрут «${bundle.connections[2].name}» использует AmneziaWG`
      : `Сначала установи ${guide.app} и AmneziaWG`));
    const links = node('div');
    for (const [label, href] of guide.links) links.append(external(label, href));
    const compatibility = node('details', 'compatibility');
    compatibility.append(node('summary', '', 'Совместимость и установка'), node('p', '', guide.note));
    $('app-guide').append(links, compatibility, node('p', '',
      'Магазин откроется отдельно. После установки вернись на эту вкладку. Если браузер её перезагрузил или закрыл, снова открой исходное приглашение из сообщения.'));
    $('connections').replaceChildren();
    bundle.connections.forEach((connection, index) => {
      const awg = connection.kind === 'awg';
      const imported = connection.imports[awg ? 'awg' : guide.client];
      const app = awg ? 'AmneziaWG' : guide.app;
      const card = node('article', `connection-card ${['primary', 'backup', 'alternative'][index]}`);
      const top = node('div', 'connection-top');
      top.append(node('span', 'connection-number', `0${index + 1} / ${awg ? 'AWG 3.1' : index === 0 ? 'REALITY' : 'HTTPS'}`),
                 node('span', 'connection-badge', ['Основной', 'Запасной', 'Альтернатива'][index]));
      card.append(top, node('h3', '', connection.name), node('p', 'subtitle', connection.subtitle));
      if (connection.description) card.append(node('p', 'detail-copy', connection.description));
      const result = node('p', 'connection-status'); result.setAttribute('role', 'status'); result.setAttribute('aria-live', 'polite'); result.setAttribute('aria-atomic', 'true');
      let sharesAwgFile = false;
      if (awg) {
        const file = connection.files[0];
        card.append(action(`Скачать ${connection.name} ↓`, 'import-action', event => download(file, result, event.currentTarget)));
        // The official Apple app registers .conf documents, not a launch URL scheme.
        // Share a local file only when Safari advertises native file sharing.
        if (platform === 'ios' && typeof navigator.canShare === 'function') {
          const sharedFile = new File([file.content], file.name, {type: file.mime});
          if (navigator.canShare({files: [sharedFile]})) {
            sharesAwgFile = true;
            card.append(action('Передать файл в приложение…', 'secondary-action', async () => {
              const currentBundle = bundle;
              try {
                await navigator.share({files: [sharedFile]});
                if (bundle === currentBundle) result.textContent = 'Если выбрал AmneziaWG, подтверди импорт. Иначе открой приложение вручную и выбери сохранённый файл.';
              } catch (error) {
                if (bundle === currentBundle) result.textContent = error.name === 'AbortError'
                  ? 'Меню закрыто. Можно скачать .conf и импортировать его в AmneziaWG вручную.'
                  : 'Передача файла недоступна. Скачай .conf и открой AmneziaWG вручную.';
              }
            }));
          }
        }
      } else {
        card.append(action(`Скопировать для ${app}`, 'import-action', () => copy(imported.uri, result, app)));
        if (guide.client === 'shadowrocket') {
          const deepLink = node('a', 'mini-link', 'Открыть в Shadowrocket ↗');
          deepLink.href = imported.uri;
          deepLink.rel = 'noreferrer';
          deepLink.addEventListener('click', () => {
            result.textContent = 'Если Shadowrocket не открылся или профиль не добавился: скопируй профиль и импортируй из буфера внутри приложения.';
          });
          card.append(deepLink);
          card.append(action('Скопировать для Happ', 'secondary-action', () => copy(connection.imports.happ.uri, result, 'Happ')));
          card.append(node('p', 'detail-copy', 'Предпочитаешь Happ? Скопируй профиль кнопкой выше → открой Happ → «+» → импорт из буфера. VLESS-ссылку может открывать Shadowrocket.'));
        }
      }
      card.append(result);
      const confName = awg ? connection.files[0].name : '';
      const instructions = awg ? [
        platform === 'android' ? `Скачай ${confName}. Samsung: «Мои файлы» → «Загрузки»; или Chrome → ⋮ → «Загрузки» / «Скачанные файлы».`
          : platform === 'ios' ? `Сохрани ${confName} в «Файлы» → «Загрузки»${sharesAwgFile ? ' или передай его через меню выше' : ''}.`
          : `Сохрани ${confName} в «Загрузки».`,
        platform === 'ios' ? `Открой AmneziaWG на экране «Домой».${sharesAwgFile ? ' В меню передачи файла можно выбрать AmneziaWG, если он там есть.' : ''}`
          : 'Открой установленное приложение AmneziaWG из списка приложений.',
        `Нажми «+» → импорт из файла → «Загрузки» → ${confName}. Если имя заканчивается на (1), это повторная загрузка.`,
        'Включи профиль и разреши VPN-подключение.',
      ] : [
        `Открой ${app} самостоятельно.`,
        guide.client === 'shadowrocket' ? 'Разреши импорт из буфера обмена.' : 'Нажми «+» → импорт из буфера обмена.',
        'Выбери профиль и включи VPN.',
      ];
      if (!awg && platform === 'android') instructions.splice(2, 1,
        'Примени режим и список приложений в Happ по памятке выше.', 'Выбери профиль и включи VPN.');
      const steps = node('ol'); for (const text of instructions) steps.append(node('li', '', text));
      card.append(steps, node('p', 'import-status', 'Новый импорт на устройстве ещё требует проверки.'));
      const details = node('details'); details.append(node('summary', '', 'QR, файлы и подробности'));
      details.append(node('p', 'detail-copy', `Увеличь плотный QR на втором экране и сканируй внутри ${app}. На одном телефоне используй ${awg ? 'файл' : 'копирование'}.`));
      const qr = node('img', 'qr'); qr.src = `data:image/png;base64,${imported.qr}`; qr.alt = `QR ${connection.name} для ${app}`; details.append(qr);
      const buttons = node('div', 'detail-buttons');
      for (const file of connection.files) buttons.append(action(`Скачать ${awg ? '.conf' : 'Happ JSON'} ↓`, 'secondary-action', event => download(file, result, event.currentTarget)));
      if (!awg) {
        details.append(node('p', 'detail-copy', guide.client === 'shadowrocket'
          ? 'В native-ссылке сохранён Chrome 140. Свежее добавление и ALPN ещё нужно проверить. Не меняй рабочий профиль.'
          : 'JSON сохраняет точные настройки Xray. Открой скачанный .json через Happ. Правила Happ к JSON не применяются; совместимость JSON с фильтром приложений ещё не проверена. Для режима по приложениям начни с VLESS-ссылки.'));
        buttons.append(action('Показать полный JSON', 'secondary-action', () => showText(connection.files[0].content, `${connection.name} · полный JSON`)));
      }
      details.append(buttons, node('p', 'detail-copy', `В режиме всех приложений ожидаемый IPv4: ${connection.ip}. В режиме выбранных приложений IP невыбранного браузера может остаться местным.`));
      card.append(details); $('connections').append(card);
    });
  }
  function clear() {
    resetIpCheck();
    if (invitation) invitation.key.fill(0);
    invitation = null; bundle = null;
    happMode = null; $('android-happ').hidden = true;
    $('happ-copy-status').textContent = '';
    for (const choice of document.querySelectorAll('input[name="happ-mode"]')) {
      choice.checked = false; choice.closest('label').classList.remove('is-selected');
    }
    for (const url of objectUrls) URL.revokeObjectURL(url);
    objectUrls.clear();
    $('connections').replaceChildren(); $('app-guide').replaceChildren();
    $('member-title').textContent = ''; $('device-label').textContent = ''; $('copy-value').value = '';
    closeCopy();
    $('member').hidden = true; $('locked').hidden = false; $('magic').value = '';
    status.textContent = 'Доступ закрыт. Чтобы вернуться, снова открой исходное приглашение.';
  }
  $('lock-button').addEventListener('click', clear);
  window.addEventListener('hashchange', () => {
    clear(); invitation = readInvitation();
    status.textContent = invitation ? '' : 'Открой полное персональное приглашение из сообщения.';
    $('unlock-button').disabled = !window.crypto?.subtle;
  });
  // Store/app handoffs and Back may keep this same document in memory.
  // Keep its unlocked model, never a storage copy or a restored URL fragment.
  // Real document destruction drops it; explicit Lock still clears it now.
  window.addEventListener('pagehide', () => {
    resetIpCheck(); closeCopy();
    for (const url of objectUrls) URL.revokeObjectURL(url);
    objectUrls.clear();
  });
  window.addEventListener('pageshow', () => { if (bundle) resetIpCheck(); });
  $('platform').value = detectedPlatform(); $('platform').addEventListener('change', render);
  $('unlock-form').addEventListener('submit', async (event) => {
    event.preventDefault();
    if (!['dima', 'дима'].includes($('magic').value.normalize('NFKC').trim().toLowerCase())) {
      status.textContent = 'Попробуй ещё раз. Подсказка: имя того, кто тебя пригласил.'; return;
    }
    if (!invitation) { status.textContent = 'Открой полное персональное приглашение из сообщения.'; return; }
    const pending = invitation;
    $('unlock-button').disabled = true; status.textContent = 'Открываем твой доступ…';
    let plaintext;
    try {
      const response = await fetch(`/invitations/${pending.id}.bin`, {cache: 'no-store', credentials: 'omit', referrerPolicy: 'no-referrer', redirect: 'error'});
      if (!response.ok) throw new Error('Unavailable');
      const encrypted = new Uint8Array(await response.arrayBuffer());
      if (invitation !== pending) return;
      if (encrypted.length < 33 || encrypted.length > 1024 * 1024 || decoder.decode(encrypted.slice(0, 4)) !== 'KPA1') throw new Error('Format');
      const key = await crypto.subtle.importKey('raw', pending.key, {name: 'AES-GCM'}, false, ['decrypt']);
      plaintext = new Uint8Array(await crypto.subtle.decrypt({name: 'AES-GCM', iv: encrypted.slice(4, 16),
        additionalData: new TextEncoder().encode(`KPA1:${pending.id}`), tagLength: 128}, key, encrypted.slice(16)));
      // Lock or a replacement invite must not let an older request restore data.
      if (invitation !== pending) return;
      const parsed = JSON.parse(decoder.decode(plaintext));
      if (parsed.version !== 1 || !Array.isArray(parsed.connections) || parsed.connections.length !== 3) throw new Error('Version');
      bundle = parsed;
      happMode = bundle.android_happ?.default_mode === 'selected' ? 'selected' : null;
      invitation.key.fill(0); invitation = null;
      $('magic').value = ''; status.textContent = '';
      $('member-title').textContent = `Здравствуй, ${bundle.greeting}.`;
      $('device-label').textContent = `${bundle.label} · твой личный комплект`;
      $('demo-note').hidden = !bundle.demo;
      render(); $('locked').hidden = true; $('member').hidden = false;
      $('member-title').tabIndex = -1; $('member-title').focus();
    } catch {
      if (invitation === pending) status.textContent = 'Не удалось открыть доступ. Приглашение повреждено, удалено или недоступно в этой сети. Открой исходную ссылку во внешнем браузере или используй защищённый PDF.';
    } finally {
      plaintext?.fill(0);
      if (!invitation || invitation === pending) $('unlock-button').disabled = false;
    }
  });
})();
