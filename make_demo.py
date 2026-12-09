"""Генерує синтетичні приклади звітів у demo/. Цифри вигадані, формат наслідує вивантаження кабінетів."""
import csv
import random
from pathlib import Path

import openpyxl

# (кампанія, група, оголошення, витрати, CPM, CTR %, конверсія %, частота)
META = [
    ("Імплантація", "Київ 35-55", "Відео лікаря", 420, 9, 2.1, 9.0, 1.7),
    ("Імплантація", "Київ 35-55", "Фото до/після", 380, 11, 0.7, 4.0, 1.9),
    ("Чистка зубів", "Ретаргет", "Акція", 260, 8, 1.8, 11.0, 4.6),
    ("Брекети", "Батьки", "Карусель", 310, 10, 1.9, 1.2, 1.5),
    ("Вініри", "Широка", "Тест 1", 18, 10, 1.4, 5.0, 1.1),
    ("Відбілювання", "Широка", "Банер", 190, 12, 0.6, 0.0, 2.2),
]
# попередній місяць того ж кабінету: для порівняння періодів
META_BEFORE = [
    ("Імплантація", "Київ 35-55", "Відео лікаря", 380, 8, 2.3, 9.5, 1.5),
    ("Імплантація", "Київ 35-55", "Фото до/після", 350, 9, 1.3, 6.5, 1.6),
    ("Чистка зубів", "Ретаргет", "Акція", 240, 8, 2.6, 11.5, 2.4),
    ("Брекети", "Батьки", "Карусель", 290, 9, 2.0, 3.4, 1.3),
    ("Протезування", "55+", "Фото клініки", 150, 11, 1.2, 4.0, 1.4),
]
GOOGLE = [
    ("Search | Бренд", "Назва компанії", "", 310, 38, 11.0, 12.0, 1),
    ("Search | Кухні", "Кухні на замовлення", "", 1240, 52, 6.2, 5.5, 1),
    ("Search | Кухні", "Дешеві кухні", "", 680, 41, 4.9, 1.1, 1),
    ("Search | Шафи", "Шафи-купе", "", 540, 33, 5.8, 4.8, 1),
    ("Performance Max", "Усі товари", "", 900, 8, 1.4, 3.1, 1),
    ("Display | Ремаркетинг", "Відвідувачі 30 днів", "", 160, 3, 0.4, 0.0, 1),
]
TIKTOK = [
    ("Курс англійської", "Lookalike 1%", "UGC відгук", 540, 4.1, 1.5, 7.0, 1.6),
    ("Курс англійської", "Інтереси", "Знижка -30%", 460, 4.8, 0.8, 3.5, 2.1),
    ("Курс для дітей", "Мами 28-45", "Пробний урок", 350, 4.3, 1.7, 6.5, 3.8),
    ("Бізнес-англійська", "Широка", "Статичне відео", 280, 5.5, 0.35, 1.0, 1.4),
    ("Інтенсив", "Холодна", "Тест хука", 22, 4.5, 1.1, 4.0, 1.1),
]
DV360 = [
    ("Запуск ЖК", "IO Охоплення", "Display 300x250", 1400, 2.4, 0.12, 2.0, 1),
    ("Запуск ЖК", "IO Охоплення", "Video pre-roll", 2100, 7.5, 0.55, 3.0, 1),
    ("Запуск ЖК", "IO Ремаркетинг", "Native", 800, 3.8, 0.60, 5.5, 1),
    ("Запуск ЖК", "IO Ремаркетинг", "Display 728x90", 650, 3.0, 0.10, 1.5, 1),
    ("Запуск ЖК", "IO Тест", "Rich media", 25, 5.0, 0.30, 2.0, 1),
]


def numbers(rows, rng):
    for campaign, group, ad, spend, cpm, ctr, cr, freq in rows:
        spent = round(spend * rng.uniform(0.96, 1.04), 2)
        shows = round(spent / cpm * 1000)
        clicks = round(shows * ctr / 100)
        yield campaign, group, ad, spent, shows, round(shows / freq), clicks, round(clicks * cr / 100)


def pct(a, b):
    return f"{a / b * 100:.2f}%" if b else "0.00%"


def meta(rng, rows=META, period=("2026-11-01", "2026-11-30")):
    yield ["Reporting starts", "Reporting ends", "Campaign name", "Ad set name", "Ad name", "Reach",
           "Impressions", "Frequency", "Amount spent (USD)", "Link clicks", "CTR (link click-through rate)",
           "3-second video plays", "Leads"]
    for c, g, a, spent, shows, reach, clicks, conv in numbers(rows, rng):
        yield [*period, c, g, a, reach, shows, f"{shows / reach:.2f}", spent, clicks,
               pct(clicks, shows), round(shows * rng.uniform(0.15, 0.35)), conv]


def google(rng):
    yield ["Campaign performance"]
    yield ["1 November 2026 - 30 November 2026"]
    yield ["Campaign", "Ad group", "Currency code", "Cost", "Impr.", "Clicks", "CTR", "Avg. CPC",
           "Conversions", "Cost / conv."]
    total = [0.0, 0, 0, 0]
    for c, g, _, spent, shows, _, clicks, conv in numbers(GOOGLE, rng):
        total = [total[0] + spent, total[1] + shows, total[2] + clicks, total[3] + conv]
        yield [c, g, "USD", f"{spent:,.2f}", f"{shows:,}", f"{clicks:,}", pct(clicks, shows),
               f"{spent / clicks:.2f}", f"{conv:.2f}", f"{spent / conv:.2f}" if conv else "0.00"]
    spent, shows, clicks, conv = total
    yield ["Total: Account", " --", "USD", f"{spent:,.2f}", f"{shows:,}", f"{clicks:,}", pct(clicks, shows),
           f"{spent / clicks:.2f}", f"{conv:.2f}", f"{spent / conv:.2f}"]


def tiktok(rng):
    yield ["Campaign name", "Ad group name", "Ad name", "Cost", "CPC (destination)", "CPM", "Impressions",
           "Clicks (destination)", "CTR (destination)", "Reach", "Frequency", "2-second video views",
           "Conversions", "Currency"]
    count = 0
    for c, g, a, spent, shows, reach, clicks, conv in numbers(TIKTOK, rng):
        count += 1
        yield [c, g, a, spent, f"{spent / clicks:.2f}", f"{spent / shows * 1000:.2f}", shows, clicks,
               pct(clicks, shows), reach, f"{shows / reach:.2f}", round(shows * rng.uniform(0.2, 0.45)), conv, "USD"]
    yield [f"Total of {count} results"] + [""] * 13


def dv360(rng):
    yield ["Campaign", "Insertion Order", "Line Item", "Advertiser Currency", "Impressions", "Clicks",
           "Total Conversions", "Revenue (Adv Currency)", "Active View: Viewable Impressions"]
    for c, g, a, spent, shows, _, clicks, conv in numbers(DV360, rng):
        yield [c, g, a, "USD", shows, clicks, f"{conv:.2f}", spent, round(shows * rng.uniform(0.45, 0.75))]
    yield []
    yield ["Report Time:", "2026/12/01 09:00"]
    yield ["Date Range:", "2026/11/01 to 2026/11/30"]


def meta_before(rng):
    return meta(rng, META_BEFORE, ("2026-10-01", "2026-10-31"))


FILES = {"meta_ads_report_previous.csv": meta_before, "meta_ads_report.csv": meta, "google_ads_report.csv": google,
         "tiktok_ads_report.csv": tiktok, "dv360_report.csv": dv360}

def cell(value):
    """В Excel числа мають бути числами, а не текстом «1,234.50»."""
    try:
        number = float(str(value).replace(",", ""))
    except ValueError:
        return value
    return int(number) if number.is_integer() else number


if __name__ == "__main__":
    folder = Path(__file__).parent / "demo"
    folder.mkdir(exist_ok=True)
    for name, build in FILES.items():
        with open(folder / name, "w", newline="", encoding="utf-8-sig") as fh:
            csv.writer(fh).writerows(build(random.Random(42)))
        book = openpyxl.Workbook()
        for row in build(random.Random(42)):
            book.active.append([cell(v) for v in row])
        for column in "ABCDEFGHIJKLMN":
            book.active.column_dimensions[column].width = 20
        book.save(folder / name.replace(".csv", ".xlsx"))
        print("demo/" + name + " + .xlsx")
