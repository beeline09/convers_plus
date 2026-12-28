#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Собирает index.html — описание CAN приборки Ford Mondeo IV Convers+ — из текстовых файлов папки src.

    python3 gen.py [папка src] [файл результата]

Всё содержимое сайта лежит в src и написано по-русски:
  legend.txt            легенда: откуда взяты данные (доноры) и узлы шины с их цветами
  intro.md              вступление под шапкой
  second-tab.md         текст второй вкладки («шина авто»)
  mmcan/mechanics.json  то, что извлечено из прошивки механически: таблицы приёма и передачи, битовая карта сигналов
  mmcan/*.txt           описания кадров — по файлу на кадр (формат описан в README.md)
  chapters/NN-*.md      главы: подробные разборы на Markdown
  chapters/23-*.md      пошаговый протокол «что отправить, чтобы приборка сделала нужное» — отдельная вкладка

Оформление — по образцу autowp.github.io: те же блоки (шапка, легенда, индекс ID, оглавление, кадры) и та же
раскладка битовых схем: строка блоков моноширинного текста, подписи висят на пунктирных линиях под своими битами.
"""
import html
import json
import os
import re
import sys

LINE = 20            # шаг подписей битовой схемы по вертикали, пикселей
BOOTSTRAP = "https://maxcdn.bootstrapcdn.com/bootstrap/3.3.5"
GITHUB = "https://github.com/beeline09/convers_plus"
CHAPTERS = set()     # номера глав, на которые можно ссылаться из текста
STEPS_CHAPTER = "23"     # файл главы с этим номером показывается не среди глав, а третьей вкладкой
STEPS_PANE = "steps"     # id этой вкладки


def esc(text):
    return html.escape(str(text), quote=False)


def read_lines(path):
    with open(path, encoding="utf-8") as f:
        return f.read().splitlines()


# ------------------------------------------------------------------ описания кадров

def parse_frame(path):
    """Файл кадра: строки «ключ: значение» на верхнем уровне и блоки с отступом.

    Ключ с пустым значением открывает блок (описание, биты, структура, после, прошивка), «таблица: Название» — таблицу.
    В блоке «биты» строка поля: «биты | буквы | подпись», подписей может быть несколько через «|», продолжение
    подписи — строкой с отступом от восьми пробелов.
    """
    frame = dict(meta={"id": ""}, blocks={}, tables=[])
    state, target = None, None
    for raw in read_lines(path):
        if not raw.strip():
            if state in ("описание", "после", "прошивка") and target and target[-1] != "":
                target.append("")
            continue
        if raw[0] not in " \t":
            m = re.match(r"([^\s:]+):\s*(.*)$", raw)
            if not m:
                raise SystemExit("%s: не понял строку %r" % (path, raw))
            key, value = m.group(1), m.group(2).strip()
            if key == "таблица":
                state, target = "таблица", []
                frame["tables"].append(dict(name=value, rows=target))
            elif value == "":
                state, target = key, []
                frame["blocks"][key] = target
            else:
                frame["meta"][key] = value
                state = target = None
            continue
        line = raw.strip()
        if state in ("описание", "после", "прошивка"):
            target.append(line)
        elif state == "таблица":
            target.append(split_row(line))
        elif state == "структура":
            target.append([c.strip() for c in line.split("|")])
        elif state == "биты":
            if len(raw) - len(raw.lstrip()) >= 8 and target:
                target[-1]["info"].append(line)
            else:
                cells = [c.strip() for c in line.split("|")]
                target.append(dict(spec=cells[0], letters=cells[1] if len(cells) > 1 else "",
                                   info=[c for c in cells[2:] if c]))
        else:
            raise SystemExit("%s: строка с отступом вне блока: %r" % (path, raw))
    if not frame["meta"]["id"]:
        raise SystemExit("%s: нет строки «id:»" % path)
    frame["meta"]["id"] = frame["meta"]["id"].upper()
    return frame


def split_row(line):
    """Клетки таблицы через «|»; «\\|» — вертикальная черта внутри клетки."""
    cells, current, i = [], "", 0
    while i < len(line):
        if line[i] == "\\" and i + 1 < len(line) and line[i + 1] == "|":
            current += "|"
            i += 2
        elif line[i] == "|":
            cells.append(current)
            current = ""
            i += 1
        else:
            current += line[i]
            i += 1
    cells.append(current)
    # клетки от черты в начале строки и от черты в конце — лишние; пустые клетки внутри строки остаются
    # на месте, иначе поедут столбцы таблицы (главы приходят без первой черты, таблицы кадров — с ней)
    if len(cells) > 1 and line.rstrip().endswith("|"):
        cells = cells[:-1]
    if len(cells) > 1 and line.lstrip().startswith("|"):
        cells = cells[1:]
    return [c.strip() for c in cells]


SPEC = re.compile(r"b(\d+)\[(\d+)(?:\.\.(\d+))?\]")


def parse_spec(spec):
    """«b0[0..2], b1[0]» → [(байт, младший бит, старший бит), …]; бит 0 — младший"""
    out = [(int(m.group(1)), int(m.group(2)), int(m.group(3) or m.group(2))) for m in SPEC.finditer(spec)]
    if not out:
        raise SystemExit("не понял биты: %r" % spec)
    return out


def parse_hex(text):
    text = text.replace("0x", " ").replace(",", " ").strip()
    return [int(t, 16) for t in text.split()] if text else []


def parse_legend(path):
    legend, section = dict(доноры=[], узлы=[], **{"узлы-авто": []}), None
    for raw in read_lines(path) if os.path.exists(path) else []:
        if not raw.strip() or raw.startswith("#"):
            continue
        if raw[0] not in " \t":
            section = re.match(r"([^\s:]+):", raw).group(1)
            continue
        cells = [c.strip() for c in raw.strip().split("|")]
        if section == "доноры" and len(cells) >= 2:
            legend["доноры"].append(dict(key=cells[0], name=cells[1], note=cells[2] if len(cells) > 2 else ""))
        elif section in ("узлы", "узлы-авто") and len(cells) >= 2:
            legend[section].append(dict(key=cells[0], name=cells[1], color=cells[2], text=cells[3] if len(cells) > 3 else "white"))
    return legend


# ------------------------------------------------------------------ Markdown → HTML (подмножество, которого хватает главам)

def render_link(label, href):
    if re.match(r"gen-.*\.md", href):                              # таблицы из прошивки показаны в кадрах
        return '<a href="#toc">%s</a>' % label
    m = re.match(r"(\d\d)[^/]*\.md", href)                         # ссылка на другой документ — в главу
    if m:
        if m.group(1) == STEPS_CHAPTER:
            return '<a href="#%s">%s</a>' % (STEPS_PANE, label)
        return '<a href="#chapter-%s">%s</a>' % (m.group(1), label) if m.group(1) in CHAPTERS else label
    if re.match(r"https?://", href):
        return '<a href="%s" target="_blank" rel="noopener">%s</a>' % (html.escape(href, quote=True), label)
    if href.startswith("#"):
        return '<a href="%s">%s</a>' % (html.escape(href, quote=True), label)
    return label


def inline(text):
    """Одна строка Markdown: код, ссылки, жирный, курсив."""
    kept = []

    def keep(piece):
        kept.append(piece)
        return "\x00%d\x00" % (len(kept) - 1)

    text = re.sub(r"`([^`]*)`", lambda m: keep("<code>%s</code>" % html.escape(m.group(1))), str(text))
    text = re.sub(r"\[([^\]]*)\]\(([^)\s]*)\)", lambda m: keep(render_link(html.escape(m.group(1)), m.group(2))), text)
    text = html.escape(text, quote=False)
    text = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"(?<![\w*])\*([^*\s][^*]*)\*(?!\*)", r"<em>\1</em>", text)
    return re.sub(r"\x00(\d+)\x00", lambda m: kept[int(m.group(1))], text)


def is_list_item(line):
    return re.match(r"^\s*([-*+]|\d+\.)\s+", line)


def markdown(text):
    """Абзацы, списки, таблицы, код, цитаты, заголовки. Первый заголовок «#» — название главы, в текст не входит."""
    out, title, i = [], None, 0
    lines = text.splitlines()
    while i < len(lines):
        line = lines[i]
        if not line.strip() or re.match(r"^\s*[-*_]{3,}\s*$", line):
            i += 1
            continue
        if line.startswith("```"):
            i += 1
            code = []
            while i < len(lines) and not lines[i].startswith("```"):
                code.append(lines[i])
                i += 1
            out.append("<pre>%s</pre>" % html.escape("\n".join(code)))
            i += 1
        elif re.match(r"^#{1,5}\s", line):
            # «### Заголовок {#якорь}» — заголовок с id, чтобы на него можно было ссылаться из текста главы
            marks, heading, anchor = re.match(r"^(#{1,5})\s+(.*?)\s*(?:\{#([\w-]+)\})?\s*$", line).groups()
            if len(marks) == 1 and title is None:
                title = heading.strip()
            else:
                level = min(len(marks) + 1, 5)
                out.append('<h%d%s>%s</h%d>' % (level, ' id="%s"' % anchor if anchor else "", inline(heading.strip()), level))
            i += 1
        elif line.startswith(">"):
            quote = []
            while i < len(lines) and lines[i].startswith(">"):
                quote.append(lines[i].lstrip(">").strip())
                i += 1
            out.append("<blockquote>%s</blockquote>" % "<br>".join(inline(q) for q in quote))
        elif re.match(r"^\|", line) and i + 1 < len(lines) and re.match(r"^\|[\s:|-]+\|?\s*$", lines[i + 1]):
            head = split_row(line[1:])
            i += 2
            body = []
            while i < len(lines) and re.match(r"^\|", lines[i]):
                row = split_row(lines[i][1:])
                body.append((row + [""] * len(head))[:len(head)])   # строка короче или длиннее шапки — по шапке
                i += 1
            out.append('<table class="table table-condensed table-bordered"><thead><tr>%s</tr></thead><tbody>%s</tbody></table>' % (
                "".join("<th>%s</th>" % inline(c) for c in head),
                "".join("<tr>%s</tr>" % "".join("<td>%s</td>" % inline(c) for c in row) for row in body)))
        elif is_list_item(line):
            ordered = line.strip()[0].isdigit()
            items = []
            while i < len(lines) and is_list_item(lines[i]):
                item = re.match(r"^\s*(?:[-*+]|\d+\.)\s+(.*)$", lines[i]).group(1)
                i += 1
                while i < len(lines) and lines[i][:1] in (" ", "\t") and lines[i].strip() \
                        and not is_list_item(lines[i]) and not re.match(r"^\s*(#|>|```)", lines[i]):
                    item += " " + lines[i].strip()             # продолжение пункта с отступом
                    i += 1
                items.append(inline(item))
            tag = "ol" if ordered else "ul"
            out.append("<%s>%s</%s>" % (tag, "".join("<li>%s</li>" % it for it in items), tag))
        else:
            para = [line.strip()]
            i += 1
            while i < len(lines) and lines[i].strip() and not re.match(r"^(#|>|\||```)", lines[i]) and not is_list_item(lines[i]):
                para.append(lines[i].strip())
                i += 1
            out.append("<p>%s</p>" % inline(" ".join(para)))
    return "\n".join(out), title


def paragraphs(lines):
    """Блок текста из файла кадра: абзацы по пустой строке, строки абзаца склеиваются."""
    out, current = [], []
    for line in list(lines) + [""]:
        if line == "":
            if current:
                out.append("<p>%s</p>" % inline(" ".join(current)))
            current = []
        else:
            current.append(line)
    return "".join(out)


# ------------------------------------------------------------------ битовая схема

def positions(field):
    """Номера колонок поля (старший бит байта — левее) по его диапазонам битов."""
    out = []
    for b, lo, hi in field["spans"]:
        out += [b * 8 + (7 - k) for k in range(hi, lo - 1, -1)]
    return out


def diagram(dlc, data, fields):
    """Строка блоков div.bits: биты без подписи — как в примере, поле — буквами, под ним div.info на глубине offset-N.

    Подписи развешены лесенкой: у самого правого поля — вверху, каждое левое — ниже всех, что правее, чтобы тексты
    (они тянутся вправо) не наезжали друг на друга. Высота блока — по самой глубокой подписи.
    """
    items = [f for f in fields if f["spans"]]
    owner = {}
    for f in items:
        letters = f["letters"].replace(" ", "")
        for n, p in enumerate(positions(f)):
            if p < dlc * 8:
                owner[p] = letters[n % len(letters)] if letters else "·"
    depth, used = {}, 0
    for f in reversed(items):
        depth[id(f)] = used
        if f["info"]:
            used += len(f["info"])
    bits = "".join(format(byte, "08b") for byte in data)
    chunks, current, current_field, shown = [], [], "начало", set()

    def flush():
        if not current:
            return
        text = html.escape("".join(current)).replace(" ", "&nbsp;")
        if current_field is None:
            chunks.append('<div class="bits">%s</div>' % text)
            return
        f = current_field
        if f["info"] and id(f) not in shown:          # у разорванного поля подпись выводится один раз, у первого куска
            shown.add(id(f))
            chunks.append('<div class="bits">%s<div class="info offset-%d">%s</div></div>' % (
                text, depth[id(f)], "<br>".join(inline(x) for x in f["info"])))
        else:
            chunks.append('<div class="bits">%s</div>' % text)

    for n in range(dlc * 8):
        f = next((x for x in items if n in positions(x)), None) if n in owner else None
        if f is not current_field:
            flush()
            current, current_field = [], f
        current.append((" " if n % 8 == 0 and n else "") + (owner[n] if n in owner else bits[n] if n < len(bits) else "0"))
    flush()
    deepest = max([depth[id(f)] + len(f["info"]) for f in items if f["info"]], default=0)
    return '<div class="structure clearfix" style="padding-bottom:%dpx">%s</div>' % ((deepest + 1) * LINE, "".join(chunks))


def plural(n, one, few, many):
    """Окончание русского счётчика: 1 функция, 2 функции, 5 функций, 21 функция, 11 функций."""
    return many if n % 100 in (11, 12, 13, 14) else {1: one, 2: few, 3: few, 4: few}.get(n % 10, many)


def auto_fields(rx):
    """Поля кадра без ручного описания: по одному на сигнал из битовой карты прошивки, буквами по порядку алфавита."""
    alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    fields = []
    signals = sorted(rx["signals"], key=lambda s: min(b * 8 + (7 - hi) for b, lo, hi in s["spans"]))
    for n, s in enumerate(signals):
        spans = [tuple(sp) for sp in s["spans"]]
        width = sum(hi - lo + 1 for _, lo, hi in spans)
        letter = alphabet[n % 26] * (1 + n // 26)
        count = s["readers"]
        readers = "читателей не найдено" if not count else "читает %d %s" % (count, plural(count, "функция", "функции", "функций"))
        info = ["u%d · %s" % (s["width"], readers)]
        if s["note"]:
            info.append(s["note"])
        fields.append(dict(spans=spans, letters=letter * width, info=info))
    return fields


def describe_spans(item):
    return ", ".join("b%d[%d..%d]" % (b, lo, hi) if lo != hi else "b%d[%d]" % (b, lo) for b, lo, hi in item["spans"])


# ------------------------------------------------------------------ блоки страницы

def node_name(key, legend):
    return next((item["name"] for item in legend["узлы"] if item["key"] == key), key or "неизвестно")


def node_badge(key, legend):
    if any(item["key"] == key for item in legend["узлы"]):
        return '<span class="label label-primary color-%s">%s</span>' % (key, esc(node_name(key, legend)))
    return '<span class="label label-default">%s</span>' % esc(key or "неизвестно")


def donor_badges(frame, legend):
    names = {d["key"]: d["name"] for d in legend["доноры"]}
    keys = [k.strip() for k in frame["meta"].get("доноры", "").split(",") if k.strip()]
    return "".join('<span class="label label-info">%s</span>' % esc(names.get(k, k)) for k in keys)


def status_class(value):
    try:
        value = int(value)
    except (TypeError, ValueError):
        return ""
    return "text-danger" if value < 30 else "text-warning" if value < 60 else "text-success"


def table_html(name, rows, caption=True):
    if not rows:
        return ""
    head, body = rows[0], rows[1:]
    return ('<div class="description"><table class="table table-condensed" style="width: auto;">%s<thead><tr>%s</tr></thead>'
            '<tbody>%s</tbody></table></div>' % (
                "<caption>%s</caption>" % esc(name) if caption and name else "",
                "".join("<th>%s</th>" % inline(c) for c in head),
                "".join("<tr>%s</tr>" % "".join("<td>%s</td>" % inline(c) for c in row) for row in body)))


def mechanics_html(rx, tx):
    """Подробности из прошивки: через сколько кадр считается пропавшим и какие его биты приборка копирует в какие поля
    (битовая карта). Имена процедур прошивки и адреса в образе сюда не попадают — читателю нужна логика."""
    out = []
    if rx:
        out.append("<p>Индекс в таблице приёма <code>%02X</code>, длина %d, таймаут %d тиков по 50 мс (≈%.0f с): когда кадр перестаёт "
                   "приходить, приборка через это время считает его пропавшим.%s</p>" % (
                       rx["idx"], rx["dlc"], rx["timeout_ticks"], rx["timeout_ticks"] / 20.0,
                       (" Этот же слот принимают ещё: %s." % ", ".join(rx["also_ids"])) if rx.get("also_ids") else ""))
        if rx["signals"]:
            out.append('<table class="table table-condensed table-bordered"><caption>Битовая карта: какие биты кадра приборка копирует в какое поле памяти</caption>'
                       '<thead><tr><th>Шир.</th><th>Биты кадра</th><th>Примечание</th></tr></thead><tbody>%s</tbody></table>' % "".join(
                           "<tr><td>u%d</td><td><code>%s</code></td><td>%s</td></tr>" % (
                               s["width"], esc(describe_spans(s)), inline(s["note"]))
                           for s in rx["signals"]))
    if tx:
        n = tx["writers"]
        out.append("<p>Индекс в таблице передачи %s, длина %d; кадр собирают %d %s прошивки.</p>" % (
                       ", ".join(str(i) for i in tx["idx"]), tx["dlc"], n, plural(n, "процедура", "процедуры", "процедур")))
    if not out:
        return ""
    return '<details><summary>Подробности из прошивки</summary>%s</details>' % "".join(out)


def frame_html(frame, rx, tx, legend, bus="MM-CAN", anchor=""):
    meta = frame["meta"]
    receiving = rx is not None
    source = meta.get("источник", "") if receiving else "ipc"
    dest = meta.get("получатель", "") if receiving else meta.get("получатель", "")
    title = meta.get("назначение", "Не расшифровано")
    dlc = int(meta.get("длина", rx["dlc"] if rx else tx["dlc"]))
    data = parse_hex(meta.get("данные", ""))
    fields = []
    for cells in frame["blocks"].get("биты", []):
        fields.append(dict(spans=parse_spec(cells["spec"]), letters=cells["letters"], info=cells["info"]))
    if not fields and rx and rx["signals"]:
        fields = auto_fields(rx)
    fields.sort(key=lambda f: min(positions(f)))        # слева направо: так раскладывается лесенка подписей

    parts = ['<div class="message" id="%s%s">' % (anchor, meta["id"])]
    parts.append('<div class="network">Шина: %s · приборка %s</div>' % (bus, "принимает" if receiving else "передаёт"))
    parts.append('<div class="source">Источник: %s %s</div>' % (node_badge(source, legend), donor_badges(frame, legend)))
    parts.append('<div class="dest">Получатель: %s</div>' % node_badge(dest, legend))
    parts.append('<div class="description"><p>%s</p>%s</div>' % (
        inline(title), '\n<p><span class="label label-danger">ISO 15765-2</span></p>' if meta.get("iso-tp") == "да" else ""))
    parts.append(paragraphs(frame["blocks"].get("описание", [])))
    parts.append('<div class="id">%s</div>' % meta["id"])
    if meta.get("схема") != "нет":
        parts.append(diagram(dlc, data, fields))
    for t in frame["tables"]:
        parts.append(table_html(t["name"], t["rows"]))
    if frame["blocks"].get("структура"):
        parts.append(table_html("Структура сообщения", frame["blocks"]["структура"]))
    parts.append(paragraphs(frame["blocks"].get("после", [])))
    if frame["blocks"].get("прошивка"):
        parts.append('<div class="description firmware">%s</div>' % paragraphs(frame["blocks"]["прошивка"]))
    parts.append(mechanics_html(rx, tx))
    parts.append("</div>")
    entry = dict(id=meta["id"], dlc=dlc, data=meta.get("данные", ""), period=meta.get("период", ""),
                 status=meta.get("статус", "0"), title=title, source=source, donors=donor_badges(frame, legend))
    return "".join(parts), entry


def index_html(entries, anchor=""):
    """Индекс ID: по 16 в строке, строки — только те, где есть описанные кадры; описанные раскрашены по источнику."""
    known = {int(e["id"], 16): e for e in entries}
    rows = []
    for base in sorted({n // 16 for n in known}):
        cells = []
        for n in range(base * 16, base * 16 + 16):
            if n in known:
                cells.append('<td class="color-%s"><a href="#%s%03X">%03X</a></td>' % (known[n]["source"], anchor, n, n))
            else:
                cells.append("<td>%03X</td>" % n)
        rows.append("<tr>%s</tr>" % "".join(cells))
    return '<table class="table table-hover table-condensed" id="index%s"><caption>Индекс ID</caption><tbody>%s</tbody></table>' % (
        "-" + anchor.rstrip("-") if anchor else "", "".join(rows))


def toc_html(entries, legend, anchor=""):
    rows = []
    for e in sorted(entries, key=lambda e: int(e["id"], 16)):
        rows.append('<tr><td><a href="#%s%s">%s</a></td><td>%s</td><td>%s</td><td>%s</td><td>%s %s</td><td>%s</td><td class="%s">%s%%</td></tr>' % (
            anchor, e["id"], e["id"], e["dlc"], esc(e["data"]), esc(e["period"]),
            node_badge(e["source"], legend), e["donors"], inline(e["title"]), status_class(e["status"]), esc(e["status"])))
    return ('<table class="table table-hover" id="toc%s"><caption>Оглавление</caption><thead><tr><th>ID</th><th>Длина</th><th>Данные</th>'
            '<th>Период</th><th>Источник</th><th>Назначение</th><th>Статус</th></tr></thead><tbody>%s</tbody></table>' % (
                "-" + anchor.rstrip("-") if anchor else "", "".join(rows)))


def legend_html(legend, nodes_key="узлы", title="Легенда"):
    nodes = "".join('<span class="color-%s">%s</span>' % (n["key"], esc(n["name"])) for n in legend[nodes_key])
    donors = "".join('<li><span class="label label-info">%s</span> — %s</li>' % (
        esc(d["name"]), esc(d["note"])) for d in legend["доноры"])
    return ('<div class="well" id="legend%s"><h3>%s</h3><h4>Откуда данных</h4><ul>%s</ul><h4>Узлы шины</h4><p>%s</p>'
            '<h4>Как читать</h4><p>Биты в схемах идут слева направо от старшего к младшему внутри каждого байта, байты разделены '
            'пробелом; в тексте биты записываются как <code>b3[4..7]</code> — биты 4…7 байта 3, где бит 0 младший, то есть ровно '
            'то, что уходит в кадр. Буквами показаны поля, под ними на пунктирной линии — подпись. Слово «предположительно» '
            'означает, что смысл поля — чтение кода потребителей, не проверенное на приборе. «Сверено» — подтверждено логом '
            'шины или кодом прошивки. Проценты в оглавлении — доля понятого, на глаз автора описания.</p></div>' % (
                "-car" if nodes_key == "узлы-авто" else "", title, donors, nodes))


CSS = """
.message { padding-bottom: 20px; margin-bottom: 80px; }
.message .id { float: left; margin: 0 10px; font-family: monospace; font-size: 150%; }
.message .bits { float: left; position: relative; font-family: monospace; }
.message .bits .info { position: absolute; left: 4px; border-left: 1px dotted #000; border-bottom: 1px dotted #000; padding-left: 3px; white-space: nowrap; }
.message .bits .info code { background: none; color: inherit; font-size: inherit; padding: 0; }
.message .bits:hover { font-weight: bold; }
.message .bits:hover .info { border-left-style: solid; border-bottom-style: solid; }
.well span[class*="color-"] { padding: 2px 7px; margin: 0 4px 4px 0; display: inline-block; }
#index a { color: inherit; text-decoration: none; }
#index a:hover { text-decoration: underline; }
.chapter { margin-bottom: 60px; }
.chapter pre, .description pre { font-size: 12px; overflow-x: auto; }
details { margin-top: 10px; }
details summary { cursor: pointer; color: #337ab7; }
details[open] summary { margin-bottom: 10px; }
"""


def css(legend):
    offsets = "".join(".offset-%d { padding-top: %dpx; }\n" % (n, n * LINE) for n in range(0, 60))
    colors = "".join(".color-%s { background: %s; color: %s; }\n" % (n["key"], n["color"], n["text"])
                     for n in legend["узлы"] + legend["узлы-авто"])
    return CSS + offsets + colors


def load_bus(folder):
    """Механика одной шины: mechanics.json (таблицы приёма и передачи прошивки) и описания кадров <ID>.txt."""
    with open(os.path.join(folder, "mechanics.json"), encoding="utf-8") as f:
        mechanics = json.load(f)
    described = {}
    for name in sorted(os.listdir(folder)):
        if name.endswith(".txt"):
            frame = parse_frame(os.path.join(folder, name))
            described[frame["meta"]["id"]] = frame
    mechanics["described"] = described
    return mechanics


def main():
    src = sys.argv[1] if len(sys.argv) > 1 else "src"
    out_path = sys.argv[2] if len(sys.argv) > 2 else "index.html"
    legend = parse_legend(os.path.join(src, "legend.txt"))
    mechanics = load_bus(os.path.join(src, "mmcan"))
    rx, tx = mechanics["rx"], mechanics["tx"]

    entries, blocks = [], []
    for fid in sorted(set(rx) | set(tx) | set(mechanics["described"]), key=lambda x: int(x, 16)):
        frame = mechanics["described"].get(fid) or dict(meta={"id": fid}, blocks={}, tables=[])
        block, entry = frame_html(frame, rx.get(fid), tx.get(fid), legend)
        blocks.append(block)
        entries.append(entry)
    # Шина автомобиля: та же механика (таблицы приёма и передачи прошивки, битовая карта) и свои описания кадров
    car = load_bus(os.path.join(src, "mscan")) if os.path.isdir(os.path.join(src, "mscan")) else dict(rx={}, tx={}, described={})
    car_legend = dict(legend, узлы=legend["узлы-авто"] or legend["узлы"])
    car_entries, car_blocks = [], []
    for fid in sorted(set(car["rx"]) | set(car["tx"]) | set(car["described"]), key=lambda x: int(x, 16)):
        frame = car["described"].get(fid) or dict(meta={"id": fid}, blocks={}, tables=[])
        block, entry = frame_html(frame, car["rx"].get(fid), car["tx"].get(fid), car_legend, bus="MS-CAN", anchor="ms-")
        car_blocks.append(block)
        car_entries.append(entry)

    all_files = sorted(f for f in os.listdir(os.path.join(src, "chapters")) if re.match(r"\d\d-.*\.md$", f))
    # Пошаговый протокол лежит среди глав, но показывается своей вкладкой: название — без номера главы
    steps_file = [f for f in all_files if f[:2] == STEPS_CHAPTER]
    chapter_files = [f for f in all_files if f[:2] != STEPS_CHAPTER]
    CHAPTERS.update(f[:2] for f in chapter_files)
    chapters = []
    for name in chapter_files:
        body, title = markdown(open(os.path.join(src, "chapters", name), encoding="utf-8").read())
        shown = title if title and title.startswith(name[:2]) else "%s. %s" % (name[:2], title or name)
        chapters.append('<div class="chapter" id="chapter-%s"><div class="page-header"><h2>%s</h2></div>%s</div>' % (
            name[:2], esc(shown), body))
    steps = ""
    if steps_file:
        body, title = markdown(open(os.path.join(src, "chapters", steps_file[0]), encoding="utf-8").read())
        title = re.sub(r"^%s\.\s*" % STEPS_CHAPTER, "", title or "")
        steps = '<div class="page-header"><h2>%s</h2></div>%s' % (esc(title), body)

    def optional(name, heading=True):
        path = os.path.join(src, name)
        if not os.path.exists(path):
            return ""
        body, title = markdown(open(path, encoding="utf-8").read())
        return ('<div class="page-header"><h2>%s</h2></div>' % esc(title) if heading and title else "") + body

    page = """<!DOCTYPE html>
<html lang="ru">
<head>
<meta charset="utf-8">
<meta http-equiv="X-UA-Compatible" content="IE=edge">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>CAN приборки Ford Mondeo IV Convers+</title>
<link rel="stylesheet" href="%(bootstrap)s/css/bootstrap.min.css">
<script src="https://ajax.googleapis.com/ajax/libs/jquery/2.1.4/jquery.min.js"></script>
<script src="%(bootstrap)s/js/bootstrap.min.js"></script>
<style>
%(css)s
</style>
</head>
<body>
<div class="container">
<div class="jumbotron">
<h1>CAN приборки Ford Mondeo Convers+</h1>
<p>Протокол приборной панели Convers+ (motral 1122, дорестайлинг) Ford Mondeo IV: по штатной прошивке, логам шин 2018 года и работам над CAN-адаптером.</p>
<a href="%(github)s" class="btn btn-primary">Исходники на GitHub, дополнить</a>
</div>
%(intro)s
<ul class="nav nav-tabs">
<li class="active"><a href="#mmcan" data-toggle="tab">Мультимедиа шина (MM-CAN)</a></li>
<li><a href="#carbus" data-toggle="tab">Шина авто (MS-CAN, HS-CAN)</a></li>
<li><a href="#steps" data-toggle="tab">Логика общения приборки с медиа (MM-CAN)</a></li>
</ul>
<div class="tab-content">
<div class="tab-pane active" id="mmcan">
%(legend)s
<div class="well well-sm"><b>Содержание:</b> <a href="#index">индекс ID</a> · <a href="#toc">оглавление</a> · главы:
<a href="#chapters">все</a>%(chapter_links)s</div>
%(index)s
%(toc)s
%(frames)s
<div class="page-header" id="chapters"><h2>Главы</h2></div>
%(chapters)s
</div>
<div class="tab-pane" id="carbus">
%(second)s
%(car_legend)s
<div class="well well-sm"><b>Содержание:</b> <a href="#index-ms">индекс ID</a> · <a href="#toc-ms">оглавление</a></div>
%(car_index)s
%(car_toc)s
%(car_frames)s
</div>
<div class="tab-pane" id="steps">
%(steps)s
</div>
</div>
<footer><p class="text-muted">Оформление — по образцу <a href="https://autowp.github.io/" target="_blank" rel="noopener">autowp.github.io</a> (PSA CAN).</p></footer>
</div>
<script>
// Якорь может стоять в неоткрытой вкладке (ссылка из другой вкладки, закладка, обновление страницы):
// открыть его вкладку и прокрутить к нему; в открытой вкладке браузер прокручивает сам
function showTabOf(hash) {
    if (!/^#[\\w-]+$/.test(hash || "")) return;
    var target = document.getElementById(hash.slice(1));
    if (!target) return;
    var pane = $(target).closest(".tab-pane")[0];
    if (pane && pane.classList.contains("active")) return;
    if (pane) $('[href="#' + pane.id + '"]').tab("show");
    target.scrollIntoView();
}
$(window).on("load hashchange", function () { showTabOf(location.hash); });
$(document).on("click", "a[href^='#']", function () { showTabOf(this.getAttribute("href")); });
</script>
</body>
</html>
""" % dict(bootstrap=BOOTSTRAP, css=css(legend), github=GITHUB,            legend=legend_html(legend), chapter_links="".join(' · <a href="#chapter-%s">%s</a>' % (n[:2], n[:2]) for n in chapter_files),
           index=index_html(entries), toc=toc_html(entries, legend), frames="".join(blocks), chapters="".join(chapters), steps=steps,
           second=optional("second-tab.md"), intro=optional("intro.md", heading=False),
           car_legend=legend_html(car_legend, "узлы-авто", "Легенда шины автомобиля"), car_index=index_html(car_entries, "ms-"),
           car_toc=toc_html(car_entries, car_legend, "ms-"), car_frames="".join(car_blocks))
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(page)
    print("written %s: MM-CAN %d кадров (%d с описанием), MS-CAN %d кадров (%d с описанием), %d глав, вкладка шагов %s" % (
        out_path, len(entries), len(mechanics["described"]), len(car_entries), len(car["described"]), len(chapters),
        "есть" if steps else "НЕТ (нет файла %s-*.md)" % STEPS_CHAPTER))


if __name__ == "__main__":
    main()
