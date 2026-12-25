"""The player's own matches as one picture: FPS per match, and what Optimize Max did to it.

The same chart stands on Performance › Matches (every recent match) and under Optimize Max (the nearest matches before
and after). When there is a before and an after, a line divides the two and each side carries its average; the numbers
come from history.before_after, so no two places can disagree."""

from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPen
from PySide6.QtWidgets import QSizePolicy, QWidget

from .. import history
from .theme import display_font, palette

CHART_MATCHES = 30
AXIS, FOOT, TOP, HEAD = 44, 22, 10, 62      # room for the scale, the line of text below, and the two big numbers


def match_text(rec):
    """One match in one line (tooltip)."""
    when = history._parse(rec["started"])
    return (f"{history.map_name(rec.get('map'))} · {when:%d %b, %H:%M} · {rec['fps']:.0f} FPS"
            + (" · Optimize Max on" if rec.get("optimized") else "")
            + (f" · {rec['stretch']}" if rec.get("stretch") else ""))


class FpsChart(QWidget):
    def __init__(self):
        super().__init__()
        self.records, self.ba, self._bars, self._hover = [], None, [], None
        self.setMouseTracking(True)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setFixedHeight(190)

    def sizeHint(self):
        return QSize(600, self.minimumHeight())

    def set_records(self, records, ba=None):
        """The recent matches in order. `ba` (history.before_after): divided when Optimize Max was switched on once."""
        self.records = records[-CHART_MATCHES:]
        cut = ba and ba["switched"] and {r.get("optimized", False) for r in self.records} >= {True, False}
        self._show(ba if cut else None)

    def set_comparison(self, ba):
        """Only the matches that are compared, before on the left and after on the right; an empty side is drawn as
        the place where the next matches go."""
        self.records = ba["off"] + ba["on"]
        self._show(ba)

    def _show(self, ba):
        self.ba, self._bars, self._hover = ba, [], None
        self.setFixedHeight(236 if ba else 190)
        self.setAccessibleName("Your FPS per match")
        self.setAccessibleDescription(self.words())
        self.update()

    def words(self):
        """What the picture says, for screen readers and tests."""
        if not self.ba:
            return f"{len(self.records)} matches"
        b, a, c = self.ba["before"], self.ba["after"], self.ba["change"]
        return " · ".join(t for t in (f"before {b:.0f} FPS" if b else "", f"with Optimize Max {a:.0f} FPS" if a else "",
                                      f"{c * 100:+.0f}%" if c is not None else "") if t)

    def mouseMoveEvent(self, event):
        hit = next((n for n, (rect, _) in enumerate(self._bars) if rect.contains(event.position())), None)
        if hit != self._hover:
            self._hover = hit
            self.setToolTip(match_text(self._bars[hit][1]) if hit is not None else "")
            self.update()

    def leaveEvent(self, event):
        super().leaveEvent(event)
        self._hover = None
        self.update()

    # ---- drawing --------------------------------------------------------------

    def paintEvent(self, _event):
        p = palette()
        painter = QPainter(self)
        self._bars = []
        if not self.records:
            painter.setPen(QColor(p["muted"]))
            painter.drawText(self.rect(), Qt.AlignCenter, "Your matches appear here after you play.")
            return
        w, top = self.width(), HEAD + TOP if self.ba else TOP
        plot = QRectF(AXIS, top, w - AXIS, self.height() - top - FOOT)
        scale = max(60.0, max(r["fps"] for r in self.records) * 1.08)
        small = QFont(self.font())
        small.setPointSizeF(8.5)
        painter.setFont(small)
        for frac in (0.0, 0.5, 1.0):
            y = plot.bottom() - plot.height() * frac
            painter.setPen(QColor(p["border"]))
            painter.drawLine(AXIS, int(y), w, int(y))
            painter.setPen(QColor(p["faint"]))
            painter.drawText(QRectF(0, y - 8, AXIS - 8, 16), Qt.AlignRight | Qt.AlignVCenter, f"{scale * frac:.0f}")
        if self.ba:
            self._paint_split(painter, plot, scale, small)
            foot = "One bar is one match · newest on the right"
        else:
            slot = min(46.0, plot.width() / len(self.records))   # few matches: narrow slots, lined up from the right
            self._paint_bars(painter, self.records, plot, plot.right() - slot * len(self.records), slot, scale)
            avg = sum(r["fps"] for r in self.records) / len(self.records)
            self._dashed(painter, plot, plot.left(), plot.right(), avg, scale, p["accent"])
            n = len(self.records)
            foot = (f"Last {n} match{'es' if n != 1 else ''} · newest on the right · dashed line = average "
                    f"{avg:.0f} FPS")
        painter.setFont(small)
        painter.setPen(QColor(p["faint"]))
        painter.drawText(QRectF(AXIS, plot.bottom() + 4, plot.width(), FOOT - 4), Qt.AlignLeft | Qt.AlignVCenter, foot)

    def _paint_bars(self, painter, records, plot, start, slot, scale):
        p = palette()
        bar = max(3.0, min(30.0, slot * 0.66))
        for i, rec in enumerate(records):
            tall = plot.height() * rec["fps"] / scale
            color = QColor(p["success"] if rec.get("optimized") else p["muted"])
            if self._hover == len(self._bars):
                color = QColor(p["text"])
            painter.fillRect(QRectF(start + i * slot + (slot - bar) / 2, plot.bottom() - tall, bar, tall), color)
            self._bars.append((QRectF(start + i * slot, plot.top(), slot, plot.height()), rec))

    @staticmethod
    def _dashed(painter, plot, x0, x1, fps, scale, color):
        y = plot.bottom() - plot.height() * fps / scale
        painter.setPen(QPen(QColor(color), 1, Qt.DashLine))
        painter.drawLine(int(x0), int(y), int(x1), int(y))

    def _paint_split(self, painter, plot, scale, small):
        p, ba = palette(), self.ba
        off = [r for r in self.records if not r.get("optimized")]
        on = [r for r in self.records if r.get("optimized")]
        share = max(0.38, min(0.62, len(off) / len(self.records))) if off and on else 0.5
        cut = plot.left() + plot.width() * share
        sides = ((off, plot.left(), cut - 16, "Before" if ba["switched"] or not on else "Without Optimize Max",
                  ba["before"], p["muted"]),
                 (on, cut + 16, plot.right(), "With Optimize Max", ba["after"], p["success"]))
        for records, x0, x1, caption, fps, color in sides:
            painter.setPen(QColor(p["faint"]))
            painter.setFont(display_font("Caption"))
            painter.drawText(QRectF(x0, 0, x1 - x0, 16), Qt.AlignLeft | Qt.AlignVCenter, caption)
            if records:
                slot = min(46.0, (x1 - x0) / len(records))
                self._paint_bars(painter, records, plot, x0, slot, scale)
                self._dashed(painter, plot, x0, x1, fps, scale, color)
            else:
                self._paint_empty(painter, plot, x0, x1)
            font = display_font("Stat")
            font.setPointSizeF(27)
            painter.setFont(font)
            painter.setPen(QColor(p["text"] if records is off else color) if records else QColor(p["faint"]))
            number = f"{fps:.0f}" if fps else "?"
            painter.drawText(QRectF(x0, 16, x1 - x0, 42), Qt.AlignLeft | Qt.AlignVCenter, number)
            after = x0 + QFontMetricsF(font).horizontalAdvance(number) + 8
            painter.setFont(display_font("H2"))
            painter.setPen(QColor(p["muted"]))
            painter.drawText(QRectF(after, 22, 60, 36), Qt.AlignLeft | Qt.AlignVCenter, "FPS")
            if records is on and ba["change"] is not None and not ba["capped"]:
                same = abs(ba["change"]) < history.SAME
                painter.setFont(font)
                painter.setPen(QColor(p["muted"] if same else p["success"] if ba["change"] > 0 else p["warning"]))
                painter.drawText(QRectF(x0, 16, x1 - x0, 42), Qt.AlignRight | Qt.AlignVCenter,
                                 f"{ba['change'] * 100:+.0f}%")
        painter.fillRect(QRectF(cut - 1, 0, 2, plot.bottom()), QColor(p["accent"]))    # the line of the stretch picture

    @staticmethod
    def _paint_empty(painter, plot, x0, x1):
        p = palette()
        painter.setPen(QPen(QColor(p["border_strong"]), 1, Qt.DashLine))
        slot = min(46.0, (x1 - x0) / 5)
        for i, tall in enumerate((0.62, 0.7, 0.58, 0.74, 0.66)):
            h = plot.height() * tall
            painter.drawRect(QRectF(x0 + i * slot + slot * 0.17, plot.bottom() - h, slot * 0.66, h))
