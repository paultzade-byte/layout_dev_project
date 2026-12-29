"""Нові скіни (макети V1–V5): блок штрафу над дошкою, підпис дошки і рядок стану внизу.

Блок: «ШТРАФ», велика цифра, плашка «−20.2%» до стартової розкладки режиму, пояснення «менше — краще».
Рядок стану (status_var) переїжджає під нижній ряд кнопок, дрібним моноширинним шрифтом.
Підпис дошки: ліворуч — режим і файл, праворуч — легенда (мапа, рамка = заморожена клавіша).
«Ностальгія» нічого з цього не має — там «Штраф: …» у рядку над дошкою, як було."""

import re
import tkinter as tk
from config.main_config import GEOMETRY_TITLES
from uiux.app_parts.consts import HEAT_TITLES, SCORE_SCALE
from uiux.theme import ACCENT, ACCENT_TEXT, BG, DISPLAY_FONT, FONT, MONO_FONT, PANEL, TEXT, TEXT_DIM, px

# «Штраф: 172.20» (make_score_display) і «… ітерація N, штраф 172.20» (пошук)
SCORE_RE = re.compile(r"штраф:?\s+(-?\d+(?:\.\d+)?)", re.IGNORECASE)


class ScoreMixin:
    """Блок штрафу, підпис дошки, рядок стану (лише нові скіни)."""

    def _build_score_block(self, parent):
        """parent — status_row; ліворуч блок штрафу, праворуч уже стоять «Частота» / «Незручність»."""
        block = tk.Frame(parent, bg=BG)
        block.pack(side="left", fill="x", expand=True)
        tk.Label(block, text="ШТРАФ", bg=BG, fg=TEXT, font=(FONT, 9, "bold"), anchor="w").pack(anchor="w")
        line = tk.Frame(block, bg=BG)
        line.pack(anchor="w")
        self.score_number = tk.Label(line, text="—", bg=BG, fg=TEXT, font=(DISPLAY_FONT, 30, "bold"))
        self.score_number.pack(side="left")
        self.score_delta = tk.Label(line, text="", bg=ACCENT, fg=ACCENT_TEXT, font=(MONO_FONT, 10, "bold"),
                                    padx=px(6), pady=px(1))
        self.score_caption = tk.Label(block, text="", bg=BG, fg=TEXT_DIM, font=(FONT, 9), anchor="w")
        self.score_caption.pack(anchor="w")
        self._score_base = {}        # (engine, режим, рука) -> штраф стартової розкладки
        self.status_var.trace_add("write", lambda *a: self._sync_status())

    def _build_board_caption(self):
        """Рядок над клавішами всередині дошки: режим · файл ліворуч, легенда праворуч."""
        self.board_caption = tk.Frame(self.board_area, bg=PANEL)
        self.board_caption.pack(fill="x", padx=px(16), pady=(px(10), 0), before=self.board)
        self.board_title = tk.Label(self.board_caption, text="", bg=PANEL, fg=TEXT, font=(DISPLAY_FONT, 10, "bold"))
        self.board_title.pack(side="left")
        self.board_legend = tk.Label(self.board_caption, text="", bg=PANEL, fg=TEXT_DIM, font=(MONO_FONT, 9))
        self.board_legend.pack(side="right")

    def _build_status_line(self):
        """Рядок стану — під нижнім рядом кнопок."""
        self.status_line = tk.Label(self.root, text="", bg=BG, fg=TEXT_DIM, font=(MONO_FONT, 9), anchor="w")
        self.status_line.pack(fill="x", padx=px(22), pady=(0, px(10)))

    # ------------------------------------------------------------------
    def _base_score(self):
        """Штраф стартової розкладки режиму тими самими вагами (None — не порахувати, напр. однією рукою)."""
        engine = getattr(self, "engine", None)
        if engine is None:
            return None
        key = (id(engine), self.geometry_name, self.hand_off)
        if key not in self._score_base:
            try:
                engine.update_layout(self._fit_layout(self.default_layout(self.geometry_name, self.hand_off)).keys)
                self._score_base[key] = engine.score().total_penalty / SCORE_SCALE
            except Exception:   # noqa: BLE001 — лише плашка «−N%» не з'явиться
                self._score_base[key] = None
            finally:
                engine.update_layout(self.layout.keys)
        return self._score_base[key]

    def _sync_status(self):
        """status_var змінився: велика цифра (якщо в тексті є штраф) і рядок стану."""
        text = self.status_var.get()
        match = SCORE_RE.search(text)
        line = text
        if match and self.current_tab == "Редактор":
            score = float(match.group(1))
            self.score_number.config(text=f"{score:.2f}")
            base = self._base_score()
            title = GEOMETRY_TITLES.get(self.geometry_name, self.geometry_name)
            if base:
                change = (score - base) / base * 100
                if abs(change) >= 0.05:   # та сама розкладка — плашки нема (не «−0.0%»)
                    self.score_delta.config(text=f"{'−' if change < 0 else '+'}{abs(change):.1f}%")
                    if not self.score_delta.winfo_manager():
                        self.score_delta.pack(side="left", padx=(px(10), 0))
                else:
                    self.score_delta.pack_forget()
                self.score_caption.config(text=f"менше — краще; база — стартова розкладка ({title})")
                if text.startswith("Штраф:"):
                    word = "менше" if change < 0 else "більше"
                    line = (f"Штраф {score:.2f} — на {abs(change):.1f}% {word} за стартову розкладку ({title})."
                            if abs(change) >= 0.05 else f"Штраф {score:.2f} — як у стартової розкладки ({title}).")
            else:
                self.score_delta.pack_forget()
                self.score_caption.config(text="менше — краще")
        self.status_line.config(text=line)
        self._sync_board_caption()

    def _sync_board_caption(self):
        if not hasattr(self, "board_title"):
            return
        title = GEOMETRY_TITLES.get(self.geometry_name, self.geometry_name)
        source = self.current_file.stem if self.current_file else self.ready_layout_name() or "розкладка за замовчуванням"
        self.board_title.config(text=f"{title} · {source}")
        # коротко: назва мапи і так підсвічена на кнопці, а довгий підпис наїжджав на назву дошки
        legend = "рамка — заморожена (ПКМ)"
        kind = getattr(self, "heat_shown", None)
        if kind:
            legend = f"{HEAT_TITLES[kind]} · " + legend
        self.board_legend.config(text=legend)
