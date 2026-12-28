import re
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

import ai
import compare
import core
import i18n
import pdf_report

HERE = Path(__file__).parent


AVG = {"cpl": 10, "ctr": 2.0, "cr": 5.0}


def row(spend, leads, clicks=200, impressions=10000, frequency=1.5):
    return dict(spend=spend, leads=leads, clicks=clicks, impressions=impressions, frequency=frequency)


@pytest.mark.parametrize("data,expected", [
    (row(80, 10), core.SCALE),
    (row(80, 10, frequency=4), core.OPTIMIZE),
    (row(120, 10), core.OPTIMIZE),
    (row(200, 10), core.STOP),
    (row(25, 0), core.STOP),
    (row(15, 0), core.WAIT),
    (row(12, 1), core.WAIT),
    (row(40, 1), core.WAIT),
    (row(60, 1), core.STOP),
])
def test_verdicts(data, expected):
    assert core.judge(data, AVG)[0] == expected


def test_report_without_conversions():
    assert core.judge(row(500, 0), {**AVG, "cpl": None, "cr": 0})[0] == core.WAIT


@pytest.mark.parametrize("text,value", [
    ("1,234.50", 1234.5), ("1 234,50", 1234.5), ("1.234,50", 1234.5), ("", 0), ("1,234,567", 1234567),
])
def test_numbers(text, value):
    assert core.to_number(text) == value


@pytest.mark.parametrize("bad", ["abc", "-5", "nan", "inf"])
def test_bad_numbers(bad):
    with pytest.raises(ValueError):
        core.to_number(bad)


def test_localized_export_totals_row_and_daily_rows():
    text = ("Название кампании;Потраченная сумма (UAH);Показы;Охват;Клики по ссылке;Результаты\n"
            ";300;3000;;60;6\n"
            "A;100,5;1000;500;20;2\n"
            "A;100;1000;800;20;2\n")
    raw = core.read_csv(text.encode("cp1251"))
    mapping = core.guess_mapping(raw.columns)
    df = core.prepare(raw, mapping)
    assert core.currency_of(mapping["spend"]) == "UAH"
    assert len(df) == 1 and df.loc[0, "spend"] == 200.5 and df.loc[0, "frequency"] == 2


def test_missing_column_and_empty_file():
    with pytest.raises(ValueError):
        core.prepare(core.read_csv(b"Campaign name\nA\n"), {"campaign": "Campaign name"})
    with pytest.raises(ValueError):
        core.read_csv(b"")


def load(name):
    raw = core.read_csv((HERE / "demo" / name).read_bytes())
    mapping = core.guess_mapping(raw.columns)
    return raw, mapping, core.prepare(raw, mapping)


@pytest.mark.parametrize("name,platform,rows", [
    ("meta_ads_report.csv", "Meta Ads", 6), ("google_ads_report.csv", "Google Ads", 6),
    ("tiktok_ads_report.csv", "TikTok Ads", 5), ("dv360_report.csv", "DV360", 5),
])
def test_platform_samples(name, platform, rows):
    raw, mapping, df = load(name)
    assert core.detect_platform(raw.columns) == platform
    assert core.currency_from(raw, mapping) == "USD"
    assert len(df) == rows and df["leads"].sum() > 0
    assert {core.SCALE, core.STOP} <= set(core.analyze(df)["verdict"])


@pytest.mark.parametrize("path", sorted((HERE / "demo").glob("*.csv")), ids=lambda p: p.stem)
def test_excel_matches_csv(path):
    results = []
    for file in (path, path.with_suffix(".xlsx")):
        raw = core.read_report(file.read_bytes())
        results.append(core.prepare(raw, core.guess_mapping(raw.columns)))
    assert results[0].equals(results[1])


@pytest.mark.parametrize("data", [b"PK broken", b"\xd0\xcf\x11\xe0 old xls"])
def test_bad_excel(data):
    with pytest.raises(ValueError):
        core.read_report(data)


def test_google_thousands_and_total_row():
    _, _, df = load("google_ads_report.csv")
    assert df["impressions"].max() > 10000
    assert not df["campaign"].str.startswith("Total").any()


def test_ai_call_is_mocked(monkeypatch):
    class Reply:
        status_code = 200

        def json(self):
            return {"choices": [{"message": {"content": "ok"}}]}

    monkeypatch.setattr(ai.requests, "post", lambda *a, **k: Reply())
    assert ai.explain("test-key", "prompt") == "ok"
    with pytest.raises(ValueError):
        ai.explain("", "prompt")


def test_app_renders():
    app = AppTest.from_file(str(HERE / "app.py"), default_timeout=30).run()
    assert not app.exception and not app.error
    assert [t.label for t in app.tabs] == ["Головна", "Аналіз кампанії", "Порівняння CSV"]


@pytest.mark.parametrize("status,ok", [(200, True), (400, False)])
def test_connection_button(monkeypatch, status, ok):
    class Reply:
        status_code = status

        def json(self):
            return {"choices": [{"message": {"content": "ок"}}]}

    monkeypatch.setattr("requests.post", lambda *a, **k: Reply())
    app = AppTest.from_file(str(HERE / "app.py"), default_timeout=30).run()
    app.text_input[0].set_value("test-key")
    next(b for b in app.button if b.label == "Перевірити підключення").click().run()
    assert not app.exception
    assert bool(app.success) is ok and bool(app.error) is not ok


@pytest.mark.parametrize("path", sorted((HERE / "demo").glob("*.csv")), ids=lambda p: p.stem)
def test_report_view_keeps_all_columns(path):
    raw = core.read_report(path.read_bytes())
    view = core.as_report(raw)
    assert list(view.columns) == list(raw.columns) and len(view) == len(raw)
    shows = next(c for c in view.columns if c in ("Impressions", "Impr."))
    assert view[shows].dtype.kind in "if"


def test_english_mode():
    app = AppTest.from_file(str(HERE / "app.py"), default_timeout=30)
    app.session_state["lang"] = "EN"
    app.run()
    assert not app.exception
    assert [tab.label for tab in app.tabs] == ["Home", "Campaign analysis", "Compare CSVs"]
    page = " ".join(m.value for m in app.markdown if "<style>" not in m.value)
    assert not re.search("[А-Яа-яІіЇїЄє]", page)


def test_english_verdicts_errors_and_prompt():
    i18n.set_lang("en")
    try:
        _, _, df = load("meta_ads_report.csv")
        result = core.analyze(df, "USD")
        prompt = ai.build_prompt(result, core.totals(result), "Meta Ads", "USD")
        assert "What to do this week" in prompt and ",Scale" in prompt
        assert result["why"].str.startswith(("A conversion", "Spent", "Only", "No ")).all()
        with pytest.raises(ValueError, match="empty"):
            core.read_csv(b"")
    finally:
        i18n.set_lang("uk")


def test_compare_periods():
    now, before = core.analyze(load("meta_ads_report.csv")[2]), core.analyze(load("meta_ads_report_previous.csv")[2])
    total = compare.totals(now, before)
    assert total["spend"][2] > 0
    rows = {r["name"].split(" / ")[-1]: r for r in compare.by_ad(now, before)}
    assert rows["Фото до/після"]["status"] == "Гірше" and "CTR" in rows["Фото до/після"]["why"]
    assert rows["Банер"]["status"] == "Нове" and rows["Фото клініки"]["status"] == "Зупинене"
    assert "→" in compare.summary_text(total)


def test_pdf_report_has_pages():
    groups = [("Вимкнути", "#c93636", [("Кампанія " * 20, "Пояснення " * 30)] * 25)]
    data = pdf_report.build("Meta Ads", [("Витрати", "1,586")] * 9, groups, "A: 1 → 2", "**Заголовок**\n- крок")
    assert data.startswith(b"%PDF") and data.count(b"/Type /Page\n") + data.count(b"/Type /Page ") >= 2


def test_example_button():
    app = AppTest.from_file(str(HERE / "app.py"), default_timeout=30).run()
    next(b for b in app.button if b.label == "Подивитись на прикладі").click().run()
    assert not app.exception and not app.error
    assert any(h.value.startswith("Порівняння") for h in app.subheader) and len(app.metric) > 4
    next(b for b in app.button if b.label == "Закрити приклад").click().run()
    assert not app.metric


def test_published_site_needs_the_link():
    source = (HERE / "app.py").read_text(encoding="utf-8")
    assert "GEMINI_API_KEY" not in source and "st.secrets" not in source
    body = source[source.index("ACCESS_HASH = "):source.index("if not st.session_state.get(\"access\")")]
    scope = {}
    exec("import hashlib, hmac" + chr(10) + "from urllib.parse import urlparse" + chr(10) + body, scope)
    assert scope["allowed"]("http://localhost:8518/", "")
    assert not scope["allowed"]("https://adprofit-ai.streamlit.app/", "wrong")


def test_period_pair_demo(monkeypatch):
    monkeypatch.delenv("ADPROFIT_COMPARE_URL", raising=False)
    app = AppTest.from_file(str(HERE / "app.py"), default_timeout=30).run()
    next(b for b in app.button if b.label == "Показати приклад CSV").click().run()
    assert not app.exception and not app.error
    assert any(c.value == "Маршрут розрахунку · Streamlit" for c in app.caption)
    assert app.dataframe[0].value.iloc[0]["Поточний період"] == "130.00 USD"
    assert app.dataframe[1].value.set_index("Кампанія").loc["Launch", "Статус"] == "Нова"
    assert app.dataframe[1].value.set_index("Кампанія").loc["Legacy", "Статус"] == "Зникла"


def test_period_pair_n8n_execution_marker(monkeypatch):
    from types import SimpleNamespace

    from period_metrics import compare_pair

    def post(url, *, data, files, timeout):
        assert url == "http://localhost:5678/webhook/adprofit-compare"
        report = compare_pair(files["previous"][1], files["current"][1], data["currency"])
        return SimpleNamespace(status_code=200, headers={"X-AdProfit-Execution-ID": "42"},
                               raise_for_status=lambda: None, json=lambda: report)

    monkeypatch.setenv("ADPROFIT_COMPARE_URL", "http://localhost:5678/webhook/adprofit-compare")
    monkeypatch.setattr("period_tab.requests.post", post)
    app = AppTest.from_file(str(HERE / "app.py"), default_timeout=30).run()
    next(b for b in app.button if b.label == "Показати приклад CSV").click().run()
    assert not app.exception and not app.error
    assert any(c.value == "Маршрут розрахунку · Streamlit → n8n → FastAPI · запуск #42" for c in app.caption)


def test_period_pair_validation_and_undefined_metrics():
    from period_metrics import InvalidCSV, compare_pair

    fixtures = HERE / "demo" / "period_pair"
    previous = (fixtures / "previous.csv").read_bytes()
    current = (fixtures / "current.csv").read_bytes()
    result = compare_pair(previous, current, "USD")
    assert float(result["account"]["change"]["ctr_pp"]) == pytest.approx(4 / 3)
    assert float(result["account"]["change"]["cpc_pct"]) == pytest.approx(-310 / 7)
    silent = next(row for row in result["campaigns"] if row["campaign"] == "Silent")
    assert silent["current"]["ctr"] is None and silent["current"]["cpc"] is None
    with pytest.raises(InvalidCSV) as error:
        compare_pair(previous, current.replace(b"90.00", b"-90.00"), "USD")
    assert (error.value.details["period"], error.value.details["row"], error.value.details["field"]) == (
        "current", 2, "spend")
