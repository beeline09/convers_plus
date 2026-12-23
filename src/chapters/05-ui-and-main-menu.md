# 05. Интерфейс: модули, главное меню, подменю, строки

Все имена — по строкам, которые использует модуль; модули выделены по диапазонам адресов функций и принадлежности
к структурам состояния в ОЗУ.

| модуль | функции | структура | как решает «доступен» |
|---|---|---|---|
| Громкость/радио | 0x54450–0x5493F | 0x40009816 (+ флаги подменю 0x4000982E–35) | `FUN_646d0 \|\| FUN_566d2` |
| Телефон | 0x54C18–0x57684, 0x5C000–0x5D100 | — | `FUN_570b8`; строки «No entry / Read error / No files / Disconnected / unknown» |
| Медиа (CD/MP3) | 0x5DCB4–0x5E3F4 | 0x4000A03C | CD: `FUN_5e526`; CD Changer: `FUN_5e4e4` |
| Списки | 0x59E78–0x5A45C, 0x5FB00–0x60100 | 0x40009ED0 / 0x40009F78 / 0x4000A328 | — |
| Навигация | 0x626C0–0x637D0 | 0x4000A3C8, блок 0x4000A41D, список 0x4000A550 | `FUN_4b7e0` (см. ниже и [06-navigation.md](06-navigation.md)) |
| AUX | 0x64366–0x651B0 | 0x4000A74A | `FUN_6511c` = бит 0 байта 0x4000A759; Aux2 `FUN_67922` = AUX && бит 2 флага 0x4000ABFC |
| AUX/Bluetooth/USB (второй) | 0x67DE6–0x6A1A0 | 0x4000ABF0, 0x4000AC14, 0x4000AD30, 0x4000AE50, 0x4000AE68 | `FUN_569ba`: `FUN_2ff32() ∈ [2..19]` и `FUN_56000() ∈ {1,2,5,6}` |
| SD-карта | 0x66450–0x67C18 | 0x4000A8A0 | `FUN_67bd0` = бит 1 флага 0x4000AC07 |
| Сообщения/предупреждения | 0x26904, 0x2DAF2… | 0x400075BE | `FUN_26904` переключает элементы через `FUN_2daf2(0x10,1)`, `2db3e(8,1)`, `2e014(4)`, `2dc24(0x10)`, `2db82(8)` |

## Главное меню

Экранная запись главного меню — с 0x7B9FC (заголовок `{…, 0x0007B880, 0, 0x40008D1E, 0x40008D20, 0, 3, 0x7B874,
0x78D14, 0x4000188C, 0x00D2001E, 0x001A0000}`), на неё ссылаются функции 0x4417C, 0x45630, 0x486B8, 0x48F50,
0x49420. Пункты — записи по 0x48 байт, начиная с 0x7BA40:

```
{ u32 a;                    // 0x0100002A у обычных пунктов; у «Навигации» — указатель на таблицу 0x7B83C
  u32 name[11];             // 11 указателей на строки (EN, DE, IT, FR, ES, TR, …, NL, PL, PT, …)
  u32 available;            // предикат: FUN() -> 0/1
  u32 on_open;              // обработчик открытия
  u32 icons;                // таблица иконок data-flash 0x3000xxxx
  u32 0; u32 0;
  u32 flag_ptr; }           // RAM-байт состояния пункта или 0
```

| пункт | запись | available | on_open | иконки | flag_ptr | строки (EN / DE) |
|---|---|---|---|---|---|---|
| Navigation | 0x7BA40 | **FUN_4b7e0** = `(флагиНавигации & 1) && !(флагиНавигации & 8)` (слово 0x4000A47C) | FUN_4b89c = `aux[0xE] == 0 && (флагиНавигации & 8)` | 0x7B8A0 (+ таблица 0x7B83C) | 0 | Navigation / Navigation / Navigazione |
| CD | 0x7BA8C | FUN_4b816 = `FUN_5e526 != 0` | FUN_4b900 | 0x7B8C0 | 0x40008D19 | CD |
| CD Changer | 0x7BAD4 | FUN_4b800 = `FUN_5e4e4 != 0` | FUN_4b8b8 | 0x7B8B0 | 0x40008D1A | CD Changer / CD Wechsler |
| SD card | 0x7BB1C | FUN_4b890 = `FUN_67bd0` | FUN_4baf0 | 0x7B930 | 0x40008D1D | SD card |
| Radio | 0x7BB64 | FUN_4b828 = `FUN_646d0 \|\| FUN_566d2` | FUN_4b94a | 0x7B8D0 | 0x40008D18 | Radio / Radio |
| Auxiliary input | 0x7BBAC | FUN_4b85a = `FUN_6511c \|\| FUN_67922` | FUN_4ba7c | 0x7B920 | 0x40008D1C | Auxiliary input / Auxiliary Eingang |
| Phone | 0x7BBF4 | FUN_4b840 = `FUN_570b8` | FUN_4b9b0 | 0x7B8E0 | 0x40008D17 | Phone / Telefon |
| Trip computer | 0x7BC3C | FUN_4b852 = 1 | FUN_4ba2c | 0x7B8F0 | 0 | Trip computer / Bordcomputer |
| Settings | 0x7BC84 | FUN_4b856 = 1 | FUN_4ba30 | 0x7B900 | 0 | Settings / Einstellungen |
| Auxiliary input (второй) | 0x7BCCC | FUN_4b874 = `!FUN_4b85a && FUN_569ba` | FUN_4ba34 | 0x7B910 | 0x40008D1B | Auxiliary input / Aux-ingang |

Конец таблицы 0x7BD14.

Кто вычисляет предикты: `FUN_45486` и `FUN_45868` вызывают все предикты подряд (это построение списка
пунктов меню), `FUN_45cc6` — «есть ли хоть один доступный пункт» (вызывается из 0x14646, 0x43F62, 0x444CA,
0x45D12, 0x46006, 0x4A3E4, 0x4AA10, 0x5AB22, 0x5AF52, 0x5AF96). `FUN_5b87e`: если пункт «Навигация» недоступен
или `FUN_4b89c` → `FUN_00063944(FUN_48b48())`.

Таблица 0x7B83C у пункта «Навигации»: `{0x30004BFC, 0x30004C8C, 0x30004C44, 0, 2, 1, 0×5, 2, 0xFF, 0x30002F70,
0x3000455C}` — иконки и параметры состояния.

## Подменю

| подменю | таблица | пункты / обработчики |
|---|---|---|
| Радио | 0x80A10 | Station List, FM, FM1, FM2, FM3, FM-AST, DAB, AM, AM-AST; флаги 0x4000982E–35; обработчики FUN_54769…FUN_5493F |
| Телефон | 0x81A60 | Call status (fn_55CF7/55D39), Redial (55CCF/55D1F), Phone book; строки @0x81C7A+: Phone book, Redial, Last in calls, Last out calls, Call status, Missed calls |
| Навигация | 0x7BD98 | Home, Destinat. mem., Destinat. A-Z, Last destinat., Cancel guidan.; строки «NAV info», «Help screen», «On guidance», «DigiSpeedo» |

## Строки

Главное меню и подменю: «Main menu»; Trip computer: «Dist. to empty», «Instant. Fuel», «Average fuel»,
«Average speed», «Reset…»; Settings: «Display», «Chimes», «ACC», «Forward Alert», «Hill launch», «Tyre Pressure»,
«Alarm», «Aux. heater», «Advanced», «Personalise», «Colour themes», «Dimming», «Configure», «Language»,
«Measure unit»; Messages: «Tyre Pressure», «Service», «Information»; тексты предупреждений.
Строки приборки лежат в **двух** местах:

1. внутренний флеш (образ `1122-preFL-main.bin`) — имена пунктов меню, подменю, настроек, сообщения модулей:
   `out/strings.txt`, 11 204 строки с адресами (у рестайлинга те же строки сдвинуты примерно на +0xC7B8 и нет
   «DigiSpeedo»);
2. внешняя data-flash (`1122-preFL-flash.bin`, адреса 0x3000xxxx) — таблица текстов дисплея на 10 языках
   (EN, DE, IT, FR, ES, TR, PT, NL, PL, SV), начиная с 0x0AD85C: громкость, телефон, диапазоны радио, состояния
   CD/USB/iPod, навигация, сервис, охрана, бортовой компьютер и т.д. — полный английский блок в
   [gen-dataflash-strings.md](gen-dataflash-strings.md), назначение файла — в [10-materials.md](10-materials.md).
