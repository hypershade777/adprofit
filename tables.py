"""Таблиці у стилі shadcn/ui (сама бібліотека — для React, тут повторено її оформлення)."""
from __future__ import annotations

import html

import pandas as pd

CSS = """
.sh-wrap {border: 1px solid #e4e4e7; border-radius: 12px; background: #fff; overflow: auto; max-height: 560px;
          box-shadow: 0 1px 3px rgba(0,0,0,.06);}
.sh {width: 100%; border-collapse: separate; border-spacing: 0; font-size: .875rem; color: #18181b;
     font-variant-numeric: tabular-nums; margin: 0;}
.sh th, .sh td {border: 0; border-bottom: 1px solid #e4e4e7; padding: .8rem .9rem; white-space: nowrap;
                text-align: left; vertical-align: middle;}
.sh th {position: sticky; top: 0; z-index: 1; background: #fafafa; color: #71717a; font-weight: 500;
        cursor: pointer; user-select: none;}
.sh th:hover {color: #18181b;}
.sh th[data-dir="1"]::after {content: " ↑";}
.sh th[data-dir="-1"]::after {content: " ↓";}
.sh .num {text-align: right;}
.sh tbody tr:nth-child(even) td {background: #fafafa;}
.sh tbody tr:hover td {background: #f4f4f5;}
.sh tbody tr:last-child td {border-bottom: 0;}
.sh-badge {display: inline-flex; align-items: center; gap: .4rem; border: 1px solid #e4e4e7; border-radius: 999px;
           padding: .12rem .6rem; font-size: .75rem; font-weight: 500; background: #fff;}
.sh-badge i {width: 6px; height: 6px; border-radius: 50%;}
"""

# сортування за кліком по заголовку; один обробник на всю сторінку
SCRIPT = """
<script>
if (!window.__shSort) {
  window.__shSort = true;
  document.addEventListener('click', event => {
    const th = event.target.closest('.sh th');
    if (!th) return;
    const body = th.closest('table').tBodies[0], i = th.cellIndex, dir = th.dataset.dir === '1' ? -1 : 1;
    th.parentNode.querySelectorAll('th').forEach(h => delete h.dataset.dir);
    th.dataset.dir = dir;
    const key = row => row.cells[i].dataset.sort ?? row.cells[i].textContent;
    [...body.rows].sort((a, b) => {
      const x = key(a), y = key(b);
      if (x === '' || y === '') return (x === '') - (y === '');
      return dir * (isNaN(x) || isNaN(y) ? x.localeCompare(y) : x - y);
    }).forEach(row => body.appendChild(row));
  });
}
</script>
"""


def render(frame: pd.DataFrame, decimals=(), badges: dict | None = None, badge_column: str = "",
           hints: dict | None = None) -> str:
    """HTML таблиці. decimals — колонки з двома знаками; badges — {значення: колір крапки}."""
    numeric = {c for c in frame.columns if pd.api.types.is_numeric_dtype(frame[c])}
    hints, badges = hints or {}, badges or {}
    head = "".join(
        f'<th class="{"num" if c in numeric else ""}" title="{html.escape(hints.get(c) or "")}">'
        f"{html.escape(str(c))}</th>" for c in frame.columns)
    rows = []
    for record in frame.itertuples(index=False):
        cells = []
        for column, value in zip(frame.columns, record):
            if column in numeric:
                if pd.isna(value):
                    cells.append('<td class="num" data-sort="">—</td>')
                else:
                    places = 2 if column in decimals or value != int(value) else 0
                    cells.append(f'<td class="num" data-sort="{value}">{value:,.{places}f}</td>')
                continue
            text = "" if pd.isna(value) else html.escape(str(value))
            if column == badge_column and value in badges:
                text = f'<span class="sh-badge"><i style="background:{badges[value]}"></i>{text}</span>'
            cells.append(f"<td>{text}</td>")
        rows.append(f"<tr>{''.join(cells)}</tr>")
    return (f'<div class="sh-wrap"><table class="sh"><thead><tr>{head}</tr></thead>'
            f"<tbody>{''.join(rows)}</tbody></table></div>")
