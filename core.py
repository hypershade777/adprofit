"""Всі цифри й вердикти рахує цей код. ШІ лише пояснює готовий результат.

Цілей від користувача не потрібно: кожен рядок порівнюється із середнім по тому ж звіту.
"""
from __future__ import annotations

import csv
import io
import re

import openpyxl
import pandas as pd

from i18n import t

# Пороги нижче — власні евристики, а не правила рекламних платформ.
MIN_CONVERSIONS = 5   # менше конверсій — їхня ціна ще випадкова
SPEND_WITHOUT = 2     # витрачено N середніх цін конверсії без жодної — вимкнути
SPEND_TO_JUDGE = 5    # після N середніх цін можна судити й за малої кількості
STOP_ABOVE = 1.5      # дорожче середнього в N разів — вимкнути
MAX_FREQUENCY = 3.0
WEAK_SHARE = 0.5      # CTR або конверсія нижчі за половину середнього по звіту

SCALE, OPTIMIZE, STOP, WAIT = "scale", "optimize", "stop", "wait"


def verdict_name(verdict: str) -> str:
    return {SCALE: t("Масштабувати", "Scale"), OPTIMIZE: t("Доробити", "Improve"),
            STOP: t("Вимкнути", "Turn off"), WAIT: t("Мало даних", "Not enough data")}[verdict]


# ------------------------------------------------------------------ CSV ---
FIELDS = {  # (українською, англійською)
    "campaign": ("Кампанія", "Campaign"),
    "adset": ("Група / Insertion Order", "Ad set / Insertion Order"),
    "ad": ("Оголошення / Line Item", "Ad / Line Item"),
    "spend": ("Витрати", "Spend"),
    "impressions": ("Покази", "Impressions"),
    "reach": ("Охоплення", "Reach"),
    "frequency": ("Частота", "Frequency"),
    "clicks": ("Кліки", "Clicks"),
    "leads": ("Конверсії", "Conversions"),
    "video_views": ("Перегляди відео", "Video views"),
    "viewable": ("Видимі покази", "Viewable impressions"),
    "currency": ("Валюта", "Currency"),
}
REQUIRED = ("campaign", "spend", "impressions", "clicks")
ALIASES = {
    "campaign": ("campaign name", "campaign", "назва кампанії", "название кампании", "кампанія", "кампания"),
    "adset": ("ad set name", "ad group name", "ad group", "insertion order", "назва групи оголошень",
              "название группы объявлений"),
    "ad": ("ad name", "line item", "назва оголошення", "название объявления"),
    "spend": ("amount spent", "cost", "revenue (adv currency)", "total media cost", "витрачена сума",
              "потраченная сумма", "вартість", "стоимость"),
    "impressions": ("impressions", "impr.", "покази", "показы"),
    "reach": ("reach", "охоплення", "охват"),
    "frequency": ("frequency", "частота"),
    "clicks": ("link clicks", "clicks (destination)", "clicks", "кліки посилання", "клики по ссылке",
               "кліки", "клики"),
    "leads": ("leads", "conversions", "total conversions", "ліди", "лиды", "конверсії", "конверсии",
              "results", "результати", "результаты"),
    "video_views": ("3-second video plays", "2-second video views", "views", "trueview: views"),
    "viewable": ("active view: viewable impressions",),
    "currency": ("currency code", "advertiser currency", "currency"),
}
PLATFORMS = (("insertion order", "DV360"), ("amount spent", "Meta Ads"), ("impr.", "Google Ads"),
             ("clicks (destination)", "TikTok Ads"))
TOTAL_ROW = re.compile(r"^(total:|total of \d+|итого|всього|разом)", re.I)
THOUSANDS = re.compile(r"^\d{1,3}(,\d{3})+$")


def detect_platform(columns) -> str:
    low = [str(c).strip().lower() for c in columns]
    for marker, name in PLATFORMS:
        if any(c.startswith(marker) for c in low):
            return name
    return t("Інша платформа", "Other platform")


def _header_index(lines: list[str]) -> int:
    """Google Ads пише перед таблицею назву звіту та період — шукаємо рядок заголовків."""
    spend, shows = ALIASES["spend"], ALIASES["impressions"]
    for i, line in enumerate(lines[:15]):
        cells = [c.strip(' "').lower() for c in re.split(r"[,;\t]", line)]
        has = lambda names: any(c == n or c.startswith(n + " (") for c in cells for n in names)
        if has(spend) or has(shows):
            return i
    return 0


def _excel_to_text(data: bytes) -> str:
    """Перший аркуш із впізнаваними заголовками перетворюємо на CSV і читаємо спільним кодом."""
    try:
        book = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        texts = []
        for sheet in book.worksheets:
            out = io.StringIO()
            writer = csv.writer(out, lineterminator="\n")
            for row in sheet.iter_rows(values_only=True):
                cells = ["" if v is None else " ".join(str(v).split()) for v in row]
                writer.writerow(cells if any(cells) else [])
            texts.append(out.getvalue())
    except Exception as exc:  # openpyxl кидає різні типи на пошкоджених файлах
        raise ValueError(t("Не вдалося відкрити Excel-файл. Збережи його як .xlsx або CSV.",
                           "Could not open the Excel file. Save it as .xlsx or CSV.")) from exc
    for text in texts:
        lines = text.splitlines()
        if lines and any(n in lines[_header_index(lines)].lower() for n in ALIASES["campaign"]):
            return text
    return texts[0] if texts else ""


def read_report(data: bytes) -> pd.DataFrame:
    """CSV або Excel (.xlsx)."""
    if data[:4] == b"\xd0\xcf\x11\xe0":
        raise ValueError(t("Старий формат .xls не підтримується: збережи файл як .xlsx або CSV.",
                           "The old .xls format is not supported: save the file as .xlsx or CSV."))
    if data[:2] == b"PK":
        return read_csv(_excel_to_text(data).encode("utf-8"))
    return read_csv(data)


def read_csv(data: bytes) -> pd.DataFrame:
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        text = data.decode("utf-16")
    else:
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = data.decode("cp1251")
    if not text.strip():
        raise ValueError(t("Файл порожній.", "The file is empty."))
    lines = text.splitlines()
    lines = lines[_header_index(lines):]
    # Після порожнього рядка DV360 дописує службову інформацію.
    end = next((i for i, ln in enumerate(lines) if not ln.strip(" ,;\t")), len(lines))
    lines = lines[:end]
    sep = max((",", ";", "\t"), key=lines[0].count)
    try:
        df = pd.read_csv(io.StringIO("\n".join(lines)), sep=sep, dtype=str, keep_default_na=False,
                         quoting=csv.QUOTE_MINIMAL)
    except pd.errors.ParserError as exc:
        raise ValueError(t("Не вдалося прочитати CSV: перевір, що це вивантаження з рекламного кабінету.",
                           "Could not read the CSV: check that it is an ad account export.")) from exc
    df.attrs["sep"] = sep
    return df


def guess_mapping(columns) -> dict:
    """Точний збіг назви, інакше — назва з уточненням у дужках: «Amount spent (USD)»."""
    cleaned = {str(c).strip().lower(): c for c in columns}
    mapping = {}
    for field, names in ALIASES.items():
        for name in names:
            hit = cleaned.get(name) or next(
                (orig for low, orig in cleaned.items() if low.startswith(name + " (")), None)
            if hit is not None:
                mapping[field] = hit
                break
    return mapping


def currency_of(spend_column: str) -> str:
    col = str(spend_column)
    if col.endswith(")") and "(" in col:
        return col[col.rfind("(") + 1:-1].strip()
    return ""


def to_number(value) -> float:
    s = str(value).replace("\xa0", "").replace(" ", "").strip()
    if s in ("", "-", "--", "—"):
        return 0.0
    if "," in s and "." in s:  # останній знак — десятковий
        thousands = "," if s.rfind(".") > s.rfind(",") else "."
        s = s.replace(thousands, "")
    elif s.count(",") > 1:
        s = s.replace(",", "")
    s = s.replace(",", ".")
    try:
        number = float(s)
    except ValueError:
        raise ValueError(t(f"Не число: «{value}»", f"Not a number: “{value}”")) from None
    if not 0 <= number < float("inf"):
        raise ValueError(t(f"Некоректне значення: «{value}»", f"Invalid value: “{value}”"))
    return number


def as_report(raw: pd.DataFrame) -> pd.DataFrame:
    """Усі колонки файлу з їхніми назвами; суто числові стають числами, щоб правильно сортувались."""
    out = raw.copy()
    comma_is_thousands = raw.attrs.get("sep", ",") != ";"
    for column in out.columns:
        values = out[column].str.strip()
        if comma_is_thousands:
            values = values.map(lambda v: v.replace(",", "") if re.fullmatch(r"\d{1,3}(,\d{3})+(\.\d+)?", v) else v)
        else:
            values = values.str.replace(",", ".", regex=False)
        numbers = pd.to_numeric(values.replace({"": None, "--": None}), errors="coerce")
        if numbers.notna().any() and numbers.notna().sum() == (~values.isin(["", "--"])).sum():
            out[column] = numbers
    return out


def currency_from(raw: pd.DataFrame, mapping: dict) -> str:
    found = currency_of(mapping.get("spend", ""))
    if found and len(found) == 3:
        return found
    column = mapping.get("currency")
    values = {str(v).strip() for v in raw[column]} - {"", "--"} if column else set()
    if len(values) > 1:
        raise ValueError(t("У звіті кілька валют: вивантаж кожну окремо.",
                           "The report mixes currencies: export each one separately."))
    return values.pop() if values else ""


def prepare(raw: pd.DataFrame, mapping: dict) -> pd.DataFrame:
    """Приводить вивантаження будь-якої платформи до одного рядка на оголошення."""
    missing = [t(*FIELDS[f]) for f in REQUIRED if not mapping.get(f)]
    if missing:
        raise ValueError(t("Не знайдено колонки: ", "Missing columns: ") + ", ".join(missing))
    is_total = raw.apply(lambda r: any(TOTAL_ROW.match(str(v).strip()) for v in r), axis=1)
    raw_rows = raw[~is_total] if len(raw) else raw
    df = pd.DataFrame({f: raw_rows[col] for f, col in mapping.items() if col and f != "currency"})
    keys = [k for k in ("campaign", "adset", "ad") if k in df]
    for k in keys:
        df[k] = df[k].str.strip()
    df = df[~df["campaign"].isin(["", "--"])].copy()  # підсумкові рядки не мають назви
    if df.empty:
        raise ValueError(t("У файлі немає рядків із назвою кампанії.", "No rows with a campaign name in the file."))
    comma_is_thousands = raw.attrs.get("sep", ",") != ";"
    for f in df.columns.difference(keys):
        if comma_is_thousands:
            df[f] = df[f].map(lambda v: v.replace(",", "") if THOUSANDS.match(v.strip()) else v)
        df[f] = df[f].map(to_number)
    if "leads" not in df:
        df["leads"] = 0.0
    sums = ("spend", "impressions", "clicks", "leads", "video_views", "viewable")
    agg = {f: "sum" for f in sums if f in df}
    # Охоплення по днях не додається, тому для частоти беремо найбільше значення рядка.
    if "frequency" not in df and "reach" in df:
        df["frequency"] = (df["impressions"] / df["reach"].where(df["reach"] > 0)).fillna(0)
    if "frequency" in df:
        agg["frequency"] = "max"
    if "reach" in df:
        agg["reach"] = "max"
    return df.groupby(keys, as_index=False, sort=False).agg(agg)


# -------------------------------------------------------------- вердикти ---
def _ratio(a: float, b: float, k: float = 1.0):
    return a / b * k if b else None


def averages(df: pd.DataFrame) -> dict:
    spend, leads = float(df["spend"].sum()), float(df["leads"].sum())
    clicks, impressions = float(df["clicks"].sum()), float(df["impressions"].sum())
    return {
        "spend": spend, "leads": leads, "clicks": clicks, "impressions": impressions,
        "cpl": _ratio(spend, leads), "ctr": _ratio(clicks, impressions, 100),
        "cpc": _ratio(spend, clicks), "cpm": _ratio(spend, impressions, 1000),
        "cr": _ratio(leads, clicks, 100),
        "video_views": float(df["video_views"].sum()) if "video_views" in df else None,
        "viewable": float(df["viewable"].sum()) if "viewable" in df else None,
    }


def judge(row: dict, avg: dict, money: str = "") -> tuple[str, list[str]]:
    spend, leads, clicks = row["spend"], row["leads"], row["clicks"]
    cpl = _ratio(spend, leads)
    ctr = _ratio(clicks, row["impressions"], 100)
    cr = _ratio(leads, clicks, 100)
    freq = row.get("frequency") or 0
    unit = f" {money}" if money else ""
    mean = avg["cpl"]

    if mean is None:
        verdict, why = WAIT, [t("У звіті немає жодної конверсії, тож порівняти ціну результату неможливо.",
                                "The report has no conversions, so cost per result cannot be compared.")]
    elif leads == 0:
        if spend >= SPEND_WITHOUT * mean:
            verdict, why = STOP, [t(f"Витрачено {spend:.2f}{unit} без жодної конверсії.",
                                    f"Spent {spend:.2f}{unit} with no conversions.")]
        else:
            verdict, why = WAIT, [t("Конверсій ще немає, але й витрати замалі для висновку.",
                                    "No conversions yet, but spend is too low to judge.")]
    elif leads < MIN_CONVERSIONS and spend < SPEND_TO_JUDGE * mean:
        verdict, why = WAIT, [t(f"Конверсій лише {leads:g}: ціна {cpl:.2f}{unit} поки випадкова.",
                                f"Only {leads:g} conversions: the cost of {cpl:.2f}{unit} may be chance.")]
    else:
        price_uk, price_en = f"Конверсія коштує {cpl:.2f}{unit}", f"A conversion costs {cpl:.2f}{unit}"
        average = f"{mean:.2f}{unit}"
        if cpl <= mean:
            verdict, why = SCALE, [t(f"{price_uk} — не дорожче середнього {average}.",
                                     f"{price_en}, not above the average of {average}.")]
        elif cpl <= mean * STOP_ABOVE:
            verdict, why = OPTIMIZE, [t(f"{price_uk} — дорожче середнього {average}.",
                                        f"{price_en}, above the average of {average}.")]
        else:
            verdict, why = STOP, [t(f"{price_uk} — набагато дорожче середнього {average}.",
                                    f"{price_en}, far above the average of {average}.")]

    if freq > MAX_FREQUENCY:
        why.append(t(f"Одна людина бачила рекламу {freq:.1f} раза: вона набридає, потрібен новий креатив.",
                     f"Each person saw the ad {freq:.1f} times: it is wearing out, try a new creative."))
        if verdict == SCALE:
            verdict = OPTIMIZE
    if row["impressions"] >= 1000 and avg["ctr"] and ctr < avg["ctr"] * WEAK_SHARE:
        why.append(t(f"Клікають рідко: CTR {ctr:.2f}% проти {avg['ctr']:.2f}% у середньому.",
                     f"Few clicks: CTR {ctr:.2f}% vs {avg['ctr']:.2f}% on average."))
    if clicks >= 100 and avg["cr"] and cr < avg["cr"] * WEAK_SHARE:
        why.append(t(f"Після кліку мало дій: {cr:.1f}% проти {avg['cr']:.1f}%. Перевір сайт або форму.",
                     f"Few actions after the click: {cr:.1f}% vs {avg['cr']:.1f}%. Check the page or form."))
    return verdict, why


def analyze(df: pd.DataFrame, money: str = "") -> pd.DataFrame:
    avg = averages(df)
    rows = []
    for row in df.to_dict("records"):
        verdict, why = judge(row, avg, money)
        rows.append({
            **row,
            "ctr": _ratio(row["clicks"], row["impressions"], 100),
            "cpc": _ratio(row["spend"], row["clicks"]),
            "cpm": _ratio(row["spend"], row["impressions"], 1000),
            "cr": _ratio(row["leads"], row["clicks"], 100),
            "cpl": _ratio(row["spend"], row["leads"]),
            "verdict": verdict,
            "why": " ".join(why),
        })
    return pd.DataFrame(rows).sort_values("spend", ascending=False, ignore_index=True)


def totals(result: pd.DataFrame) -> dict:
    return {**averages(result),
            "stop_spend": float(result.loc[result["verdict"] == STOP, "spend"].sum())}
