import hashlib
import hmac
import html
from urllib.parse import urlparse
from pathlib import Path

import pandas as pd
import streamlit as st

import ai
import background
import brand
import compare
import core
import pdf_report
from period_tab import period_comparison
import tables
from i18n import set_lang, t

DEMO = Path(__file__).parent / "demo"

set_lang("en" if st.session_state.get("lang") == "EN" else "uk")
# вердикт: (колір, світлий фон, заголовок). Порядок = порядок дій.
VERDICTS = {
    core.STOP: ("#c93636", "#fdeeee", t("Вимкнути", "Turn off")),
    core.OPTIMIZE: ("#a86e00", "#fdf4df", t("Доробити", "Improve")),
    core.SCALE: ("#157a4c", "#e7f5ee", t("Масштабувати", "Scale")),
    core.WAIT: ("#5f6a7d", "#eef0f4", t("Зачекати: мало даних", "Wait: not enough data")),
}

st.set_page_config(page_title=t("AdProfit — аналіз рекламного звіту", "AdProfit — ad report analysis"),
                   page_icon=brand.favicon(), layout="centered")

# Сайт відкривається лише за посиланням із ?k=…; тут зберігається тільки хеш. Локально відкритий.
ACCESS_HASH = "96d36d3750b0f92851d819c1fd71f8744332cb9d9fcc3d8daedecc6eb9f3e870"


def allowed(url: str, given: str) -> bool:
    if urlparse(url or "").hostname in (None, "localhost", "127.0.0.1"):
        return True
    return hmac.compare_digest(hashlib.sha256(given.encode()).hexdigest(), ACCESS_HASH)


if not st.session_state.get("access"):
    if not allowed(st.context.url, str(st.query_params.get("k", ""))):
        st.title("AdProfit")
        st.write("Доступ лише за посиланням-запрошенням. Відкрий надіслане посилання повністю.")
        st.stop()
    st.session_state["access"] = True
st.html(background.HTML, unsafe_allow_javascript=True)
st.markdown("""
<style>
.block-container {max-width: 960px; padding-top: 2.5rem;}
header[data-testid="stHeader"] {background: transparent;}
[data-testid="stVerticalBlockBorderWrapper"], [data-testid="stMetric"], [data-testid="stExpander"] {background: #fff;}
[data-testid="stMetricValue"] {font-size: 1.5rem;}
.brand {font-size: 2.2rem !important; line-height: 1.15; font-weight: 700; margin: 0;}
.masthead {display: flex; align-items: center; gap: 1.1rem;}
.logo {width: 68px; height: 68px; border-radius: 16px; box-shadow: 0 10px 26px rgba(36,87,214,.3);}
@media (max-width: 640px) {.logo {width: 56px; height: 56px; border-radius: 13px;}}
.sub {color: #6b7385; margin: 0 0 1rem;}
.stTabs [role="tablist"] {gap: .6rem; border: 0; padding: .35rem 0 .6rem;}
.stTabs [role="tab"] {height: auto; padding: .45rem 1.1rem; border-radius: 10px; border: 1.5px solid #cfdcfa;
  background: #fff; transition: all .15s;}
.stTabs [role="tab"] p {font-size: 1.05rem; font-weight: 600;}
.stTabs [role="tab"]:hover {border-color: #2457d6;}
.stTabs [role="tab"][aria-selected="true"] {background: #2457d6; border-color: #2457d6;
  box-shadow: 0 6px 18px rgba(36,87,214,.28);}
.stTabs [role="tab"][aria-selected="true"] p {color: #fff;}
.stTabs [data-baseweb="tab-highlight"], .stTabs [data-baseweb="tab-border"],
.stTabs .react-aria-SelectionIndicator {display: none;}
[data-testid="stMetric"], [data-testid="stExpander"] details, [data-testid="stDataFrame"],
[data-testid="stFileUploaderDropzone"], [data-testid="stVegaLiteChart"]
  {border: 1.5px solid #93c5fd !important; border-radius: 12px;}
[data-testid="stDataFrame"], [data-testid="stVegaLiteChart"] {background: #fff; overflow: hidden;}
.vlist {background: #fff; border: 2px solid #93c5fd; border-radius: 16px; margin-bottom: .9rem;
        box-shadow: 0 8px 26px rgba(59,130,246,.18); overflow: hidden;}
.vhead {display: flex; align-items: center; gap: .6rem; padding: .75rem 1.1rem; background: #eaf3ff;
        border-bottom: 1.5px solid #bfdbfe;}
.pill {font-size: .72rem; font-weight: 700; letter-spacing: .07em; text-transform: uppercase;
       padding: .28rem .7rem; border-radius: 6px;}
.vhead small {color: #8a93a6;}
.vrow {display: flex; justify-content: space-between; gap: 1.25rem; padding: .9rem 1.1rem;}
.vrow + .vrow {border-top: 1.5px solid #cfe3ff;}
.vrow:hover {background: #f8faff;}
.vrow .path {display: block; color: #8a93a6; font-size: .78rem; margin-bottom: .1rem;}
.vrow b {display: block; font-size: 1rem; margin-bottom: .25rem;}
.vrow .why {display: block; color: #5a6274; font-size: .87rem; line-height: 1.5;}
.vnum {text-align: right; white-space: nowrap;}
.vnum strong {display: block; font-size: 1.2rem; font-variant-numeric: tabular-nums;}
.vnum span {display: block; color: #8a93a6; font-size: .75rem;}
.glass {position: relative; border: 1.5px solid transparent; border-radius: 16px;
  background: linear-gradient(rgba(255,255,255,.9), rgba(255,255,255,.9)) padding-box,
              linear-gradient(135deg, #2457d6, #93c5fd 35%, #dbeafe 62%, #3b82f6) border-box;
  box-shadow: 0 10px 28px rgba(36,87,214,.11); transition: transform .2s, box-shadow .2s;}
.glass:hover {transform: translateY(-3px); box-shadow: 0 16px 38px rgba(36,87,214,.2);}
.glass::after {content: ""; position: absolute; top: -1px; right: 18px; width: 46px; height: 18px;
  background: linear-gradient(135deg, #2457d6cc, #93c5fd66); clip-path: polygon(0 0, 100% 0, 62% 100%, 18% 55%);}
.stApp h3 {font-size: 1.3rem;}
.stApp h4 {font-size: 1.1rem;}
.stApp .hero h2 {font-size: 1.6rem;}
.hero {padding: 1.4rem 1.5rem; margin: .5rem 0 1.5rem;}
.hero h2 {margin: 0 0 .5rem; padding: 0; line-height: 1.25;}
.hero p {color: #4c5568; margin: 0 0 1rem;}
.chips i {display: inline-block; font-style: normal; background: #eef4ff; border: 1px solid #bfd3fb;
          color: #1d4ed8; border-radius: 99px; padding: .2rem .8rem; margin: 0 .4rem .4rem 0; font-size: .85rem;}
.step {display: grid; grid-template-columns: 1fr 1.7fr; gap: 1.25rem; align-items: center;
       padding: 1.25rem; margin-bottom: 1rem;}
.step img {width: 100%; border-radius: 10px; border: 1px solid #d6e2fb;}
.step b, .grid b {display: block; margin-bottom: .35rem;}
.step span, .grid span {color: #5a6274; font-size: .92rem;}
.step em {display: inline-block; font-style: normal; font-weight: 700; color: #fff; background: #2457d6;
          border-radius: 8px; padding: 0 .6rem; margin-bottom: .6rem;}
.grid {display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: .85rem; margin-bottom: 1.5rem;}
.grid > div {padding: 1rem 1.1rem;}
@media (max-width: 640px) {
  .block-container {padding: 2.5rem .9rem;}
  .hero {padding: 1.25rem 1rem;}
  .hero h2 {font-size: 1.35rem;}
  .step {grid-template-columns: 1fr; gap: .75rem; padding: 1rem;}
  .vrow {flex-direction: column; gap: .5rem;}
  .vnum {text-align: left;}
  [data-testid="stHorizontalBlock"]:has([data-testid="stMetric"]) {flex-direction: row; flex-wrap: wrap;}
  [data-testid="stHorizontalBlock"]:has([data-testid="stMetric"]) > div {min-width: calc(50% - .5rem); flex: 1 1 calc(50% - .5rem);}
}
</style>
""", unsafe_allow_html=True)
st.html(f"<style>{tables.CSS}</style>{tables.SCRIPT}", unsafe_allow_javascript=True)
st.markdown('<div class="masthead">' + brand.img_tag() + '<div><p class="brand">AdProfit</p><p class="sub">'
            + t("Аналіз рекламних звітів простою мовою.", "Ad reports explained in plain language.")
            + "</p></div></div>",
            unsafe_allow_html=True)


_, lang_spot, key_spot = st.columns([2, 1, 1])
lang_spot.segmented_control("Language", ["UA", "EN"], default="UA", key="lang",
                            label_visibility="collapsed")
with key_spot.popover("Gemini API", icon=":material/key:", width="stretch"):
    # Підпис і підказка однакові в обох мовах, інакше поле очищається при перемиканні.
    typed = st.text_input("Gemini API key", type="password", placeholder="AIza…", key="gemini_key",
                          autocomplete="off")
    st.caption(t("Ключ живе лише в цій вкладці: після оновлення сторінки його треба вставити знову.",
                 "The key lives only in this tab: after a reload you paste it again."))
    st.caption(t("Безкоштовний ключ: [Google AI Studio](https://aistudio.google.com/apikey). "
                 "У Gemini надсилаються назви кампаній і цифри зі звіту.",
                 "Free key: [Google AI Studio](https://aistudio.google.com/apikey). "
                 "Campaign names and report numbers are sent to Gemini."))
    if st.button(t("Перевірити підключення", "Test connection")):
        try:
            with st.spinner(t("Перевіряю…", "Checking…")):
                ai.explain(typed.strip(), "Reply with one word: ok", waits=())
            st.success(t("Gemini підключений і відповідає.", "Gemini is connected and responding."))
        except ValueError as exc:
            st.error(str(exc))
api_key = typed.strip()  # лише ключ відвідувача: на сервері ключа немає


def home():
    lang = t("uk", "en")
    steps = [
        (t("Завантаж звіт", "Upload a report"),
         t("Відкрий «Аналіз кампанії» й перетягни CSV або Excel з рекламного кабінету.",
           "Open Campaign analysis and drop in a CSV or Excel export from your ad account.")),
        (t("Подивись цифри", "See the numbers"),
         t("Витрати, покази, кліки, CTR, ціна конверсії та весь звіт кольоровою таблицею.",
           "Spend, impressions, clicks, CTR, cost per conversion and the full report as a colour-coded table.")),
        (t("Дій за порадами", "Act on the advice"),
         t("Що вимкнути, доробити чи масштабувати. ШІ пояснить простими словами.",
           "What to turn off, improve or scale. AI explains it in plain words.")),
    ]
    trust = [
        (t("Цифри рахує код", "Code does the maths"),
         t("ШІ лише пояснює готовий результат.", "AI only explains the finished result.")),
        (t("Правила відкриті", "Open rules"),
         t("Видно, чому оголошення отримало такий вердикт.", "You can see why each ad got its verdict.")),
        (t("Тільки потрібні дані", "Only what is needed"),
         t("У Gemini йдуть назви кампаній і метрики, а не весь файл.",
           "Gemini gets campaign names and metrics, not the whole file.")),
    ]
    st.markdown(
        '<div class="glass hero"><h2 class="typed">'
        + "".join(f'<span class="src">{line}</span>' for line in (
            t("Звіт із рекламного кабінету — зрозумілою мовою", "Your ad account report, in plain language"),
            t("Побач, куди йдуть рекламні гроші", "See where your ad money goes"),
            t("Дізнайся, що вимкнути вже сьогодні", "Find out what to turn off today")))
        + '<span class="out"></span>'
        + "</h2><p>"
        + t("Завантаж CSV або Excel і дізнайся, куди йдуть гроші та що з цим робити.",
            "Upload a CSV or Excel file and see where the money goes and what to do about it.")
        + '</p><div class="chips"><i>Meta Ads</i><i>Google Ads</i><i>TikTok Ads</i><i>DV360</i></div></div>'
        + "<h4>" + t("Як це працює", "How it works") + "</h4>"
        + "".join(
            f'<div class="glass step"><div class="step-text"><em>{n}</em><b>{title}</b><span>{text}</span></div>'
            f'<img src="app/static/step{n}_{lang}.webp" alt="{title}" loading="lazy"></div>'
            for n, (title, text) in enumerate(steps, 1))
        + "<h4>" + t("Чому цьому можна довіряти", "Why you can trust it") + "</h4>"
        + '<div class="grid">'
        + "".join(f'<div class="glass"><b>{title}</b><span>{text}</span></div>' for title, text in trust)
        + "</div>",
        unsafe_allow_html=True)


def advice(prompt: str):
    st.subheader(t("Поради від ШІ", "AI advice"))
    if not api_key:
        st.info(t("Натисни «Gemini API» вгорі й встав ключ — поради з'являться тут автоматично.",
                  "Click “Gemini API” at the top and paste your key: advice will appear here."))
        return ""
    # Один запит на звіт і ключ: перемальовування сторінки не витрачає ліміт.
    request_id = hashlib.sha256((api_key + prompt).encode()).hexdigest()
    cache = st.session_state.setdefault("advice", {})
    if request_id not in cache:
        try:
            with st.spinner(t("Gemini аналізує звіт…", "Gemini is reading the report…")):
                cache[request_id] = (True, ai.explain(api_key, prompt))
        except ValueError as exc:
            cache[request_id] = (False, str(exc))
    ok, text = cache[request_id]
    if ok:
        with st.container(border=True):
            st.markdown(text)
    else:
        st.error(text)
        st.button(t("Спробувати ще раз", "Try again"), on_click=cache.pop, args=(request_id,))
    return text if ok else ""


LABELS = {
    "verdict": t("Вердикт", "Verdict"), "campaign": t("Кампанія", "Campaign"), "adset": t("Група", "Ad set"),
    "ad": t("Оголошення", "Ad"), "spend": t("Витрати", "Spend"), "leads": t("Конверсії", "Conversions"),
    "cpl": t("Ціна конверсії", "Cost per conv."), "ctr": "CTR, %", "cpc": "CPC", "cpm": "CPM",
    "cr": t("Клік→дія, %", "Click→action, %"), "impressions": t("Покази", "Impressions"),
    "clicks": t("Кліки", "Clicks"), "reach": t("Охоплення", "Reach"), "frequency": t("Частота", "Frequency"),
    "video_views": t("Перегляди відео", "Video views"), "viewable": t("Видимі покази", "Viewable impr."),
}
HINTS = {
    "ctr": t("Яка частка показів стала кліком", "Share of impressions that became clicks"),
    "cpc": t("Ціна одного кліку", "Cost of one click"),
    "cpm": t("Ціна тисячі показів", "Cost of a thousand impressions"),
    "cpl": t("Скільки коштує одна цільова дія", "Cost of one target action"),
    "cr": t("Яка частка кліків стала дією", "Share of clicks that became an action"),
    "frequency": t("Скільки разів одна людина бачила рекламу", "How many times one person saw the ad"),
    "reach": t("Скільки різних людей побачили", "How many different people saw it"),
}


def ad_name(row: dict) -> str:
    return " / ".join(row[k] for k in ("campaign", "adset", "ad") if row.get(k))


def chart(result, money: str):
    st.subheader(t("Куди йдуть гроші", "Where the money goes"))
    st.caption(t("Довжина смуги — витрати, колір — вердикт. Наведи, щоб побачити ціну конверсії.",
                 "Bar length is spend, colour is the verdict. Hover to see cost per conversion."))
    name, spend, verdict, leads, cost = (LABELS[k] if k != "cpl" else t("Ціна конверсії", "Cost per conversion")
                                         for k in ("ad", "spend", "verdict", "leads", "cpl"))
    data = [{name: f"{i + 1}. {ad_name(row)}", spend: round(row["spend"], 2),
             verdict: core.verdict_name(row["verdict"]), leads: row["leads"],
             cost: "—" if not row["leads"] else f"{row['cpl']:.2f} {money}".strip()}
            for i, row in enumerate(result.head(15).to_dict("records"))]
    # Крапка в назві поля для Vega означає вкладеність, тому назви без крапок.
    st.vega_lite_chart(data, {
        "mark": {"type": "bar", "cornerRadiusEnd": 3},
        "height": {"step": 30},
        "encoding": {
            "y": {"field": name, "type": "nominal", "sort": None, "title": None, "axis": {"labelLimit": 300}},
            "x": {"field": spend, "type": "quantitative", "title": f"{spend} {money}".strip()},
            "color": {"field": verdict, "type": "nominal", "legend": {"orient": "top", "title": None},
                      "scale": {"domain": [core.verdict_name(v) for v in VERDICTS],
                                "range": [v[0] for v in VERDICTS.values()]}},
            "tooltip": [{"field": f} for f in (name, spend, leads, cost, verdict)],
        },
    }, width="stretch")


def table(result, total: dict, money: str):
    st.subheader(t("Розбір по оголошеннях", "Ad by ad"))
    picked = st.segmented_control(
        t("Показати", "Show"), ["all", *VERDICTS], default="all",
        format_func=lambda v: t("Усі", "All") if v == "all" else core.verdict_name(v)) or "all"
    rows = result if picked == "all" else result[result["verdict"] == picked]
    rows = rows.reset_index(drop=True)
    view = rows.assign(verdict=rows["verdict"].map(core.verdict_name))
    shown = view[[c for c in LABELS if c in view]].rename(columns=LABELS)
    st.html(tables.render(
        shown, decimals={LABELS[k] for k in ("spend", "cpl", "ctr", "cpc", "cpm", "cr", "frequency")},
        badges={core.verdict_name(v): color for v, (color, _, _) in VERDICTS.items()},
        badge_column=LABELS["verdict"], hints={LABELS[k]: hint for k, hint in HINTS.items()}))
    chosen = st.selectbox(t("Розібрати одне оголошення", "Look at one ad"), range(len(rows)), index=None,
                          format_func=lambda i: ad_name(rows.iloc[i].to_dict()),
                          placeholder="—", key=f"pick-{picked}")
    if chosen is not None:
        details(rows.iloc[chosen].to_dict(), total, money)

    report = result.assign(verdict=result["verdict"].map(core.verdict_name))
    report = report.rename(columns={**LABELS, "why": t("Пояснення", "Why")})
    # Захист від формул: назви з файлу не повинні виконуватись в Excel.
    report = report.map(lambda v: "'" + v if isinstance(v, str) and v.startswith(("=", "+", "-", "@")) else v)
    st.download_button(t("Скачати результат аналізу (CSV)", "Download the results (CSV)"),
                       report.to_csv(index=False).encode("utf-8-sig"), "adprofit_report.csv", "text/csv")


def details(row: dict, total: dict, money: str):
    """Порівняння одного оголошення із середнім. Без запитів до ШІ."""
    with st.container(border=True):
        color, soft, _ = VERDICTS[row["verdict"]]
        st.markdown(f'<span class="pill" style="color:{color};background:{soft}">'
                    f'{core.verdict_name(row["verdict"])}</span>', unsafe_allow_html=True)
        st.text(ad_name(row))
        st.text(row["why"])
        suffix = f", {money}" if money else ""
        pairs = ((t("Ціна конверсії", "Cost per conv.") + suffix, "cpl", "inverse"), ("CTR, %", "ctr", "normal"),
                 ("CPC" + suffix, "cpc", "inverse"), (t("Клік→дія, %", "Click→action, %"), "cr", "normal"))
        for column, (label, key, direction) in zip(st.columns(4), pairs):
            value, mean = row[key], total[key]
            if value is None or value != value:  # None або NaN
                column.metric(label, "—")
                continue
            delta = f"{(value / mean - 1) * 100:+.0f}% " + t("до середнього", "vs average") if mean else None
            column.metric(label, f"{value:.2f}", delta, delta_color=direction)


def verdict_list(rows: list, color: str, soft: str, heading: str, money: str) -> str:
    items = []
    for row in rows:
        parts = [html.escape(row[k]) for k in ("campaign", "adset", "ad") if row.get(k)]
        if row["leads"]:
            value, caption = f"{row['cpl']:,.2f}", t("за конверсію", "per conversion")
        else:
            value, caption = f"{row['spend']:,.2f}", t("витрачено без конверсій", "spent, no conversions")
        items.append(
            f'<div class="vrow"><div><span class="path">{" · ".join(parts[:-1])}</span><b>{parts[-1]}</b>'
            f'<span class="why">{html.escape(row["why"])}</span></div>'
            f'<div class="vnum"><strong>{value} {html.escape(money)}</strong><span>{caption}</span></div></div>')
    return (f'<div class="vlist"><div class="vhead"><span class="pill" style="color:{color};background:{soft}">'
            f'{heading}</span><small>{len(rows)}</small></div>{"".join(items)}</div>')


def comparison(result, money: str) -> dict | None:
    """Блок порівняння. Повертає зміни підсумків, якщо попередній звіт завантажено."""
    st.subheader(t("Порівняння з попереднім періодом", "Compare with the previous period"))
    st.caption(t("Необов'язково: завантаж звіт за минулий тиждень чи місяць із того ж кабінету.",
                 "Optional: upload last week's or last month's report from the same account."))
    uploaded = st.file_uploader("Previous period · CSV / Excel", type=["csv", "xlsx", "xls"], key="previous")
    demo = st.session_state.get("demo") and not st.session_state.get("report")
    if not uploaded and not demo:
        return None
    try:
        data = uploaded.getvalue() if uploaded else (DEMO / "meta_ads_report_previous.csv").read_bytes()
        raw = core.read_report(data)
        mapping = core.guess_mapping(raw.columns)
        other = core.currency_from(raw, mapping)
        if money and other and money != other:
            raise ValueError(t(f"Валюти різні: {money} і {other}.", f"Currencies differ: {money} and {other}."))
        before = core.prepare(raw, mapping)
    except ValueError as exc:
        st.error(str(exc))
        return None

    total = compare.totals(result, before)
    cards = (("spend", t("Витрати", "Spend"), "off"), ("leads", t("Конверсії", "Conversions"), "normal"),
             ("cpl", t("Ціна конверсії", "Cost per conv."), "inverse"), ("ctr", "CTR, %", "normal"))
    for column, (key, label, direction) in zip(st.columns(4), cards):
        now, _, diff = total[key]
        column.metric(label, "—" if now is None else f"{now:,.2f}",
                      None if diff is None else f"{diff * 100:+.0f}%", delta_color=direction, border=True)

    names = {"name": t("Оголошення", "Ad"), "status": t("Стало", "Trend"),
             "cpl_before": t("Ціна була", "Cost before"), "cpl": t("Ціна зараз", "Cost now"),
             "cpl_change": t("Зміна, %", "Change, %"), "leads_before": t("Конверсій було", "Conv. before"),
             "leads": t("Конверсій зараз", "Conv. now"), "spend_before": t("Витрати були", "Spend before"),
             "spend": t("Витрати зараз", "Spend now"), "why": t("Можлива причина", "Likely cause")}
    rows = compare.by_ad(result, before)
    for row in rows:
        row["cpl_change"] = None if row["cpl_change"] is None else row["cpl_change"] * 100
    frame = pd.DataFrame(rows)[list(names)].rename(columns=names)
    for key in ("cpl_before", "cpl", "cpl_change"):  # None має лишатись числовою колонкою
        frame[names[key]] = pd.to_numeric(frame[names[key]])
    frame[names["cpl_change"]] = frame[names["cpl_change"]].round()
    st.html(tables.render(frame, decimals={names[k] for k in ("cpl_before", "cpl", "spend_before", "spend")},
                          badges={t("Гірше", "Worse"): "#dc2626", t("Краще", "Better"): "#16a34a",
                                  t("Без змін", "No change"): "#a1a1aa", t("Мало даних", "Not enough data"): "#a1a1aa",
                                  t("Нове", "New"): "#2563eb", t("Зупинене", "Stopped"): "#52525b"},
                          badge_column=names["status"]))
    return total


def analysis():
    st.markdown(t("**Завантажити мій звіт** (CSV або Excel)", "**Upload my report** (CSV or Excel)"))
    # Підпис поля однаковий в обох мовах, щоб файл не зникав при перемиканні.
    uploaded = st.file_uploader("Meta Ads · Google Ads · TikTok Ads · DV360", type=["csv", "xlsx", "xls"],
                                key="report")
    demo = st.session_state.get("demo") and not uploaded
    if not uploaded and not demo:
        st.button(t("Подивитись на прикладі", "See an example"), type="primary",
                  on_click=st.session_state.update, kwargs={"demo": True})
        return
    if demo:
        st.info(t("Це приклад: цифри вигадані. Щоб розібрати свою рекламу, завантаж файл вище.",
                  "This is an example with made-up numbers. Upload your file above to analyse your own ads."))
        st.button(t("Закрити приклад", "Close the example"), on_click=st.session_state.update,
                  kwargs={"demo": False})
    try:
        raw = core.read_report(uploaded.getvalue() if uploaded else (DEMO / "meta_ads_report.csv").read_bytes())
        platform = core.detect_platform(raw.columns)
        guessed = core.guess_mapping(raw.columns)
        mapping = {}
        with st.expander(t("Налаштування колонок", "Column settings"), expanded=any(f not in guessed for f in core.REQUIRED)):
            st.caption(t("Перевір «Конверсії»: це має бути та дія, яка тобі важлива.",
                         "Check “Conversions”: it should be the action you care about."))
            options = ["—", *raw.columns]
            cols = st.columns(3)
            for i, (field, label) in enumerate(core.FIELDS.items()):
                picked = cols[i % 3].selectbox(t(*label), options, index=options.index(guessed.get(field, "—")),
                                               key=f"map-{field}-{hash(tuple(raw.columns))}")
                if picked != "—":
                    mapping[field] = picked
        money = core.currency_from(raw, mapping)
        result = core.analyze(core.prepare(raw, mapping), money)
    except ValueError as exc:
        st.error(str(exc))
        return

    total = core.totals(result)
    st.subheader(t("Головні цифри", "Key numbers") + f" · {platform}")

    def fmt(value, pattern="{:,.0f}"):
        return "—" if value is None else pattern.format(value)

    suffix = f", {money}" if money else ""
    metrics = [
        (t("Витрати", "Spend") + suffix, fmt(total["spend"]), t("Скільки грошей витрачено.", "Money spent.")),
        (t("Покази", "Impressions"), fmt(total["impressions"]),
         t("Скільки разів показали рекламу.", "How many times the ads were shown.")),
        (t("Кліки", "Clicks"), fmt(total["clicks"]),
         t("Скільки разів на неї натиснули.", "How many times they were clicked.")),
        (t("Конверсії", "Conversions"), fmt(total["leads"]),
         t("Цільові дії: заявки, покупки тощо.", "Target actions: leads, purchases and so on.")),
        ("CTR", fmt(total["ctr"], "{:.2f}%"), HINTS["ctr"]),
        ("CPC" + suffix, fmt(total["cpc"], "{:.2f}"), HINTS["cpc"]),
        ("CPM" + suffix, fmt(total["cpm"], "{:.2f}"), HINTS["cpm"]),
        (t("Ціна конверсії", "Cost per conv.") + suffix, fmt(total["cpl"], "{:.2f}"), HINTS["cpl"]),
    ]
    if total["video_views"] is not None:
        metrics.append((t("Перегляди відео", "Video views"), fmt(total["video_views"]),
                        t("Скільки разів почали дивитися відео.", "How many times the video was started.")))
    if total["viewable"] is not None and total["impressions"]:
        metrics.append((t("Видимість", "Viewability"), f"{total['viewable'] / total['impressions'] * 100:.0f}%",
                        t("Частка показів, які людина реально могла побачити.",
                          "Share of impressions a person could actually see.")))
    for start in range(0, len(metrics), 4):
        for column, (label, value, hint) in zip(st.columns(4), metrics[start:start + 4]):
            column.metric(label, value, help=hint, border=True)
    if "reach" in result:
        st.caption(t("Охоплення та частота по кожному оголошенню — в таблиці нижче (сумувати охоплення не можна).",
                     "Reach and frequency per ad are in the table below (reach cannot be summed)."))

    st.subheader(t("Звіт як у кабінеті", "The report as exported"))
    st.caption(t("Натисни на заголовок колонки, щоб відсортувати.", "Click a column header to sort."))
    st.html(tables.render(core.as_report(raw)))

    changes = comparison(result, money)
    changes_text = compare.summary_text(changes) if changes else ""
    prompt = ai.build_prompt(result, total, platform, money)
    if changes_text:
        prompt += "\n\n" + t("Зміни проти попереднього періоду (згадай головне):\n",
                              "Changes vs the previous period (mention what matters):\n") + changes_text
    advice_text = advice(prompt)

    st.subheader(t("Що робити з оголошеннями", "What to do with the ads"))
    st.caption(t("Порівняння із середнім по цьому звіту. Чи окупається реклама, звіт не показує.",
                 "Compared with this report's average. The report does not show whether ads are profitable."))
    for verdict, (color, soft, heading) in VERDICTS.items():
        group = result[result["verdict"] == verdict]
        if not group.empty:
            st.markdown(verdict_list(group.to_dict("records"), color, soft, heading, money), unsafe_allow_html=True)

    chart(result, money)
    table(result, total, money)

    st.subheader(t("Звіт для клієнта", "Client report"))
    groups = [(heading, color, [(ad_name(r), r["why"]) for r in result[result["verdict"] == v].to_dict("records")])
              for v, (color, _, heading) in VERDICTS.items() if (result["verdict"] == v).any()]
    try:
        pdf = pdf_report.build(platform, [(label, value) for label, value, _ in metrics], groups,
                               changes_text, advice_text)
        st.download_button(t("Скачати PDF-звіт", "Download PDF report"), pdf, "adprofit_report.pdf",
                           "application/pdf", type="primary")
        st.caption(t("Цифри, вердикти, а також порівняння й поради ШІ, якщо вони є на сторінці.",
                     "Numbers, verdicts, plus the comparison and AI advice if they are on the page."))
    except ValueError as exc:
        st.error(str(exc))

    with st.expander(t("Як визначається вердикт", "How verdicts work")):
        st.markdown(t(f"""
- **Масштабувати**: конверсія не дорожча за середню по звіту.
- **Доробити**: дорожча за середню (до {core.STOP_ABOVE:g} раза) або частота вища за {core.MAX_FREQUENCY:g}.
- **Вимкнути**: дорожча за середню більш ніж у {core.STOP_ABOVE:g} раза, або витрачено {core.SPEND_WITHOUT} середні ціни без конверсій.
- **Мало даних**: менше {core.MIN_CONVERSIONS} конверсій і витрати ще малі.

Це власні евристики, а не правила рекламних платформ.
""", f"""
- **Scale**: a conversion costs no more than the report average.
- **Improve**: above average (up to {core.STOP_ABOVE:g}x) or frequency above {core.MAX_FREQUENCY:g}.
- **Turn off**: more than {core.STOP_ABOVE:g}x the average, or {core.SPEND_WITHOUT} average costs spent with no conversions.
- **Not enough data**: fewer than {core.MIN_CONVERSIONS} conversions and spend still low.

These are our own heuristics, not ad platform rules.
"""))


tab_home, tab_report, tab_periods = st.tabs([
    t("Головна", "Home"),
    t("Аналіз кампанії", "Campaign analysis"),
    t("Порівняння CSV", "Compare CSVs"),
])
with tab_home:
    home()
with tab_report:
    analysis()
with tab_periods:
    period_comparison()
