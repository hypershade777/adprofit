"""PDF-звіт для клієнта. Сторінки малює Pillow: окрема PDF-бібліотека не потрібна."""
from __future__ import annotations

import io
import re
from datetime import date
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

import brand
from i18n import t

W, H, M = 1240, 1754, 90  # A4 при 150 dpi
INK, MUTED, BLUE, LINE = "#1c2330", "#6b7385", "#2457d6", "#bfdbfe"
FONTS = {  # (звичайний, жирний): Linux (packages.txt), Windows, macOS
    False: ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", r"C:\Windows\Fonts\segoeui.ttf",
            "/System/Library/Fonts/Supplemental/Arial.ttf"),
    True: ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", r"C:\Windows\Fonts\segoeuib.ttf",
           "/System/Library/Fonts/Supplemental/Arial Bold.ttf"),
}


def font(size: int, bold: bool = False):
    path = next((p for p in FONTS[bold] if Path(p).exists()), None)
    if not path:
        raise ValueError(t("На сервері немає шрифту для PDF.", "The server has no font for the PDF."))
    return ImageFont.truetype(path, size)


class Pages:
    def __init__(self):
        self.pages = []
        self._new()

    def _new(self):
        self.pages.append(Image.new("RGB", (W, H), "white"))
        self.draw = ImageDraw.Draw(self.pages[-1])
        self.y = M

    def room(self, height: int):
        if self.y + height > H - M:
            self._new()

    def wrap(self, text: str, face, width: int) -> list[str]:
        lines, line = [], ""
        for word in text.split():
            while face.getlength(word) > width:  # дуже довге слово ріжемо
                cut = next(i for i in range(len(word), 0, -1) if face.getlength(word[:i]) <= width)
                lines.extend([line] if line else [])
                lines.append(word[:cut])
                line, word = "", word[cut:]
            candidate = f"{line} {word}".strip()
            if face.getlength(candidate) <= width:
                line = candidate
            else:
                lines.append(line)
                line = word
        return lines + ([line] if line else [])

    def text(self, text: str, size=24, bold=False, color=INK, x=M, width=W - 2 * M, gap=8):
        face = font(size, bold)
        for line in self.wrap(text, face, width - (x - M)):
            self.room(size + gap)
            self.draw.text((x, self.y), line, font=face, fill=color)
            self.y += size + gap

    def heading(self, text: str):
        self.room(140)
        self.y += 28
        self.text(text, 32, True)
        self.draw.line((M, self.y + 4, W - M, self.y + 4), fill=LINE, width=3)
        self.y += 24

    def tiles(self, items: list[tuple[str, str]]):
        width = (W - 2 * M - 3 * 18) // 4
        for start in range(0, len(items), 4):
            self.room(130)
            for i, (label, value) in enumerate(items[start:start + 4]):
                x = M + i * (width + 18)
                self.draw.rounded_rectangle((x, self.y, x + width, self.y + 112), 14, outline=LINE, width=3)
                self.draw.text((x + 18, self.y + 16), label, font=font(19), fill=MUTED)
                self.draw.text((x + 18, self.y + 52), value, font=font(34, True), fill=INK)
            self.y += 130

    def save(self) -> bytes:
        for number, page in enumerate(self.pages, 1):
            ImageDraw.Draw(page).text((W - M - 80, H - 60), f"{number} / {len(self.pages)}",
                                      font=font(18), fill=MUTED)
        out = io.BytesIO()
        self.pages[0].save(out, "PDF", save_all=True, append_images=self.pages[1:], resolution=150)
        return out.getvalue()


def plain(markdown: str) -> list[tuple[str, bool]]:
    """Відповідь ШІ без розмітки: (рядок, чи це заголовок)."""
    out = []
    for raw in markdown.splitlines():
        line = raw.strip()
        if not line:
            continue
        heading = line.startswith("#") or bool(re.fullmatch(r"\*\*[^*]+\*\*.{0,3}", line))
        line = re.sub(r"^#+\s*|\*\*|`", "", line)
        out.append((re.sub(r"^[*\-]\s+", "• ", line), heading))
    return out


def build(platform: str, metrics: list, groups: list, comparison: str = "", advice: str = "") -> bytes:
    """metrics: [(назва, значення)]; groups: [(заголовок, колір, [(оголошення, пояснення)])]."""
    doc = Pages()
    logo = brand.logo_image(130)
    left = M
    if logo:
        doc.pages[0].paste(logo, (M, M))
        left = M + 158
    doc.draw.text((left, M + 14), "AdProfit", font=font(52, True), fill=BLUE)
    doc.draw.text((left, M + 84), t("Звіт про рекламу", "Advertising report")
                  + f" · {platform} · {date.today():%d.%m.%Y}", font=font(22), fill=MUTED)
    doc.y = M + 150

    doc.heading(t("Головні цифри", "Key numbers"))
    doc.tiles(metrics)
    if comparison:
        doc.heading(t("Порівняно з попереднім періодом", "Compared with the previous period"))
        for line in comparison.splitlines():
            doc.text(line.replace("→", "->"), 23)
    if advice:
        doc.heading(t("Висновки та поради", "Findings and advice"))
        for line, is_heading in plain(advice):
            if is_heading:
                doc.y += 10
            doc.text(line, 23, is_heading)
    doc.heading(t("Що робити з оголошеннями", "What to do with the ads"))
    for title, color, rows in groups:
        doc.room(120)
        doc.text(f"{title.upper()} · {len(rows)}", 24, True, color)
        doc.y += 6
        for name, why in rows:
            doc.room(110)
            doc.text(name, 23, True, x=M + 24)
            doc.text(why, 20, color=MUTED, x=M + 24)
            doc.y += 14
    doc.y += 16
    doc.text(t("Вердикти порівнюють оголошення із середнім по звіту й не показують прибутковість.",
               "Verdicts compare ads with the report average and do not show profitability."), 18, color=MUTED)
    return doc.save()
