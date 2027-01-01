"""Вигляд тренажера: розмір тексту й схеми під екран, висота рамки тексту, малювання рядка і клавіш."""

import random
from config import settings
from core import trainer
from uiux import finger_marks, keycap, render
from uiux.render import key_cells
from uiux.theme import (
    ACCENT, ACCENT_TEXT, FILL_TEXT, FINGER_COLORS, FONT, KEY_STYLE, KEY_TEXT, PANEL, SLOT, TEXT, TEXT_DIM, ink_on, px,
    ui_scale,
)
from uiux.trainer_parts.consts import (
    BOARD_SCALES, GENERATED_MODES, MAX_RESERVE_CHUNKS, MIN_TEXT_PX, MODES, PROBE_LINES, RESERVE_SAMPLES,
    TEXT_PAD_X, TEXT_PAD_Y, TEXT_SIZES, TEXT_SPACING, _finger,
)
from uiux.widgets import board_height_room, board_width_room, keep_on_screen, place_over, screen_room


class ViewMixin:
    """Текст і схема клавіатури: розміри (Текст / Схема − +), рамка під найдовший рядок, фарбування."""

    def _draw_board(self):
        """Схема клавіатури в масштабі self.board_scale (і після «Схема − +»)."""
        # s — пікселі (з масштабом екрана), шрифти — у пунктах, їх масштабує сам Tk
        b, s, fs = self.board, self.board_scale * ui_scale(), self.board_scale
        b.delete("all")
        per_row, _ = render.layer_arrangement(self.geometry, self.geometry_name, s,
                                              board_width_room(self.win), board_height_room(self.win))
        cells = key_cells(self.geometry, self.geometry_name, per_row=per_row)
        heights = {pos["id"]: render.cell_height(pos, self.geometry) for pos, _, _, _ in cells}
        width = max(x + cw for _, x, _, cw in cells) * s
        height = max(y + heights[pos["id"]] for pos, _, y, _ in cells) * s
        b.config(width=width + 4, height=height + 4)
        self.marks = finger_marks.marks(self.geometry)      # сила пальців кольором, як на дошці
        self.board_keys = {}
        self.board_boxes = {}      # pid -> (x0, y0, x1, y1, [написи]) — ковпачки скіна (uiux/keycap.py)
        ink = FILL_TEXT if KEY_STYLE == "fill" else KEY_TEXT
        big, small = max(8, round(17 * fs)), max(6, round(11 * fs))
        for pos, x, y, cw in cells:
            ch = self.chars.get(pos["id"], "")
            # «Г» (ISO Enter) на схемі — прямокутником-колоною на всю висоту (без вирізу, не налазить на BKSL)
            notch = render.cell_notch(pos, self.geometry)
            left = notch[0] if notch else 0
            x0, y0 = (x + left) * s + 2, y * s + 2
            x1, y1 = x0 + (cw - left) * s, y0 + heights[pos["id"]] * s
            rect = b.create_rectangle(x0, y0, x1, y1, outline="", width=0)
            label = ch if len(ch) == 1 else ""
            texts = [b.create_text((x0 + x1) / 2, (y0 + y1) / 2, text=label, fill=ink, font=(FONT, big, "bold"))]
            alt = self.altgr.get(ch, "")
            if alt:
                texts.append(b.create_text(x1 - px(small), y0 + px(small + 1), text=alt, fill=ink,
                                           font=(FONT, small)))
            lift = keycap.lift(self.marks.get(pos["id"], finger_marks.PLAIN)) * s
            holds = {pid: layer for layer, pid in (self.geometry.get("layer_keys") or {}).items()}
            if pos["id"] in holds:   # однією рукою: клавіша, що тримає шар — видна завжди, з назвою
                name = "␣" if pos.get("types_space") else render.MOD_LABELS.get(
                    self.geometry_name, {}).get(pos.get("default", ""), pos.get("default", ""))
                b.itemconfigure(texts[0], text=name, font=(FONT, small, "bold"))
                texts.append(b.create_text(x0 + px(4), y0 + px(small // 2 + 3), text=f"шар {holds[pos['id']] + 1}",
                                           fill=ink, font=(FONT, max(6, small - 2), "bold"), anchor="w"))
            if pos.get("homing"):  # риска під вказівний (F/J), як на справжній клавіатурі
                hw, hh = render.HOMING_W * s / 2, max(2, render.HOMING_H * s)
                hb = render.HOMING_BOTTOM * s + lift
                b.create_rectangle((x0 + x1) / 2 - hw, y1 - hb - hh, (x0 + x1) / 2 + hw, y1 - hb,
                                   fill=ink, outline="", width=0)
            self.board_keys[pos["id"]] = (rect, ch, pos.get("finger", ""))
            self.board_boxes[pos["id"]] = (x0, y0, x1, y1, texts)
        # ширина тексту — як схема (але не вужча за MIN_TEXT_PX)
        self.text_px = max(width, px(MIN_TEXT_PX))

    def _resize(self, what, step):
        # від фактичного розміру: якщо його вже зменшено під екран, «−» одразу дає менше
        sizes, attr = (TEXT_SIZES, "text_size") if what == "text" else (BOARD_SCALES, "board_scale")
        before = getattr(self, attr)
        i = max(0, min(len(sizes) - 1, sizes.index(before) + step))
        want_before = (self.board_want, self.text_want)
        if what == "text":
            self.text_want = sizes[i]
        else:
            self.board_want = sizes[i]
        self._fit_ctx = None
        self._fit_text()
        if step > 0 and getattr(self, attr) <= before:
            # більше не влазить на екран — лишаємо як було, у settings не пишемо
            self.board_want, self.text_want = want_before
            self._fit_ctx = None
            self._fit_text()
            self.toasts.show("Більше не влазить на екран")
        elif what == "text":
            settings.save(trainer_text_size=self.text_want)
        else:
            settings.save(trainer_board_scale=self.board_want)
        self._render()

    def _too_big(self) -> bool:
        """Вікно з поточними розмірами не влазить в екран (висота — без заголовка й панелі задач)."""
        self.win.update_idletasks()
        return (self.win.winfo_reqheight() > screen_room(self.win)
                or self.win.winfo_reqwidth() > self.win.winfo_screenwidth())

    def _set_sizes(self, board: float, text: int) -> None:
        if board != self.board_scale:
            self.board_scale = board
            self._draw_board()
            self._paint_board()
        self.text_size = text
        self._size_text()

    def _fit_text(self):
        """Розміри тексту й схеми — бажані, а якщо вікно з ними не влазить в екран (Dactyl на
        ноутбуці з масштабом 200%, «Класика» з найдовшою цитатою), — менші: по кроку то схема, то
        текст, без запису в settings. Підбираємо заново лише коли змінився режим / вигляд / рівень
        (інакше — з уже підібраних, щоб не перемальовувати схему на кожен рядок)."""
        ctx = (self.mode, self.caps.get(), self.punct.get(), self.own_file if self.mode == "own" else None,
               self.words if self.mode == "words" else None, self.level, self.board_want, self.text_want)
        if ctx != self._fit_ctx:
            self._fit_ctx = ctx
            self._set_sizes(self.board_want, self.text_want)
        else:
            self._size_text()
        shrink_board = True
        while self._too_big():
            bi, ti = BOARD_SCALES.index(self.board_scale), TEXT_SIZES.index(self.text_size)
            if (shrink_board or ti == 0) and bi > 0:
                self._set_sizes(BOARD_SCALES[bi - 1], self.text_size)
            elif ti > 0:
                self._set_sizes(self.board_scale, TEXT_SIZES[ti - 1])
            else:
                break                               # менше нікуди — хай буде як є
            shrink_board = not shrink_board
        if self.win.winfo_ismapped():
            keep_on_screen(self.win)                # виросло на місці — не вилазити за край

    def _size_text(self):
        """Шрифт, ширина (як схема) і висота тексту — без прокрутки. Висота — під найдовший
        текст режиму (усі цитати, усі уривки свого тексту; у «Словах» — найдовший рядок,
        відколи відкрито вікно), щоб схема під текстом не стрибала від рядка до рядка. І не лише
        поточного режиму — найбільша серед усіх режимів, щоб вікно не міняло висоту (і не скакало)
        при перемиканні «Слова» ↔ «Класика» ↔ «Свій текст»."""
        font = (FONT, self.text_size)
        # спершу шрифт віджету: поки (FONT, size) ніким не вживаний, Tk шукає його заново на
        # кожен «font measure» — і 199 цитат на новому розмірі міряються ~20 с замість мілісекунд
        self.text.config(font=font)
        lines = max(2, self._count_lines(self.session.text),
                    *(self._reserved_lines(m) for m in self._height_modes()))
        self._sticky_lines[self._layout_key()] = lines
        linespace = int(self.win.tk.call("font", "metrics", font, "-linespace"))
        height = 2 * px(TEXT_PAD_Y) + lines * linespace + (lines - 1) * px(TEXT_SPACING) + px(4)
        self.text_box.config(width=self.text_px, height=height)
        self.text_lines = lines

    def _count_lines(self, text: str) -> int:
        """Скільки рядків займе text (перенос по словах) за поточного шрифту й ширини."""
        # міряємо командами Tk, не tkfont.Font: такі об'єкти, зібрані після закриття вікна,
        # валять процес (див. uiux/widgets.py)
        font = (FONT, self.text_size)
        cache = self._measured.setdefault(self.text_size, {})   # слова повторюються — міряємо раз

        def measure(t):
            if t not in cache:
                cache[t] = int(self.win.tk.call("font", "measure", font, t))
            return cache[t]
        width_px = self.text_px - 2 * px(TEXT_PAD_X) - px(4)          # 4 — запас на внутрішні відступи Tk
        lines, cur = 1, 0
        for word in text.split(" "):
            if cur and cur + measure(word) > width_px:
                lines, cur = lines + 1, 0
            cur += measure(word + " ")
        return lines

    def _layout_key(self, mode=None):
        mode = mode or self.mode
        own = self.own_file if mode == "own" else None
        words = self.words if mode == "words" else None
        drill = tuple(self.drill) if mode == "letters" else None
        return (mode, self.text_size, self.text_px, self.caps.get(), self.punct.get(), own, words, drill)

    def _height_modes(self) -> list[str]:
        """Режими, між якими можна перемкнутися, — висота тексту спільна для всіх них."""
        return [m for m, *_ in MODES if (m != "own" or self.own_chunks) and (m != "letters" or self.drill)]

    def _reserved_lines(self, mode=None) -> int:
        """Найбільша висота (у рядках) серед текстів режиму mode (типово — поточного);
        рахується раз на вигляд."""
        mode = mode or self.mode
        key = self._layout_key(mode)
        if key not in self._sticky_lines:
            if mode == "quotes":
                texts = [trainer.quote_text(q, self.caps.get(), self.punct.get()) for q in self.quotes
                         if not trainer.missing_letters(q, self.order)]
            elif mode == "own" and self.own_chunks:
                texts = self.own_chunks[:MAX_RESERVE_CHUNKS]
            else:
                texts = []
            self._sticky_lines[key] = max((self._count_lines(t) for t in texts), default=0)
        if mode in GENERATED_MODES:
            # рядки різної довжини (2 чи 3 рядки на екрані): висоту беремо за найдовшим з пробних
            # рядків цього рівня (окремий rng — вправи не міняються), щоб вікно не стрибало
            # від рядка до рядка (раніше — лише в «Словах», «Поєднання» росли з 2 до 3 рядків)
            sample_key = (key, self.level)
            if sample_key not in self._sample_lines:
                self._sample_lines[sample_key] = max(
                    (self._count_lines(t) for t in self._probe_lines(mode)), default=0)
            return max(self._sticky_lines[key], self._sample_lines[sample_key])
        return self._sticky_lines[key]

    def _probe_lines(self, mode=None) -> list[str]:
        """Пробні рядки режиму mode (типово — поточного) і рівня (як у _new_line, але з окремим rng)."""
        mode = mode or self.mode
        allowed = trainer.letters_at(self.order, self.level)
        focus = allowed[-1] if self.level > 0 else None
        probe = trainer.WordSource(self.source.words, self.source.bigrams, random.Random(self.level))
        if mode == "letters" and self.drill:
            return [probe.letter_drill_line(self.drill, self.order) for _ in range(PROBE_LINES)]
        if mode == "ngrams":
            targets = trainer.hard_targets(self.hard_ngrams, allowed)
        elif mode == "rolls":
            targets = trainer.roll_targets(self.source.bigrams, self.fingers, allowed)
        else:
            targets = []
        if targets:
            return [probe.ngram_line(targets, allowed) for _ in range(PROBE_LINES)]
        if mode == "alternation" and len({self.fingers[c][0] for c in allowed if c in self.fingers}) > 1:
            return [probe.alternation_line(allowed, self.fingers, focus) for _ in range(PROBE_LINES)]
        if mode == "words":
            n = self.words
            # один довгий пробний рядок, нарізаний по n слів (вибір слів — один раз, швидко)
            many = probe.line(allowed, focus, words=n * RESERVE_SAMPLES, punct=self.punct.get()).split(" ")
            return [" ".join(many[i:i + n]) for i in range(0, len(many), n)]
        return [probe.line(allowed, focus) for _ in range(PROBE_LINES)]   # запасний рядок режиму

    def _text_tip(self):
        if self.mode == "quotes" and self.quote and trainer.quote_source(self.quote):
            return trainer.quote_source(self.quote)
        if self.mode == "own" and self.own_chunks:
            return f"{self._own_name()} — уривок {self.own_idx + 1} з {len(self.own_chunks)}"
        return ("Друкуй підсвічену літеру. Помилка — літера червоніє, курсор чекає "
                "правильну. Рядок закінчився — одразу наступний.")

    def _next_holder(self, nxt: str):
        """Клавіша, що тримає шар наступної літери (однією рукою), або None."""
        layer = self.char_layer.get(nxt.lower()) if nxt else None
        return self.layer_holder.get(layer) if layer else None

    def _ink(self, pid, color: str, face: str, seen: float):
        """Написи клавіші pid: кольором color, затінені до face; AltGr-символ — за своєю видимістю."""
        for i, t in enumerate(self.board_boxes[pid][4]):
            if i and self.fade_mode == "letters" and face != ACCENT:
                seen = self.fade_visibility(self.altgr.get(self.board_keys[pid][1], ""))
            self.board.itemconfigure(t, fill=keycap.fade(color, seen, face))

    def _paint_holder(self, pid, rect, seen: float):
        """Клавіша шару наступної літери: підсвітка блідне разом з літерою, назва клавіші лишається."""
        face = keycap.fade(ACCENT, seen)
        if KEY_STYLE == "fill":
            self.board.itemconfigure(rect, fill=face, outline="", width=0)
        else:
            keycap.draw(self.board, *self.board_boxes[pid][:4], None, tag=f"cap{pid}", face=face)
        ink = ACCENT_TEXT if seen >= 1 else ink_on(face, ACCENT_TEXT, TEXT, KEY_TEXT)
        for t in self.board_boxes[pid][4]:
            self.board.itemconfigure(t, fill=ink)

    def _paint_board(self):
        nxt = self.session.text[self.session.pos] if not self.session.done else ""
        altgr = self.altgr
        holder = self._next_holder(nxt)
        next_seen = self.next_visibility(nxt) if nxt else 1.0
        fading = self.fade_mode != "off"       # затінення стартує з повної клавіатури: і закриті літери видно
        for pid, (rect, ch, finger) in self.board_keys.items():
            if pid == holder:      # літера на шарі: підсвітити й клавішу, що тримає шар
                self._paint_holder(pid, rect, next_seen)
                continue
            if KEY_STYLE != "fill":
                self._paint_cap(pid, ch, finger, nxt, next_seen)
                continue
            if pid in self.layer_holder.values():     # клавіша шару — завжди видна
                self.board.itemconfigure(rect, fill=SLOT, outline="", width=0)
                for t in self.board_boxes[pid][4]:
                    self.board.itemconfigure(t, fill=TEXT)
                continue
            if ch and (ch in trainer.ALPHABET or ch in trainer.WORD_PUNCT):
                on = fading or ch in self.allowed
                mark = self.marks.get(pid, finger_marks.PLAIN)
                known = _finger(finger) in FINGER_COLORS
                base = keycap.face_color(_finger(finger), "fill", mark.step) if on and known else SLOT
                is_next = bool(nxt and nxt != " " and nxt.lower() in trainer.key_outputs(ch, altgr))
                if is_next:
                    base = ACCENT
                seen = next_seen if is_next else self.fade_visibility(ch)
                base = keycap.fade(base, seen)
                self._ink(pid, FILL_TEXT, base, seen)
                if mark.cover is not None:      # клавіша вимкненого пальця: штрих замість заливки
                    self._paint_off(pid, rect, mark, on and not is_next, ch in self.marked and ch != nxt, seen)
                    if on and not is_next:
                        continue
                if ch in self.marked and ch != nxt:
                    self.board.itemconfigure(rect, fill=base, outline=keycap.fade(ACCENT, seen), width=px(2))
                    continue
                self.board.itemconfigure(rect, fill=base, outline="", width=0)
            else:
                self.board.itemconfigure(rect, fill=PANEL, outline="", width=0)

    def _paint_off(self, pid, rect, mark, hatch: bool, focus: bool, seen: float = 1.0):
        """«Ностальгія»: клавіша вимкненого пальця — ковпачок зі штрихом (hatch) або звичайна заливка."""
        x0, y0, x1, y1, _ = self.board_boxes[pid]
        tag = f"cap{pid}"
        if hatch:
            self.board.itemconfigure(rect, fill="", outline="", width=0)
            keycap.draw(self.board, x0, y0, x1, y1, None, tag=tag, mark=mark, outline=ACCENT if focus else None,
                        visibility=seen)
        else:
            self.board.delete(tag)
        if hatch:
            self._ink(pid, keycap.OFF_TEXT, SLOT, seen)

    def _paint_cap(self, pid, ch, finger, nxt, next_seen: float = 1.0):
        """Клавіша схеми в стилі скіна (не fill): ковпачок uiux/keycap.py; наступна літера — ACCENT,
        закрита — SLOT без мітки пальця, фокус — рамка ACCENT; next_seen — видимість підсвітки («Затінення»)."""
        x0, y0, x1, y1, texts = self.board_boxes[pid]
        tag = f"cap{pid}"
        if pid in self.layer_holder.values():     # клавіша шару — завжди видна, нейтральна
            keycap.draw(self.board, x0, y0, x1, y1, None, tag=tag, face=SLOT)
            for t in texts:
                self.board.itemconfigure(t, fill=KEY_TEXT)
            return
        if not ch or not (ch in trainer.ALPHABET or ch in trainer.WORD_PUNCT):
            self.board.delete(tag)
            return
        on = self.fade_mode != "off" or ch in self.allowed
        is_next = bool(nxt and nxt != " " and nxt.lower() in trainer.key_outputs(ch, self.altgr))
        face = ACCENT if is_next else None if on else SLOT
        seen = next_seen if is_next else self.fade_visibility(ch)
        outline = ACCENT if ch in self.marked and ch != nxt else None
        mark = self.marks.get(pid, finger_marks.PLAIN)
        keycap.draw(self.board, x0, y0, x1, y1, _finger(finger) if on else None, tag=tag,
                    face=face, outline=outline, mark=mark, visibility=seen)
        ink = keycap.OFF_TEXT if mark.cover is not None else KEY_TEXT
        color = ACCENT_TEXT if is_next else ink if on else TEXT_DIM
        self._ink(pid, color, keycap.fade(ACCENT, seen) if is_next else SLOT, seen)

    def _render(self):
        s = self.session
        t = self.text
        t.config(state="normal")
        t.delete("1.0", "end")
        t.insert("1.0", s.text)
        for tag in ("done", "wrong", "wrong_space", "cursor", "cursor_wrong"):
            t.tag_remove(tag, "1.0", "end")
        if s.pos:
            t.tag_add("done", "1.0", f"1.{s.pos}")
        for i in s.wrong_at:
            if i < s.pos:
                t.tag_add("wrong_space" if s.text[i] == " " else "wrong", f"1.{i}", f"1.{i + 1}")
        if not s.done:
            t.tag_add("cursor_wrong" if s.pos in s.wrong_at else "cursor", f"1.{s.pos}", f"1.{s.pos + 1}")
            t.see(f"1.{s.pos}")
        t.config(state="disabled")

    def _center(self, root):
        self.win.update_idletasks()
        top = root.winfo_toplevel()
        y = top.winfo_rooty() + max(0, (top.winfo_height() - self.win.winfo_reqheight()) // 3)
        place_over(self.win, top, y=y)
