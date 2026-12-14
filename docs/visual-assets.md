# Графические ресурсы DotaCoach AI

Шесть иллюстраций Dota 2 предоставил владелец проекта. Он подтвердил разрешение на их публикацию в GitHub и на Render, а также на использование ресурсов Steam CDN. Имена авторов и отдельные условия разрешения указываются по мере подтверждения. Ссылки на публикации о героях и комплектах помогают опознать изображения.

| Иллюстрация в `frontend/public/art/` | AVIF для широкого / узкого экрана | Происхождение |
| --- | ---: | --- |
| `axe*.avif` | 78,5 / 43,3 КБ | Вложение с Axe в доспехах The Red Conqueror. [Портфолио Тома Стоквелла](https://tstockwell.artstation.com/projects/ykm48), [публикация изображения](https://www.goodfon.com/games/wallpaper-dota-2-axe-mogul-khan-topor.html) |
| `shadow-fiend*.avif` | 54,4 / 23,8 КБ | Вложение с Shadow Fiend в облике Demon Eater. [Обновление Rekindling Soul](https://www.dota2.com/rekindlingsoul/) |
| `dragon-knight*.avif` | 56,2 / 26,1 КБ | Вложение с Dragon Knight и его драконьей формой. [Страница героя](https://www.dota2.com/hero/dragonknight) |
| `rubick*.avif` | 29,5 / 17,5 КБ | Вложение с Rubick. На главной и странице загрузки используются разные кадрирования. [Страница героя](https://www.dota2.com/hero/rubick) |
| `juggernaut*.avif` | 36,7 / 16,7 КБ | Вложение с Juggernaut и духом дракона из Bladeform Legacy. [Обновление Valve](https://www.dota2.com/bladeformlegacy?l=english) |
| `storm-spirit*.avif` | 42,5 / 20,7 КБ | Вложение с Storm Spirit среди молний. [Страница героя](https://www.dota2.com/hero/stormspirit) |

У главной иллюстрации есть запасные WebP на 69,0 и 39,4 КБ. Браузер предзагружает один подходящий вариант Axe. Иллюстрации нижних глав запрашиваются рядом с видимой областью.

- `paper.webp` — адаптация предоставленного образца Paper 002 в тайл 768 × 768, 23,3 КБ. [ambientCG](https://ambientcg.com/view?id=Paper002), [CC0 1.0](https://docs.ambientcg.com/license/)
- `citadel.avif` — фоновая панорама предыдущей версии проекта, созданная ImageGen. В новом оформлении не используется: вместо неё CSS-композиция со статической SVG-маской.
- `inspector-storm.webp` — снимок интерфейса с реальными эпизодами Storm Spirit из матча 9138984779, 14,8 КБ. Снимок содержит телеметрию, а игровой проигрыватель показывает видео только для эпизодов с подключённой записью.
- Replay Inspector загружает портреты и иконки через Steam CDN по идентификаторам из реплея. При отсутствующем изображении рядом с обозначением сохраняется имя героя, способности или предмета. [Пример портрета](https://cdn.cloudflare.steamstatic.com/apps/dota2/images/dota_react/heroes/storm_spirit.png), [пример способности](https://cdn.cloudflare.steamstatic.com/apps/dota2/images/dota_react/abilities/storm_spirit_ball_lightning.png), [пример предмета](https://cdn.cloudflare.steamstatic.com/apps/dota2/images/dota_react/items/phase_boots.png)
- SVG-маски и знак DC входят в оформление проекта. Playfair Display загружается локально в двух поднаборах WOFF2. [SIL Open Font License 1.1](../frontend/public/licenses/playfair-display.txt)

## Художественное обновление

- `art/portraits/*.webp` — шесть небольших кадрирований из предоставленных иллюстраций Axe, Juggernaut, Storm Spirit, Rubick, Shadow Fiend и Dragon Knight; новых генеративных изображений нет.
- Для выбранного героя в Inspector используется подходящая иллюстрация из этих шести либо оригинальный портрет Steam CDN. При недоступном CDN остаётся нейтральное обозначение и текст.
- Право на публикацию сторонних иллюстраций по-прежнему определяется исходными разрешениями; в обновлении не заявляется новая лицензия на них.
