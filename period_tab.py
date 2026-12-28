"""Two-period comparison in the existing AdProfit interface."""

import os
from dataclasses import dataclass
from pathlib import Path

import pandas as pd
import requests
import streamlit as st

from i18n import t
from period_metrics import InvalidCSV, MAX_BYTES, compare_pair

DEMO_PAIR = Path(__file__).parent / "demo" / "period_pair"
CURRENCIES = ("USD", "EUR", "UAH", "PLN", "GBP", "CAD")


@dataclass
class ComparisonResult:
    report: dict
    via_http: bool = False
    execution_id: str = ""


def request_comparison(previous, current, currency):
    endpoint = os.getenv("ADPROFIT_COMPARE_URL")
    if not endpoint:
        return ComparisonResult(compare_pair(previous, current, currency))
    response = requests.post(
        endpoint, data={"currency": currency, "lang": t("uk", "en")}, files={
            "previous": ("previous.csv", previous, "text/csv"),
            "current": ("current.csv", current, "text/csv"),
        }, timeout=(3, 15))
    if response.status_code == 422:
        detail = response.json().get("detail")
        if isinstance(detail, dict) and isinstance(detail.get("message"), str):
            raise ValueError(detail["message"])
    response.raise_for_status()
    execution_id = response.headers.get("X-AdProfit-Execution-ID", "")
    return ComparisonResult(response.json(), via_http=True, execution_id=execution_id)


def metric_specs(currency):
    return {
        "spend": (t("Витрати", "Spend"), " " + currency, 2),
        "impressions": (t("Покази", "Impressions"), "", 0),
        "clicks": (t("Кліки", "Clicks"), "", 0),
        "ctr": ("CTR", "%", 2),
        "cpc": ("CPC", f" {currency}", 2),
    }


def metric_row(item, metric, specs):
    _, unit, precision = specs[metric]
    change_key = "ctr_pp" if metric == "ctr" else metric
    change_unit = t(" в. п.", " pp") if metric == "ctr" else unit

    def fmt(value, suffix, signed=False):
        if value is None:
            return "—"
        sign = "+" if signed and value != 0 else ""
        return f"{value:{sign},.{precision}f}".replace(",", " ") + suffix

    row = {
        t("Минулий період", "Previous"): fmt(item["previous"][metric], unit),
        t("Поточний період", "Current"): fmt(item["current"][metric], unit),
        t("Зміна", "Change"): fmt(item["change"][change_key], change_unit, signed=True),
    }
    if metric in ("spend", "cpc"):
        row[t("Зміна, %", "Change, %")] = fmt(item["change"][f"{metric}_pct"], "%", signed=True)
    return row


def show_report(result):
    route = "Streamlit"
    if result.execution_id:
        route = f"Streamlit → n8n → FastAPI · {t('запуск', 'execution')} #{result.execution_id}"
    elif result.via_http:
        route = "Streamlit → HTTP API"
    st.caption(f"{t('Маршрут розрахунку', 'Comparison route')} · {route}")

    report = result.report
    specs = metric_specs(report["currency"])
    st.subheader(t("Підсумок акаунта", "Account overview"))
    label = t("Показник", "Metric")
    summary = [{label: specs[metric][0], **metric_row(report["account"], metric, specs)}
               for metric in specs]
    relative = t("Зміна, %", "Change, %")
    frame = pd.DataFrame(summary).fillna("—")
    st.dataframe(frame, column_order=[label, t("Минулий період", "Previous"),
                                     t("Поточний період", "Current"), t("Зміна", "Change"), relative],
                 hide_index=True, width="stretch")

    st.subheader(t("Кампанії", "Campaigns"))
    metric = st.selectbox(label, list(specs), format_func=lambda key: specs[key][0], key="period_metric")
    names = {"new": t("Нова", "New"), "removed": t("Зникла", "Removed"), "existing": "—"}
    campaigns = [{t("Кампанія", "Campaign"): item["campaign"],
                  t("Статус", "Status"): names[item["status"]],
                  **metric_row(item, metric, specs)} for item in report["campaigns"]]
    st.dataframe(campaigns, hide_index=True, width="stretch")


def period_comparison():
    st.header(t("Порівняння двох періодів", "Compare two periods"))
    st.caption(t("Два CSV з одного акаунта і в одній валюті. Стовпці: campaign, impressions, clicks, spend.",
                 "Two CSVs from the same account and currency. Columns: campaign, impressions, clicks, spend."))
    with st.form("period_pair"):
        previous_col, current_col = st.columns(2)
        previous = previous_col.file_uploader(t("Минулий період", "Previous period"), type="csv",
                                              key="period_previous")
        current = current_col.file_uploader(t("Поточний період", "Current period"), type="csv",
                                            key="period_current")
        currency = st.selectbox(t("Валюта звіту", "Report currency"), CURRENCIES)
        st.caption(t("UTF-8 · до 512 КіБ на файл", "UTF-8 · up to 512 KiB per file"))
        submit = st.form_submit_button(t("Порівняти", "Compare"), type="primary")
        demo = st.form_submit_button(t("Показати приклад CSV", "Try sample CSVs"))

    if submit or demo:
        st.session_state.pop("period_comparison_result", None)
        try:
            if demo:
                st.session_state["period_comparison_result"] = request_comparison(
                    (DEMO_PAIR / "previous.csv").read_bytes(),
                    (DEMO_PAIR / "current.csv").read_bytes(), "USD")
            elif previous is None or current is None:
                st.error(t("Додайте обидва CSV.", "Upload both CSV files."))
            else:
                for file, period in ((previous, "previous"), (current, "current")):
                    if file.size > MAX_BYTES:
                        raise InvalidCSV(period, t("розмір перевищує 512 КіБ", "file exceeds 512 KiB"))
                st.session_state["period_comparison_result"] = request_comparison(
                    previous.getvalue(), current.getvalue(), currency)
        except requests.RequestException:
            st.error(t("Сервіс порівняння тимчасово недоступний.", "The comparison service is unavailable."))
        except ValueError as exc:
            st.error(str(exc))
    if result := st.session_state.get("period_comparison_result"):
        show_report(result)
