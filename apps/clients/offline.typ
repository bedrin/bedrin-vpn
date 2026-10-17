// One template, the same normalized profile model as the encrypted portal.
#let p = json(bytes(sys.inputs.profile))
#let android = p.at("android_happ", default: none)
#let ink = rgb("f4f6fa")
#let muted = rgb("b4bdcd")
#let mint = rgb("b3f5d1")
#let purple = rgb("c3b3ff")
#set document(title: "Kudyablik Private Access", author: "Kudyablik")
// Two phone-sized quick-start pages; full profiles remain A4 below.
#set page(width: 100mm, height: 216mm, margin: (x: 7mm, y: 8mm), fill: rgb("0b0d10"),
  footer: context [
    #set text(size: 8pt, fill: muted)
    #grid(columns: (1fr, auto), [KUDYABLIK / PRIVATE ACCESS], [#counter(page).display()])
  ])
#set text(font: ("Arial", "DejaVu Sans"), size: 12pt, fill: ink, lang: "ru")
#set par(leading: 0.65em)
#set heading(numbering: none)
#show heading.where(level: 1): set text(size: 23pt, weight: "medium")
#show heading.where(level: 2): set text(size: 14pt, weight: "medium")
#let label(value) = text(size: 8pt, fill: mint, tracking: 1.2pt, weight: "bold", value)
#let panel(body, accent: mint) = block(width: 100%, inset: 15pt, radius: 10pt,
  fill: rgb("171d24"), stroke: 0.5pt + rgb("35404b"), body)
#let qr(file, width: 45mm) = box(fill: white, inset: 7pt, radius: 5pt, image(file, width: width))
#let code(value, size: 7.4pt) = {
  set text(font: ("Menlo", "DejaVu Sans Mono"), size: size, fill: ink, hyphenate: false)
  set par(leading: 0.3em)
  // linebreaks permit full links without clipping or introducing copied spaces.
  show raw: it => text(it.text)
  block(width: 100%, breakable: true, inset: 10pt, radius: 6pt,
    fill: rgb("171d24"),
    if value.starts-with("vless://") { link(value, raw(value, block: true)) }
    else { raw(value, block: true) })
}
#label[ЛИЧНЫЙ КОМПЛЕКТ / OFFLINE EDITION]
#v(5mm)
= Ближе к родным.\ Где бы ты ни был.
#v(3mm)
#block(text(size: 17pt)[Здравствуй, #p.greeting.])
#block(text(size: 10pt, fill: muted)[#p.label · #p.device])
#if p.demo [#v(3mm) #text(size: 11pt, fill: purple)[ДЕМО · Подключиться нельзя.]]
#v(4mm)
#panel[
  == Начни здесь
  #if android != none [
  + Установи *Happ* из Play или официального APK (стр. 6).
  + Скопируй *Netcup / Happ* со страницы 3 → Happ → «+» → импорт из буфера.
  + Настрой приложения (стр. 2).
  + Подключи Netcup. Включай *одно* VPN-приложение за раз.
  ] else [
  + Установи *Shadowrocket* (стр. 6).
  + Скопируй *Netcup / Shadowrocket* со страницы 3 → приложение → импорт из буфера.
  + Разреши VPN-подключение и подключи Netcup.
  + Включай *одно* VPN-приложение за раз.
  ]
]
#v(3mm)
#text(size: 11pt, fill: muted)[Один телефон: буфер или файл. QR — только для второго экрана.]
#if android != none [#v(2mm) #text(size: 11pt, fill: muted)[OVH: AmneziaWG 3.1 + файл .conf (стр. 5). Фильтр Happ не переносится.]]
#v(4mm)
#text(size: 11pt, fill: muted)[Новый импорт требует проверки на устройстве. Не удаляй работающий профиль.]
#v(1mm)
#text(size: 9pt, fill: muted)[Пароль PDF: dima — от случайного просмотра. Пересылка даёт VPN-доступ.]
#pagebreak()
#label[БЫСТРАЯ НАСТРОЙКА / ТРИ ПОДКЛЮЧЕНИЯ]
#if android != none [
= VPN только там,\ где нужен.
#text(size: 11pt)[Выбранные приложения — через Happ. Остальные — через обычный интернет.]
#panel[
  == Только выбранные
  #if android.default_mode == "selected" [#text(size: 11pt, fill: mint)[Рекомендуем для этого телефона.]] else [#text(size: 11pt, fill: mint)[Выбери этот режим или «все».]]
  #set text(size: 11pt)
  + Happ → Настройки → *«Прокси для выбранных приложений»*.
  + *«ВКЛ / On»* → отметь установленный *Telegram*. YouTube — по желанию.
  + Подключись. Меняешь список или сервер — переподключись и проверь настройки.
]
#v(3mm)
== Или все приложения
#text(size: 11pt)[В том же меню *«ВЫКЛ / Off»*: фильтр отключён. Нужен также режим без исключений по сайтам. Местным сервисам иностранный IP может не подойти.]
#v(3mm)
#text(size: 11pt, fill: muted)[Браузер не выбран? Местный IP — нормально. Это не проверка Telegram. Подробная проверка, DNS и перезагрузка — на странице 7.]
#text(size: 10pt)[IP серверов:\ #for (i, c) in p.connections.enumerate() [#c.name #c.ip#if i < 2 [; ]].]
] else [
= Выбери свой маршрут.
#for (i, c) in p.connections.enumerate() [
  #panel[
    #block(text(size: 15pt)[0#(i + 1) / #c.name])
    #block(text(size: 10pt, fill: mint)[#if c.kind == "awg" [AmneziaWG 3.1] else [#c.subtitle]])
    #v(1mm)
    #if c.kind == "awg" [
      «+» → отдельный *.conf*. Обычный WireGuard не подходит.
    ] else [
      *Shadowrocket* → импорт из буфера.
    ]
    #parbreak()
    #text(size: 11pt)[Внешний IPv4: *#c.ip*.]
  ]
  #v(2mm)
]
== Если сайт недоступен
#text(size: 11pt)[Попробуй внешний Safari/Chrome. Для импорта используй буфер или файл. Этот PDF работает без сайта.]
]
#set page(width: 210mm, height: 297mm, margin: (x: 21mm, y: 19mm))
#show heading.where(level: 1): set text(size: 30pt, weight: "medium")
#show heading.where(level: 2): set text(size: 17pt, weight: "medium")
#for c in p.connections [
  #pagebreak()
  #set text(size: 10pt)
  #label[ПОЛНЫЙ ПРОФИЛЬ / ЛИЧНЫЙ ДОСТУП]
  = #c.name
  #block(text(fill: muted)[#c.subtitle])
  #if c.kind == "xray" [
    #grid(columns: (1fr, 1fr), gutter: 10mm,
      [*Shadowrocket · iOS/iPadOS* #v(3mm) #qr(c.imports.shadowrocket.qr_file, width: 34mm)],
      [*Happ · Android/desktop* #v(3mm) #qr(c.imports.happ.qr_file, width: 34mm)])
    #v(3mm)
    #block(text(size: 8pt, fill: muted)[Shadowrocket: fingerprint=Chrome140 из рабочего экспорта. Проверка свежего импорта обязательна. Happ: Xray hellochrome_131, без Vision flow.])
    #block(text(size: 9pt, weight: "bold")[Ссылка Shadowrocket])
    #code(c.imports.shadowrocket.uri, size: 7.7pt)
    #block(text(size: 9pt, weight: "bold")[Ссылка Happ])
    #code(c.imports.happ.uri, size: 7.7pt)
    #block(text(size: 9pt, weight: "bold")[Полная конфигурация Xray / Happ JSON])
    #code(c.files.first().content, size: 7.7pt)
  ] else [
    #grid(columns: (auto, 1fr), gutter: 7mm,
      qr(c.imports.awg.qr_file, width: 43mm),
      [*AmneziaWG 3.1* #v(3mm) Сканируй внутри приложения с другого экрана. На одном телефоне используй отдельный ovh-family.conf.
      #v(3mm) Полный текст ниже можно сохранить как .conf, если отдельный файл утрачен.])
    #v(5mm)
    #code(c.files.first().content, size: 8.5pt)
  ]
]
#pagebreak()
#set text(size: 10pt)
#label[ВОССТАНОВЛЕНИЕ / СОХРАНИ ЭТУ СТРАНИЦУ]
= Связь, даже если\ планы изменились.
== Официальные приложения
#text(size: 9pt)[
  #if android == none [
  Shadowrocket (iOS 13+):\ https://apps.apple.com/app/shadowrocket/id932747118
  #v(2mm)
  Happ (iOS 15+):\ https://apps.apple.com/app/happ-proxy-utility/id6504287215
  #v(2mm)
  ]
  Happ Android / официальный APK:\ https://github.com/Happ-proxy/happ-android/releases/latest
  #v(2mm)
  #if android != none [Happ Google Play (регион РФ не гарантирован):\ https://play.google.com/store/apps/details?id=com.happproxy #v(2mm)]
  Happ Windows/macOS:\ https://github.com/Happ-proxy/happ-desktop/releases/latest
  #v(2mm)
  #if android == none [AmneziaWG iOS/macOS (iOS 15+):\ https://apps.apple.com/app/amneziawg/id6478942365 #v(2mm)]
  AmneziaWG Android / официальный APK:\ https://github.com/amnezia-vpn/amneziawg-android/releases/latest
  #v(2mm)
  AmneziaWG Windows:\ https://github.com/amnezia-vpn/amneziawg-windows-client/releases/latest
]
#parbreak()
App Store зависит от региона. Если Play недоступен, используй только официальный APK; разреши установку для скачивающего приложения, затем отключи разрешение. APK обновляются вручную.
== Проверка и помощь
Открой https://api.ipify.org и сравни IP со страницей 2. Проверь нужные сайты, Wi-Fi/мобильную сеть, переход между ними и восстановление после блокировки экрана. DNS/IPv6 и свежие импорты пока не проверены на всех устройствах.

Если соединения нет: отключи другой VPN, проверь обычный интернет и автоматическое время, обнови приложение, попробуй другой сервер. Сообщи Дмитрию название сервера, приложение, версию и текст ошибки. Не отправляй ключи или полный профиль.
== Потеря телефона или утечка
Удаление приглашения не отзывает уже импортированный VPN. Сразу сообщи Дмитрию: нужно отозвать именно это устройство на всех трёх серверах и проверить отказ старых профилей. Остальные устройства не требуют ротации.

После импорта удали лишние копии профилей из загрузок, сообщений и корзины. PDF содержит полные ключи: храни его как личный документ. Пароль dima не защищает от подбора или намеренного просмотра.
#if android != none [
#pagebreak()
#set text(size: 10pt)
#show heading.where(level: 2): set text(size: 14pt)
#label[ANDROID / ДОПОЛНИТЕЛЬНО]
= Настроить один раз.\ Проверить на телефоне.
== Режим и установленные приложения
*on / ВКЛ* — выбранные идут через Happ; *bypass / Обход* — выбранные идут напрямую, остальные через Happ; *off / ВЫКЛ* — фильтр приложений отключён. Для родителей нужен *on*, не bypass. Правила Happ внутри туннеля тоже могут иметь прямые исключения: для строгого режима по приложениям отключи их. С JSON фильтр приложений не проверен; начни с VLESS-ссылки.

Telegram из Play: *org.telegram.messenger*; с telegram.org: *org.telegram.messenger.web*. YouTube: *com.google.android.youtube*. Выбирай именно установленный клиент; другие клиенты и копии могут отличаться. Новое приложение отметь вручную и переподключись.
== DNS и потеря соединения
Для выбранных приложений DNS зависит от Happ; для исключённых ожидается обычная сеть Android. Private DNS и встроенный DoH могут менять путь: фактическое разделение DNS ещё не проверено. Без блокировки соединений при остановке Happ приложения обычно возвращаются к местному интернету: это не аварийная блокировка утечек.
== После перезагрузки и в фоне
Если доступно: Android → VPN → Happ → *«Всегда включённый VPN»*. Официальный APK 4.7.1 заявляет поддержку в манифесте; работу после перезагрузки ещё нужно проверить. *Не включай «Блокировать соединения без VPN»*: это может отключить интернет у невыбранных приложений.

При обрывах разреши Happ работу в фоне и проверь батарею. Samsung: списки спящих приложений; Xiaomi/Redmi/POCO: фоновый автозапуск. Названия зависят от телефона. При смене Play/APK перенос настроек не гарантирован.
== Проверка перед поездкой
+ Telegram действительно идёт через VPN, невыбранное приложение — через местного провайдера. Работоспособность Telegram сама по себе не доказывает маршрут.
+ Режим и список сохраняются при смене Netcup/Cherry, переподключении, перезагрузке и обновлении Happ; связь восстанавливается после блокировки экрана.
+ После установки нового приложения его можно выбрать и переподключиться; проверь также DNS и обе сети — Wi-Fi и мобильную.
+ Если Play недоступен, установка официального APK и ручное обновление работают на этом телефоне; импорт из буфера не требует второго экрана.

#text(fill: muted)[Проверки на семейных телефонах ещё не выполнены. Портал — памятка; настройки меняются в Happ. Для отдельного AmneziaWG 3.1 этот режим не проверен.]
]
