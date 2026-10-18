// One template, the same normalized profile model as the encrypted portal.
#let p = json(bytes(sys.inputs.profile))
#let android = p.at("android_happ", default: (default_mode: none, setup: "manual"))
#let android_first = sys.inputs.at("variant", default: "ios") == "android"
#let invitation = sys.inputs.invitation
#let primary = p.connections.at(0).name
#let backup = p.connections.at(1).name
#let alternative = p.connections.at(2).name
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
#let code(value, size: 9.2pt, clickable: false) = {
  set text(font: ("Menlo", "DejaVu Sans Mono"), size: size, fill: ink, hyphenate: false)
  set par(leading: 0.3em)
  // linebreaks permit full links without clipping or introducing copied spaces.
  show raw: it => text(it.text)
  block(width: 100%, breakable: true, inset: 10pt, radius: 6pt,
    fill: rgb("171d24"),
    if clickable { link(value, raw(value, block: true)) }
    else { raw(value, block: true) })
}
#link(invitation, block(width: 100%, inset: 10pt, radius: 8pt, fill: mint)[
  #text(size: 12pt, fill: rgb("0b0d10"), weight: "bold")[Открыть мою страницу подключения]
  #linebreak()
  #text(size: 10pt, fill: rgb("0b0d10"))[connect.kudyablik.eu]
])
#v(3mm)
#label[ЛИЧНЫЙ КОМПЛЕКТ / OFFLINE EDITION]
#v(3mm)
#block(text(size: if p.greeting.len() > 30 { 12pt } else { 16pt })[Здравствуй, #p.greeting.])
#text(size: 10pt, fill: muted)[Happ: на личной странице выше нажми «Скопировать для Happ» → Happ → «+» → импорт из буфера.]
#if p.demo [#v(2mm) #text(size: 10pt, fill: purple)[ДЕМО · Подключиться нельзя.]]
#v(2mm)
#panel[
  == Начни здесь
  #if android_first [
  + Установи #link("https://github.com/Happ-proxy/happ-android/releases/latest")[*Happ · официальный APK*]. Или #link("https://play.google.com/store/apps/details?id=com.happproxy")[*Google Play*], если доступен.
  + На личной странице скопируй *#primary / Happ* → Happ → «+» → импорт из буфера.
  + Настрой приложения (стр. 2).
  + Подключи #primary. Включай *одно* VPN-приложение за раз.
  ] else [
  + Установи *Shadowrocket* из App Store.
  + На личной странице скопируй *#primary / Shadowrocket* → приложение → импорт из буфера.
  + Разреши VPN-подключение и подключи #primary.
  + Включай *одно* VPN-приложение за раз.
  ]
]
#v(3mm)
#text(size: 10pt, fill: muted)[Один телефон: копирование или скачивание профиля. Плотный QR увеличь на втором экране.]
#v(2mm) #text(size: 10pt, fill: muted)[#alternative: скачай .conf на личной странице → AmneziaWG 3.1 → «+» → импорт файла. Без сайта полный текст есть в PDF; отдельный файл не приложен.]
#v(2mm)
#text(size: 10pt, fill: muted)[Не удаляй работающий профиль до проверки нового. Без сайта используй инструкции ниже.]
#pagebreak()
#label[БЫСТРАЯ НАСТРОЙКА / ТРИ ПОДКЛЮЧЕНИЯ]
#if android_first [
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
#text(size: 11pt, fill: muted)[Браузер не выбран? Местный IP — нормально. Это не проверка Telegram. Подробная проверка, DNS и перезагрузка — в конце PDF.]
#text(size: 10pt)[IP серверов:\ #for (i, c) in p.connections.enumerate() [#c.name #c.ip#if i < 2 [; ]].]
] else [
= Выбери свой маршрут.
#for (i, c) in p.connections.enumerate() [
  #panel[
    #block(text(size: 15pt)[0#(i + 1) / #c.name])
    #block(text(size: 10pt, fill: mint)[#if c.kind == "awg" [AmneziaWG 3.1] else [#c.subtitle]])
    #v(1mm)
    #if c.kind == "awg" [
      Скачай *.conf* на личной странице → AmneziaWG → «+» → импорт файла. Полный текст есть далее.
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
#set page(width: 210mm, height: 297mm, margin: (x: 16mm, y: 16mm))
#show heading.where(level: 1): set text(size: 30pt, weight: "medium")
#show heading.where(level: 2): set text(size: 17pt, weight: "medium")
#for c in p.connections [
  #pagebreak()
  #set text(size: 10pt)
  #label[ПОЛНЫЙ ПРОФИЛЬ / ЛИЧНЫЙ ДОСТУП]
  = #c.name
  #block(text(fill: muted)[#c.subtitle])
  #block(text(size: 9pt, fill: muted)[#c.description])
  #if c.kind == "xray" [
    #grid(columns: (1fr, 1fr), gutter: 10mm,
      [*Shadowrocket · iOS/iPadOS* #v(3mm) #qr(c.imports.shadowrocket.qr_file, width: 34mm)],
      [*Happ · сканируй внутри Happ* #v(3mm) #qr(c.imports.happ.qr_file, width: 34mm)])
    #v(3mm)
    #block(text(size: 8pt, fill: muted)[Shadowrocket: fingerprint=Chrome140 из рабочего экспорта. Проверка свежего импорта обязательна. Happ: Xray hellochrome_131, без Vision flow.])
    #block(text(size: 9pt, weight: "bold")[Открыть в Shadowrocket])
    #code(c.imports.shadowrocket.uri, clickable: true)
    #block(text(size: 9pt, weight: "bold")[Happ · только для копирования])
    #block(text(size: 9pt, fill: muted)[Скопируй всю строку ниже → открой Happ → «+» → импорт из буфера. Нажатие на VLESS-ссылку может открыть Shadowrocket. Удобнее копировать на личной странице в начале PDF.])
    #code(c.imports.happ.uri)
    #block(text(size: 9pt, weight: "bold")[Полная конфигурация Xray / Happ JSON])
    #code(c.files.first().content)
  ] else [
    #grid(columns: (auto, 1fr), gutter: 7mm,
      qr(c.imports.awg.qr_file, width: 43mm),
      [*AmneziaWG 3.1* #v(3mm) На личной странице скачай *#c.files.first().name* → открой AmneziaWG → «+» → импорт из файла.
      #v(3mm) На одном телефоне предпочти файл. Плотный QR увеличь на втором экране и сканируй внутри приложения.
      #v(3mm) Отдельный .conf не приложен к PDF. Без сайта сохрани полный текст ниже как .conf.])
    #v(5mm)
    #code(c.files.first().content, size: 10pt)
  ]
]
#pagebreak()
#set text(size: 10pt)
#label[ВОССТАНОВЛЕНИЕ / СОХРАНИ ЭТУ СТРАНИЦУ]
= Связь, даже если\ планы изменились.
== Официальные приложения
#text(size: 9pt)[
  Shadowrocket (iOS 13+):\ #link("https://apps.apple.com/app/shadowrocket/id932747118")
  #v(2mm)
  Happ (iOS 15+):\ #link("https://apps.apple.com/app/happ-proxy-utility/id6504287215")
  #v(2mm)
  Happ Android / официальный APK:\ #link("https://github.com/Happ-proxy/happ-android/releases/latest")
  #v(2mm)
  Happ Google Play (регион РФ не гарантирован):\ #link("https://play.google.com/store/apps/details?id=com.happproxy") #v(2mm)
  Happ Windows/macOS:\ #link("https://github.com/Happ-proxy/happ-desktop/releases/latest")
  #v(2mm)
  AmneziaWG iOS/macOS (iOS 15+):\ #link("https://apps.apple.com/app/amneziawg/id6478942365") #v(2mm)
  AmneziaWG Android / официальный APK:\ #link("https://github.com/amnezia-vpn/amneziawg-android/releases/latest")
  #v(2mm)
  AmneziaWG Windows:\ #link("https://github.com/amnezia-vpn/amneziawg-windows-client/releases/latest")
]
#parbreak()
App Store зависит от региона. Если Play недоступен, используй только официальный APK; разреши установку для скачивающего приложения, затем отключи разрешение. APK обновляются вручную.
== Проверка и помощь
*Все приложения через VPN:* открой #link("https://api.ipify.org") и сравни IPv4 с выбранным маршрутом в PDF. Для полного режима отключи прямые исключения в Happ.

*Только выбранные приложения:* проверь выбранное приложение, например Telegram, и отдельно невыбранный сервис. Браузер может правильно сохранять местный российский IP; это не надёжная проверка VPN для Telegram.

Проверь Wi-Fi/мобильную сеть, переход между ними и восстановление после блокировки экрана. DNS/IPv6 и свежие импорты ещё требуют проверки на устройстве.

Если соединения нет: отключи другой VPN, проверь обычный интернет и автоматическое время, обнови приложение, попробуй другой сервер. Сообщи Дмитрию название сервера, приложение, версию и текст ошибки. Не отправляй ключи или полный профиль.
== Потеря телефона или утечка
Удаление приглашения не отзывает уже импортированный VPN. Сразу сообщи Дмитрию: нужно отозвать именно это устройство на всех трёх серверах и проверить отказ старых профилей. Остальные устройства не требуют ротации.

После импорта удали лишние копии профилей из загрузок, сообщений и корзины. PDF содержит полные ключи: храни его как личный документ. Пароль dima не защищает от подбора или намеренного просмотра.
#pagebreak()
#set text(size: 10pt)
#show heading.where(level: 2): set text(size: 14pt)
#label[ANDROID / ДОПОЛНИТЕЛЬНО]
= Настроить один раз.\ Проверить на телефоне.
== Режим и установленные приложения
*on / ВКЛ* — выбранные идут через Happ; *bypass / Обход* — выбранные идут напрямую, остальные через Happ; *off / ВЫКЛ* — фильтр приложений отключён. Для режима «Только выбранные» нужен *on*, не bypass. Правила Happ внутри туннеля тоже могут иметь прямые исключения: для строгого режима по приложениям отключи их. С JSON фильтр приложений не проверен; начни с VLESS-ссылки.

Telegram из Play: *org.telegram.messenger*; с telegram.org: *org.telegram.messenger.web*. YouTube: *com.google.android.youtube*. Выбирай именно установленный клиент; другие клиенты и копии могут отличаться. Новое приложение отметь вручную и переподключись.
== DNS и потеря соединения
Для выбранных приложений DNS зависит от Happ; для исключённых ожидается обычная сеть Android. Private DNS и встроенный DoH могут менять путь: фактическое разделение DNS ещё не проверено. Без блокировки соединений при остановке Happ приложения обычно возвращаются к местному интернету: это не аварийная блокировка утечек.
== После перезагрузки и в фоне
Если доступно: Android → VPN → Happ → *«Всегда включённый VPN»*. Официальный APK 4.7.1 заявляет поддержку в манифесте; работу после перезагрузки ещё нужно проверить. *Не включай «Блокировать соединения без VPN»*: это может отключить интернет у невыбранных приложений.

При обрывах разреши Happ работу в фоне и проверь батарею. Samsung: списки спящих приложений; Xiaomi/Redmi/POCO: фоновый автозапуск. Названия зависят от телефона. При смене Play/APK перенос настроек не гарантирован.
== Проверка перед поездкой
+ Telegram действительно идёт через VPN, невыбранное приложение — через местного провайдера. Работоспособность Telegram сама по себе не доказывает маршрут.
+ Проверь, что режим и список сохраняются при смене #primary/#backup, переподключении, перезагрузке и обновлении Happ; связь восстанавливается после блокировки экрана.
+ После установки нового приложения его можно выбрать и переподключиться; проверь также DNS и обе сети — Wi-Fi и мобильную.
+ Если Play недоступен, установка официального APK и ручное обновление работают на этом телефоне; импорт из буфера не требует второго экрана.

#text(fill: muted)[Проверки на семейных телефонах ещё не выполнены. Портал — памятка; настройки меняются в Happ. Для отдельного AmneziaWG 3.1 этот режим не проверен.]
