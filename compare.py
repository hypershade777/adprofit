"""Порівняння двох періодів одного кабінету: що стало краще, гірше й чому."""
from __future__ import annotations

import pandas as pd

import core
from i18n import t

NOTICEABLE = 0.15  # зміна менша за 15% — вважаємо, що без змін
KEYS = ("campaign", "adset", "ad")
TOTALS = ("spend", "leads", "cpl", "ctr", "cpc", "cpm", "cr")


def change(now, before):
    """Відносна зміна або None, якщо порівнювати нема з чим."""
    if now is None or before is None or not before or pd.isna(now) or pd.isna(before):
        return None
    return now / before - 1


def totals(now: pd.DataFrame, before: pd.DataFrame) -> dict:
    a, b = core.averages(now), core.averages(before)
    return {key: (a[key], b[key], change(a[key], b[key])) for key in TOTALS}


def _causes(now: dict, before: dict) -> str:
    found = []
    for key, bad_direction, uk, en in (("cpm", 1, "подорожчали покази (CPM)", "impressions got pricier (CPM)"),
                                       ("ctr", -1, "рідше клікають (CTR)", "fewer people click (CTR)"),
                                       ("cr", -1, "менше дій після кліку", "fewer actions after the click")):
        diff = change(now[key], before[key])
        if diff is not None and diff * bad_direction > NOTICEABLE:
            found.append(f"{t(uk, en)} {diff * 100:+.0f}%")
    return ", ".join(found)


def _status(now: dict | None, before: dict | None) -> tuple[str, str]:
    if before is None:
        return t("Нове", "New"), ""
    if now is None:
        return t("Зупинене", "Stopped"), ""
    if max(now["leads"], before["leads"]) < core.MIN_CONVERSIONS:
        return t("Мало даних", "Not enough data"), ""
    if not now["leads"]:
        return t("Гірше", "Worse"), _causes(now, before)
    if not before["leads"]:
        return t("Краще", "Better"), ""
    diff = change(now["cpl"], before["cpl"])
    if diff > NOTICEABLE:
        return t("Гірше", "Worse"), _causes(now, before)
    if diff < -NOTICEABLE:
        return t("Краще", "Better"), ""
    return t("Без змін", "No change"), ""


def by_ad(now: pd.DataFrame, before: pd.DataFrame) -> list[dict]:
    """Один запис на оголошення; спершу ті, де витрати найбільші."""
    keys = [k for k in KEYS if k in now and k in before]

    def index(frame):
        # analyze() рахує похідні метрики; тут вони потрібні після зведення за спільними ключами
        grouped = frame.groupby(keys, as_index=False, sort=False)[["spend", "impressions", "clicks", "leads"]].sum()
        return {tuple(r[k] for k in keys): r for r in core.analyze(grouped).to_dict("records")}

    current, previous = index(now), index(before)
    rows = []
    for key in {**current, **previous}:
        a, b = current.get(key), previous.get(key)
        status, why = _status(a, b)
        cpl_now = a["cpl"] if a and a["leads"] else None
        cpl_before = b["cpl"] if b and b["leads"] else None
        rows.append({
            "name": " / ".join(v for v in key if v), "status": status, "why": why,
            "spend_before": b["spend"] if b else 0.0, "spend": a["spend"] if a else 0.0,
            "leads_before": b["leads"] if b else 0.0, "leads": a["leads"] if a else 0.0,
            "cpl_before": cpl_before, "cpl": cpl_now, "cpl_change": change(cpl_now, cpl_before),
        })
    return sorted(rows, key=lambda r: -max(r["spend"], r["spend_before"]))


def summary_text(total: dict) -> str:
    """Коротко для ШІ та PDF."""
    names = {"spend": t("Витрати", "Spend"), "leads": t("Конверсії", "Conversions"),
             "cpl": t("Ціна конверсії", "Cost per conversion"), "ctr": "CTR", "cpm": "CPM"}
    lines = []
    for key, name in names.items():
        now, before, diff = total[key]
        if now is None or before is None:
            continue
        tail = f" ({diff * 100:+.0f}%)" if diff is not None else ""
        lines.append(f"{name}: {before:,.2f} → {now:,.2f}{tail}")
    return "\n".join(lines)
