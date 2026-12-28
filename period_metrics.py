import csv
import io
import re
from dataclasses import dataclass
from decimal import Decimal

from core import _ratio
from i18n import t

MAX_BYTES = 512 * 1024
FIELDS = ("campaign", "impressions", "clicks", "spend")
PERIOD_LABELS = {"previous": ("минулий", "previous"), "current": ("поточний", "current")}
COUNT = re.compile(r"[0-9]{1,12}")
MONEY = re.compile(r"[0-9]{1,12}(?:\.[0-9]{1,6})?")


class InvalidCSV(ValueError):
    def __init__(self, period, reason, row=None, field=None):
        self.details = {"period": period, "row": row, "field": field, "reason": reason}
        location = f", {t('рядок', 'line')} {row}" if row is not None else ""
        location += f", {t('поле', 'field')} {field}" if field else ""
        super().__init__(f"CSV ({t(*PERIOD_LABELS[period])}{location}) — {reason}")


@dataclass(frozen=True)
class Totals:
    impressions: int = 0
    clicks: int = 0
    spend: Decimal = Decimal(0)

    def __add__(self, other):
        return Totals(self.impressions + other.impressions,
                      self.clicks + other.clicks, self.spend + other.spend)

    def metrics(self):
        return {
            "impressions": self.impressions,
            "clicks": self.clicks,
            "spend": self.spend,
            "ctr": _ratio(Decimal(self.clicks), self.impressions, 100),
            "cpc": _ratio(self.spend, self.clicks, 1),
        }


def parse_csv(data, period):
    if len(data) > MAX_BYTES:
        raise InvalidCSV(period, t("розмір перевищує 512 КіБ", "file exceeds 512 KiB"))
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise InvalidCSV(period, t("очікується UTF-8 або UTF-8 BOM", "use UTF-8 or UTF-8 BOM")) from exc
    if not text.strip():
        raise InvalidCSV(period, t("файл порожній", "file is empty"))

    reader = csv.reader(io.StringIO(text, newline=""), strict=True)
    campaigns = {}
    try:
        header = next(reader, [])
        if len(header) != len(FIELDS) or set(header) != set(FIELDS):
            raise InvalidCSV(period, t("очікуються campaign, impressions, clicks, spend через кому",
                                       "expected comma-delimited campaign, impressions, clicks, spend"), 1)
        indices = [header.index(field) for field in FIELDS]
        while True:
            line = reader.line_num + 1
            row = next(reader, None)
            if row is None:
                break
            if not row:
                continue
            if len(row) != len(FIELDS):
                raise InvalidCSV(period, t("очікуються чотири поля через кому",
                                           "expected four comma-delimited fields"), line)
            name, impressions, clicks, spend = (row[i].strip() for i in indices)
            if not name or not name.isprintable() or len(name) > 160:
                raise InvalidCSV(period, t("потрібно від 1 до 160 друкованих символів",
                                           "use 1 to 160 printable characters"), line, "campaign")
            for field, value in (("impressions", impressions), ("clicks", clicks)):
                if not COUNT.fullmatch(value):
                    raise InvalidCSV(period, t("очікується невід’ємне ціле до 12 цифр",
                                               "use a non-negative integer up to 12 digits"), line, field)
            if not MONEY.fullmatch(spend):
                raise InvalidCSV(period, t("очікується невід’ємне число, до 12 цифр до крапки й 6 після",
                                           "use a non-negative number, up to 12 digits before and 6 after the point"),
                                 line, "spend")
            campaigns[name] = campaigns.get(name, Totals()) + Totals(
                int(impressions), int(clicks), Decimal(spend))
    except csv.Error as exc:
        raise InvalidCSV(period, t("не вдалося прочитати CSV", "could not read CSV"), reader.line_num or 1) from exc
    if not campaigns:
        raise InvalidCSV(period, t("немає рядків із даними", "no data rows"))
    return campaigns


def changes(previous, current):
    result = {}
    for metric, old in previous.items():
        new = current[metric]
        diff = None if old is None or new is None else new - old
        result["ctr_pp" if metric == "ctr" else metric] = diff
        if metric in ("spend", "cpc"):
            result[f"{metric}_pct"] = _ratio(diff, old, 100) if diff is not None else None
    return result


def compare(previous, current, currency):
    def comparison(old, new):
        before, after = old.metrics(), new.metrics()
        return {"previous": before, "current": after, "change": changes(before, after)}

    campaigns = []
    for name in sorted(previous.keys() | current.keys()):
        status = "new" if name not in previous else "removed" if name not in current else "existing"
        campaigns.append({"campaign": name, "status": status, **comparison(
            previous.get(name, Totals()), current.get(name, Totals()))})
    return {
        "currency": currency,
        "account": comparison(sum(previous.values(), Totals()), sum(current.values(), Totals())),
        "campaigns": campaigns,
    }


def compare_pair(previous, current, currency):
    return compare(parse_csv(previous, "previous"), parse_csv(current, "current"), currency)
