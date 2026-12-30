"""Matches: how every finished match really ran (VALORANT's own statistics), kept by TrueStretch - summary cards,
an FPS chart of recent matches, what changed things (Optimize Max, stretch size), and the full list."""

import threading

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtWidgets import QHeaderView, QLabel, QTreeWidget, QTreeWidgetItem

from .. import history
from ..language import tr
from ..paths import log
from . import icons
from .base_page import Page
from .fps_chart import FpsChart
from .responsive import ResponsiveGrid
from .theme import palette
from .widgets import BriefLabel, Card, StatCard, button, clear_layout, hbox, label, vbox


class _Bridge(QObject):
    loaded = Signal(object)


class _MatchTree(QTreeWidget):
    """The match list. Below NARROW px the two least-needed columns (Limited by, Stretch) step aside - eight columns
    don't fit a small window - and every row's tooltip still says them."""
    NARROW = 860

    def __init__(self, on_resize):
        super().__init__()
        self._on_resize = on_resize

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._on_resize()


class MatchesPage(Page):
    def __init__(self, engine, window):
        super().__init__(engine, window)
        self.records = []
        self.busy = False
        self._loaded = False
        self.bridge = _Bridge()
        self.bridge.loaded.connect(self._on_loaded)
        engine.history_changed.connect(self._on_history_changed)     # a method: disconnected when the page goes
        self.btn_refresh = button("Look for new matches", "refresh", "Ghost", self.load)
        self.add_header("Your matches", "How every match really ran, from VALORANT's own statistics.", right=self.btn_refresh, eyebrow="// Performance")

        self.cards = {k: StatCard(c) for k, c in (("matches", "Matches"), ("fps", "Average FPS"),
                                                  ("slow", "Slow frames"), ("latency", "Game delay"))}
        grid = ResponsiveGrid(min_width=190, max_cols=4, spacing=12)
        for card in self.cards.values():
            grid.add(card)
        self.content.addWidget(grid)

        chart_card = self.chart_card = Card(padding=18, spacing=10)
        self.chart = FpsChart()
        chart_card.add(label("FPS per match", "H2"), self.chart)
        self.content.addWidget(chart_card)

        self.insights_card = Card(padding=18, spacing=10)
        self.insights = vbox(spacing=10)
        self.insights_card.add(label("What changed your FPS", "H2"), self.insights)
        self.content.addWidget(self.insights_card)

        list_card = Card(padding=18, spacing=10)
        self._has_stretch = False
        self.tree = _MatchTree(self._fit_columns)
        self.tree.setHeaderLabels(["When", "Map", "Length", "Avg FPS", "Slow frames", "Game delay", "Limited by",
                                   "Stretch"])
        self.tree.setRootIsDecorated(False)
        self.tree.setMinimumHeight(320)
        self.tree.setSortingEnabled(False)
        header = self.tree.header()
        header.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        header.setStretchLastSection(True)
        for col, width in enumerate((178, 120, 80, 80, 100, 100, 170)):
            header.setSectionResizeMode(col, QHeaderView.Interactive)
            header.resizeSection(col, width)
        list_card.add(label("All matches", "H2"), self.tree)
        self.content.addWidget(list_card)
        self.finish()

    # ---- loading (background: reading VALORANT's logs can take a moment) -----

    def _on_history_changed(self):
        if self.isVisible():
            self.load()
        else:
            self._loaded = False

    def showEvent(self, event):
        super().showEvent(event)
        if not self._loaded and not self.busy:
            self.load()

    def load(self):
        if self.busy:
            return
        self.busy = True
        self.btn_refresh.setEnabled(False)

        def work():
            try:
                records, _ = history.refresh_for(self.engine)
            except Exception:
                log.exception("Loading the match history failed")
                records = history.load()
            self.bridge.loaded.emit(records)

        threading.Thread(target=work, name="match-history", daemon=True).start()

    def _on_loaded(self, records):
        self.busy = False
        self._loaded = True
        self.btn_refresh.setEnabled(True)
        self.records = records
        self.render()

    # ---- rendering ----------------------------------------------------------

    def render(self):
        p = palette()
        recs = self.records
        recent = recs[-20:]
        st = history.stats(recent)
        total = history.stats(recs)["minutes"]
        self.cards["matches"].set(str(len(recs)), (f"{total / 60:.1f} hours played" if total >= 60 else
                                                   f"{total:.0f} minutes played") if recs else "Play a match to start")
        self.cards["fps"].set(f"{st['fps']:.0f}" if st["fps"] else "–",
                              (f"last {len(recent)} match{'es' if len(recent) != 1 else ''}" if recs else ""))
        self.cards["slow"].set(f"{st['slow_share'] * 100:.1f}%" if st["slow_share"] is not None else "–",
                               "of frames under 60 FPS")
        self.cards["latency"].set(f"{st['latency']:.1f} ms" if st["latency"] is not None else "–",
                                  "VALORANT's own engine latency")
        ba = history.before_after(recs)
        self.chart.set_records(recs, ba)
        # A chart of one or two bars is mostly empty space; it appears once there's a trend to show.
        self.chart_card.setVisible(len(recs) >= 5)
        self._has_stretch = any(r.get("stretch") for r in recs)               # no stretch sizes known yet: hidden
        self._fit_columns()
        self._render_insights(recs, ba)
        self.tree.clear()
        for rec in reversed(recs):
            when = history._parse(rec["started"])
            slow = rec.get("slow_share")
            lat = rec.get("latency")
            item = QTreeWidgetItem([tr(t) for t in (
                f"{when:%d %b %Y, %H:%M}" if when else "?", history.map_name(rec.get("map")),
                f"{rec.get('minutes') or 0:.0f} min", f"{rec['fps']:.0f}",
                f"{slow * 100:.1f}%" if slow is not None else "–", f"{lat:.1f} ms" if lat is not None else "–",
                history.LIMIT_TEXT.get(rec.get("limit"), "unknown"), rec.get("stretch") or "–")])
            tip = f"Limited by {history.LIMIT_TEXT.get(rec.get('limit'), 'unknown')}"
            if rec.get("stretch"):
                tip += f" · stretched to {rec['stretch']}"
            for col in range(1, 6):
                item.setToolTip(col, tr(tip))
            item.setToolTip(0, tr(tip))
            if rec.get("optimized"):
                item.setToolTip(0, tr(f"Optimize Max changes were active in this match\n{tip}"))
                item.setIcon(0, icons.icon("wand", p["success"], 14))
            self.tree.addTopLevelItem(item)
        if not recs:
            item = QTreeWidgetItem([tr("No finished matches found yet — play one and it shows up here.")] + [""] * 7)
            item.setFlags(Qt.NoItemFlags)
            self.tree.addTopLevelItem(item)
            item.setFirstColumnSpanned(True)

    def _fit_columns(self):
        narrow = self.tree.width() < _MatchTree.NARROW
        self.tree.setColumnHidden(6, narrow)
        self.tree.setColumnHidden(7, narrow or not self._has_stretch)

    def _render_insights(self, recs, ba):
        clear_layout(self.insights)
        p = palette()
        lines = []
        if ba and ba["on"] and ba["off"]:
            kind, text = history.verdict(ba)
            change = f" {ba['change'] * 100:+.0f}%." if ba["change"] is not None and kind != "capped" else ""
            lines.append(("wand", p["warning"] if kind == "less" else p["success"],
                          f"Optimize Max: {ba['before']:.0f} → {ba['after']:.0f} FPS.{change} {text}"))
        by_size = {}
        for r in recs:
            if r.get("stretch"):
                by_size.setdefault(r["stretch"], []).append(r)
        if len(by_size) > 1:
            parts = [f"{size}: {history.stats(rs)['fps']:.0f} FPS ({len(rs)})" for size, rs in
                     sorted(by_size.items(), key=lambda kv: -len(kv[1]))[:4]]
            lines.append(("stretch", p["info"], "By stretch size — " + " · ".join(parts) + "."))
        limited = [r.get("limit") for r in recs[-10:] if r.get("limit")]
        if limited:
            top = max(set(limited), key=limited.count)
            share = limited.count(top) / len(limited)
            advice = {
                "gpu": "Lower Material/Texture quality or turn off anti-aliasing in VALORANT for more FPS.",
                "cpu": "Close background programs while you play (Optimize Max lists them), and keep the laptop "
                       "plugged in.",
                "both": "Both the processor and the graphics card were near their limit.",
                "cap": "Your in-game FPS limit set the FPS — that's fine if it's at or above your refresh rate.",
            }[top]
            lines.append(("pulse", p["muted"], f"In {share * 100:.0f}% of your last {len(limited)} matches the FPS "
                          f"was limited by your {history.LIMIT_TEXT[top]}. {advice}"))
        if not lines:
            lines.append(("info", p["muted"], "Play a few matches before and after a change (Optimize Max, a new "
                          "stretch size, a driver update) and TrueStretch shows here what it did to your FPS."))
        for name, color, text in lines:
            ic = QLabel()
            ic.setPixmap(icons.pixmap(name, color, 18))
            ic.setAlignment(Qt.AlignTop)
            row = hbox(ic, spacing=12)
            row.addWidget(BriefLabel(text), 1)
            self.insights.addLayout(row)

    def refresh(self):
        pass
