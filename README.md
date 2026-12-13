# DotaCoach AI

Персональный тренер Dota 2 анализирует оригинальные записи `.dem`. Таймкоды и тики связывают будущие голосовые объяснения с эпизодами в оригинальном 3D-реплее. Сейчас в проекте работает Go-парсер на Manta v1.5.2.

## Replay Inspector на Windows 11

Нужны Python 3.11+ и Node.js 22.12+ с npm. Для импорта `.dem` нужен Go с версией из `replay-parser/go.mod`. Из корня проекта в PowerShell:

```powershell
.\scripts\inspector.ps1 -Setup
```

Локальные страницы доступны на [главной](http://127.0.0.1:8000/), в [форме загрузки](http://127.0.0.1:8000/upload) и в [Replay Inspector](http://127.0.0.1:8000/inspector). При следующих запусках `-Setup` можно опустить. `-Port 8010` меняет порт. Если Python доступен только по полному пути, перед запуском укажите его в `$env:DOTACOACH_PYTHON`.

На странице загрузки перетащите или выберите `.dem` Source 2 размером до 512 МиБ и нажмите «Начать разбор». FastAPI передаёт временный файл существующему Go-парсеру, добавляет успешную выгрузку в `storage` и открывает матч в инспекторе. При повторной загрузке открывается уже существующая выгрузка. Видео подключается отдельно по метаданным фрагмента. Если `GOCACHE` не задан, команда запуска использует `dota-coach-ai-go-build` в системной временной папке.

Инспектор читает реальные выгрузки из `storage`. Если есть несколько выгрузок матча, выбирается наиболее полная по версии схемы и размеру файла. Выберите матч, игрока и эпизод. Позиция задаётся вручную в интерфейсе. Из журнала боевых событий выводятся только записи, связанные с выбранным игроком. На шкале доступны реальные снимки телеметрии с отдельным номером тика снимка.

На шкале ромб обозначает смерть, кольцо — подтверждённое воскрешение. Кнопка «К событию» возвращает к его тику. Кнопка «Повтор» циклически проигрывает пересечение окна эпизода с откалиброванной частью видео. Игровые часы события, позиция в реплее и секунды видео показываются отдельно.

Под расстояниями можно раскрыть перезарядки способностей и предметов. Инспектор запрашивает состояния слотов для тика выбранного снимка. Ноль означает, что парсер зафиксировал нулевую перезарядку. Прочерк означает, что значение отсутствует. Для изменившихся слотов доступен тик изменения. Перезарядки показаны как наблюдения из реплея без расчёта промежуточного обратного отсчёта.

### Подключение оригинального видео

Откройте `.dem` в клиенте Dota 2 и запишите нужный фрагмент на MP4 или WebM. Перенесите видео и JSON-манифест в `storage/videos`. Манифест создаётся для конкретных матча и игрока. Его имя без расширения используется как ID ролика. Имя файла и манифеста может различаться.

Манифест должен содержать следующие поля:

| Поле | Источник |
| --- | --- |
| `match_id`, `player_id` | ID матча строкой и ID игрока числом из выгрузки |
| `file` | Имя файла MP4 или WebM в `storage/videos` |
| `start_tick`, `end_tick` | Первый и последний подтверждённые тики внутри ролика |
| `start_game_time_seconds` | Время на игровых часах в первой точке или `null` |
| `duration_seconds` | Полная длительность видео в секундах |
| `sync_points` | Массив из двух или более объектов с `tick` и соответствующим `video_seconds` |

Первая и последняя точки должны соответствовать `start_tick` и `end_tick`. Тик и время видео должны строго возрастать. Добавляйте промежуточные точки там, где изменялась скорость воспроизведения. Если в записи был монтажный разрыв, разметьте отдельные фрагменты. Игровое время показывается отдельно, а переход видео к событию рассчитывается только по заданным точкам. Если на тик события подходит несколько фрагментов, открывается самый короткий. При отсутствии сопоставленного видео доступны остальные данные эпизода.

Пример создания манифеста из измеренных значений в PowerShell. Дробные секунды вводите через точку. `null` в примере можно заменить известным игровым временем на первой отметке.

```powershell
$videoFolder = New-Item -ItemType Directory -Force 'storage/videos'
$clipName = Read-Host 'Имя уже скопированного видео с расширением'
$firstTick = [int](Read-Host 'Первый подтверждённый тик')
$lastTick = [int](Read-Host 'Последний подтверждённый тик')
$meta = @{
    match_id = Read-Host 'ID матча'
    player_id = [int](Read-Host 'ID игрока из JSON')
    file = $clipName
    start_tick = $firstTick
    end_tick = $lastTick
    start_game_time_seconds = $null
    duration_seconds = [double](Read-Host 'Длительность видео в секундах')
    sync_points = @(
        @{tick = $firstTick; video_seconds = [double](Read-Host 'Секунда видео для первого тика')}
        @{tick = $lastTick; video_seconds = [double](Read-Host 'Секунда видео для последнего тика')}
    )
}
$manifest = Join-Path $videoFolder.FullName ([IO.Path]::GetFileNameWithoutExtension($clipName) + '.json')
if (Test-Path -LiteralPath $manifest) { throw 'Манифест с таким именем уже есть. Отредактируйте его напрямую.' }
$meta | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath $manifest -Encoding utf8
```

Используйте латинские буквы, цифры, дефис или подчёркивание в имени манифеста. В инспекторе нажмите «Проверить видео» на выбранном эпизоде.

API возвращает каталог, карточку матча, состав, эпизоды, один выбранный эпизод и состояние на тике. `GET /api/matches/{match_id}/players/{player_id}/actions?tick=…` возвращает последнее наблюдение каждого занятого слота на указанном тике или раньше. Полная выгрузка в браузер не передаётся. Поток MP4 или WebM поддерживает перемотку через HTTP Range. [FileResponse в Starlette](https://starlette.dev/responses/#fileresponse)

Контракт будущего аналитического модуля находится в `backend/analysis.py`. Он принимает эпизод, телеметрию, боевые события и видеокадры с привязкой к тикам. Выводы аналитика должны ссылаться на тики наблюдений.

```powershell
.\scripts\inspector.ps1 -Test
npm.cmd --prefix frontend test
npm.cmd --prefix frontend run build
cd replay-parser
go test ./...
go vet ./...
go mod verify
```

### Художественная главная

Переключатель «Качество эффектов» находится в шапке. Сбалансированный режим включён по умолчанию. Высокое качество добавляет глубину при прокрутке и больше искр. Низкое оставляет функциональные переходы. Настройка системы `prefers-reduced-motion` имеет приоритет. Главная использует CSS-анимации и статические SVG-маски. Единственный цикл Canvas для искр приостанавливается вне кадра и в скрытой вкладке. [Источники и размеры артов](docs/visual-assets.md)

[Замеры Lighthouse до и после и результаты проверки](docs/performance-redesign.md)

### Развёртывание

Текущий сервис Render может продолжать собирать Vite и запускать FastAPI в одном сервисе. Сборка создаёт отдельные HTML-входы для `/`, `/upload` и `/inspector`. FastAPI выставляет `no-cache` для HTML и длительный кэш для файлов с хешем Vite. При надобности Frontend Static Site может использовать те же три выходных HTML-файла с правилами rewrite `/inspector → /inspector.html` и `/upload → /upload.html`.

Для раздельного размещения задайте `VITE_API_BASE_URL` при сборке, например `https://api.example.com`. На FastAPI задайте `DOTA_COACH_CORS_ORIGINS` со списком разрешённых origin через запятую. В стандартной локальной сборке обе переменные можно опустить. После простоя бесплатный сервис Render может запускаться дольше. Его локальные загруженные файлы требуют постоянного хранилища, если их нужно сохранять после перезапуска. [Особенности бесплатных сервисов Render](https://render.com/docs/free#free-web-services)

<details>
<summary>Иллюстрация интерфейса</summary>

Встроенный ImageGen использован для оригинальных сцен и фигур, которые теперь находятся в `frontend/public/art/`. Ниже сохранены промпты исходных иллюстраций. Игровое видео подключается к соответствующим эпизодам.

> Use case: stylized-concept. A 2.45:1 wide original dark fantasy header artwork, no graphic design elements or typography. The user's image is a mood reference for a coal-black battlefield and oxblood accent. An original scarred red-skinned veteran warrior in battered blackened iron armour and a stitched dark cloak, carrying a weighty chipped war hammer downwards, chest-up on the right half of the frame with face around x=69%, chin down and focused. Folklore and woodcut-inspired armor shapes, swept cloth, dark rock, pale smoke and a few ember flecks. Restrained palette: near-black India ink, graphite, deep dried crimson and desaturated bone highlights. Strong chiaroscuro, realistic physically rendered collectible game key art. Leave the left 44% dark, visually quiet and usable for overlaid white copy. Fade the periphery and lower edge into near-black. Original character design, no existing game character, no skulls as iconography, no gore, no logos, no text, no marks, no interface.

> Use case: stylized-concept. A wide 3:1 triptych composition without borders, one seamless hand-painted dark-fantasy concept artwork for three cropped editorial match cards. Three separate focal points at x=16%, 50%, 83% in the middle vertically: a war veteran in black plate in smoke with crimson cloth, a windswept jagged black stone fortress with a thin burning orange horizon, a silent battle standard with oxidised armour and red ember wisps. Low saturation charcoal, dark cool gray, black India ink washes, rust-red only in selective accents, subtle paper grain, strongly readable silhouettes. Keep bottom darker to receive pale UI labels. Original designs, no existing game characters, no text, no marks or interface.

> Use case: stylized-concept. A vertically framed isolated original dark-fantasy figure for a cutout in a textured editorial web collage. Full body, premium photoreal fantasy game concept art of a tall fire-scarred spectral guardian with an expressive asymmetrical black iron mask, obsidian lamellar armor with restrained ribbons of dried red enamel and a tattered long mantle curving gently toward bottom left. Graphite black, bone edge lighting, charcoal bruised red, vivid controlled contrast, crisp entire silhouette in frame. A few dark smoke wisps attached to the feet and hem only, no floor or background, genuinely transparent background. Original figure not any existing franchise character. No weapon necessary, no smoke over the face, no text, no marks or UI.

> Use case: stylized-concept. Isolated transparent-background full-body editorial illustration. Original veteran black-armored commander in a heavy weathered cloth mantle with selective muted rust-red material, a pale sharp face seen in three-quarter, one arm holding a rolled battle chart at the side. Front three-quarter pose, off-axis profile toward left, tall sculptural silhouette, elegant medieval fantasy visual storytelling, realistic textured metal, India ink shadow from mild dramatic lighting, all edges and complete boots inside artwork. Little attached dry-brush smoke near feet only, no background. No text, no heraldic marks, no interface, no existing game character.

</details>

## Разбор записи матча

Выполните команду из папки `replay-parser`. Вместо `test.dem` можно передать полный путь к записи в папке Steam.

```powershell
go run . -output '..\storage\match.json' '..\replays\test.dem'
```

`-output` записывает JSON в UTF-8 без BOM. Папка назначения должна существовать. Повторный запуск заменяет файл после успешного разбора и записи. `-json` выводит тот же JSON в стандартный поток вывода. При указании обоих флагов результат записывается в файл. Без этих флагов парсер выводит краткую сводку.

Чтобы сформировать эпизоды, выберите участника по `player_id` из списка `players` или передайте `-steam-id` с его SteamID64. Эти параметры взаимоисключающие. `-role` принимает позицию от 1 до 5 и записывает её как указанную вручную метку. Выбор игрока включает JSON-вывод. Данные остальных участников сохраняются.

```powershell
go run . -player-id 0 -output '..\storage\match-9138984779-situations.json' '..\replays\9138984779.dem'
```

Локальная копия `replays/9138984779.dem` взята из Steam. Реплеи и сформированные выгрузки исключены из Git.

## Данные в JSON

- `players` содержит имена игроков, героев и команды (`2` — Radiant, `3` — Dire). `player_id` связывает игрока с событиями, если его удалось сопоставить с данными записи.
- `hero_kills` содержит убийства, которые игра засчитала конкретному игроку. `hero_deaths` сохраняет события журнала боя, включая смерти от нейтральных крипов и события перед воскрешением. Смерти иллюзий исключены. Если на том же тике удалось однозначно сопоставить жертву с сущностью героя, `reincarnating: true` отмечает активное воскрешение. `false` означает, что флаг прочитан у умирающего или мёртвого героя и выключен. Без подтверждения поле отсутствует.
- `tick` указывает позицию в записи. Поле `time_seconds` содержит время относительно `0:00` на игровых часах, когда его можно определить. События до старта имеют отрицательное время.
- `hero_states` содержит кадры примерно раз в секунду по интервалу серверных тиков из `.dem`. Каждый кадр содержит `tick`, время записи `replay_time_seconds` и состояния выбранных героев игроков. `replay_time_seconds` отсчитывается от тика 0 записи. Для связи кадра с боевым событием используйте `tick`. Пропущенные пакеты могут увеличить расстояние между кадрами.
- Координаты `position.x/y/z` собраны из `CBodyComponent.m_cellX/Y/Z` и `CBodyComponent.m_vecX/Y/Z` через `cell × 128 + offset − 16384`. Герой определяется по `m_hSelectedHero` из данных игрока. [Преобразование координат в Clarity](https://github.com/skadistats/clarity/issues/200) · [Начало мировых координат Source](https://github.com/skadistats/skadi/wiki/Mapping-(World-&-Image-Coordinates))
- `health`, `max_health`, `mana` и `level` прочитаны из `m_iHealth`, `m_iMaxHealth`, `m_flMana` и `m_iCurrentLevel`. Неизвестные значения равны `null`. Во время драфта или вне области видимости записи состояние сущности может быть недоступно.
- Состояния `alive`, `dying`, `dead` получены из проверенных значений `m_lifeState`. Активный `m_bReincarnating` даёт `reincarnating`. Флаг наблюдался и при Reincarnation Wraith King, и при Aegis. Причина воскрешения в JSON пока не определяется. Обычный респаун и выкуп могут проявляться как переход в `alive`. Событие короче интервала выборки может отсутствовать в кадрах.

### Схема 2

- `schema_version` равен `2`. Исходные поля JSON сохраняют формат. В `players` добавлены `steam_id64` как строка и `hero_id` из `m_nSelectedHeroID`. `target_player` содержит выбранного участника или `null`. `game_build` берётся из Manta, а `patch_version` — внутренний номер `CDemoFileHeader.PatchVersion`, если он есть. `tick_interval_seconds` — длительность серверного тика.
- `combat_events` содержит урон, применение и срабатывание способностей, использование и покупку предметов и зарегистрированные сообщения о выкупе. У каждого события есть `tick` и время на игровых часах `time_seconds`, когда оно известно. Источник, цель и `damage_source` читаются из полей журнала боя. Для покупки `Value` указывает на имя предмета в `CombatLogNames`, а `TargetName` обозначает покупателя. Связь с игроком появляется при однозначном сопоставлении героя или при наличии явного ID в сообщении о выкупе. Иллюзии сохраняются как участники событий без привязки к ID основного героя.
- `action_state_changes` содержит изменения слотов относительно предыдущего снимка. `ability` читает `m_vecAbilities`, `item` читает `m_hItems`. Состояние содержит класс и номер сущности, уровень, `m_fCooldown`, `m_flCooldownLength`, заряды, время восстановления заряда и доступные флаги фазы применения, активации и перезарядки. Первое наблюдение слота записывается целиком. `state: null` сбрасывает предыдущий снимок при исчезновении наблюдаемой сущности или освобождении слота. До первого наблюдения состояние слота неизвестно. Для восстановления состояния на нужном тике применяйте изменения только до этого тика включительно.

### Эпизоды

`situations` формируется только для `target_player`. Для каждой сопоставленной записи смерти он содержит границы окна, исходное событие и три отдельных блока.

- `before` включает тики от `death_tick − 15 секунд` до тика строго перед смертью.
- `at` включает только тик смерти и снимок состояния этого тика, когда он доступен.
- `after` включает тики строго после смерти до `death_tick + 5 секунд` включительно.

Границы вычисляются по длительности серверного тика и ограничены длиной записи. Без длительности тика доступны только данные на тике события. Кадры содержат состояние выбранного героя, изменение его HP относительно предыдущего сопоставимого снимка, состояния союзников и противников и горизонтальные расстояния в мировых единицах. Блоки также содержат связанные с героями события и суммы наблюдаемого урона выбранного игрока. При отсутствии атрибутированных событий сумма равна `null`. `kind` разделяет подтверждённое воскрешение, смерть с выключенным флагом воскрешения и неизвестное состояние этого флага.

Для признаков модели до смерти используйте `before`. Смерть, события её тика и последствия лежат в `death`, `at` и `after`. Окна событий могут пересекаться. Кадры содержат доступные данные реплея, поэтому для модели с перспективой игрока видимость нужно восстановить отдельно. Текущие эпизоды сохраняют факты матча, пригодные для привязки к оригинальному 3D-реплею.

## Проверки

Из папки `replay-parser` запустите `go test ./...`. Тесты строят маленькую синтетическую демку для проверки формата, списка игроков, убийств, смертей и таймкодов. Отдельно проверяются неизвестные поля, переходы состояния и запись UTF-8.

Интеграционный тест рассчитан на запись `8957316516.dem`. Он сверяет события в журнале, моменты Reincarnation и Aegis, обычную смерть, возврат после выкупа и данные с выбранных героев. Укажите фактический путь из своей библиотеки Steam.

```powershell
$env:DOTA_COACH_TEST_REPLAY = 'C:\Program Files (x86)\Steam\steamapps\common\dota 2 beta\game\dota\replays\8957316516.dem'
$env:DOTA_COACH_TEST_REPLAY_SECOND = 'C:\Program Files (x86)\Steam\steamapps\common\dota 2 beta\game\dota\replays\8883481260.dem'
$env:DOTA_COACH_TEST_REPLAY_NEW = (Resolve-Path '..\replays\9138984779.dem').Path
go test -count=1 -v ./...
```

Тесты выбора игрока, боевых событий, границ эпизодов и разделения данных до и после смерти работают без Steam. Интеграционные тесты используют только те записи, пути к которым заданы. Дополнительные проверки Go — `go vet ./...` и `go mod verify`.
