"""Spot-check the audit: a random sample from each finding, checked by a person, so each finding gets a
"right X out of N" rate before anyone reports it.

    python scripts/audit_hub.py --spot-check            # 10 per finding -> data/review/spot-check.html
    python scripts/audit_hub.py --spot-check --per 15 --seed 2
    python scripts/audit_hub.py --spot-score ~/Downloads/spot-check-answers.csv

Open spot-check.html in your own browser. For each hospital it says what the audit claims and what
to look at; open the links, then pick "Audit is right", "Audit is wrong" or "Can't tell". Answers stay
in the page (it remembers them if you close it); "Export answers" saves a CSV for --spot-score.
"""

from __future__ import annotations

import csv
import json
import random
from collections import Counter
from pathlib import Path

# (key, title, which rows, what the person checks)
BUCKETS = [
    ("not-pass-but-found", "Hub doesn't pass, audit found a readable file",
     lambda r: r["hub_status"] != "pass" and r["agrees"] == "no",
     "Open the file the audit found. Is it a readable CMS price file (CSV or JSON) for this hospital?"),
    ("pass-but-no-good-file", "Hub passes, audit found no good file",
     lambda r: r["hub_status"] == "pass" and r["agrees"] == "no",
     "Open the Hub's file. Is it really not a good file for this hospital (another hospital's, not CMS's "
     "format, a web page, gone)?"),
    ("link-should-change", "The Hub's link should change",
     lambda r: r["audit"] == "found a different file",
     "Open both files. Is the one the audit found this hospital's file, and better than the Hub's link?"),
    ("out-of-date", "Out of date",
     lambda r: r["audit"] == "out of date",
     "Open the file, and the hospital's price page if you can. Is the newest file really over a year old?"),
    ("names-unclear", "File doesn't clearly name the hospital",
     lambda r: "does not clearly name" in r["detail"],
     "Open the Hub's file. Is it this hospital's file (same place under another name) or another hospital's? "
     "'Audit is right' = it's another hospital's."),
    ("confirmed", "Confirmed (control group)",
     lambda r: r["audit"] == "confirmed",
     "Open the Hub's file. Is it a readable CMS price file for this hospital, updated within the year?"),
]


def sample(rows: list[dict], per: int = 10, seed: int = 1) -> list[dict]:
    """Up to `per` random hospitals from each finding; a hospital appears under one finding only."""
    rnd, used, out = random.Random(seed), set(), []
    for key, title, test, ask in BUCKETS:
        pool = sorted((r for r in rows if test(r) and r["ccn"] not in used), key=lambda r: r["ccn"])
        for r in sorted(rnd.sample(pool, min(per, len(pool))), key=lambda r: (r["state"], r["name"])):
            used.add(r["ccn"])
            out.append(dict(r, bucket=key, bucket_title=title, ask=ask, pool=len(pool)))
    return out


def _links(r: dict) -> list[tuple[str, str]]:
    seen, out = set(), []
    for label, url in (("Hub's file", r.get("hub_file", "")), ("File the audit checked", r.get("file_checked", "")),
                       ("Price page", r.get("price_page", "")), ("Website", r.get("website_found", "")),
                       ("Hub's website", r.get("hub_website", ""))):
        if url and url not in seen:
            seen.add(url)
            out.append((label, url if url.startswith("http") else "https://" + url))
    return out


PAGE = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Audit spot check</title>
<style>
 body{font:15px/1.45 system-ui,sans-serif;max-width:860px;margin:24px auto;padding:0 16px;color:#1d1d1f}
 h1{font-size:22px;margin:0 0 4px} h2{font-size:17px;margin:28px 0 8px;border-bottom:1px solid #ddd;padding-bottom:4px}
 .card{border:1px solid #ddd;border-radius:8px;padding:12px 14px;margin:10px 0}
 .card.done{background:#f6f8f6} .meta{color:#666;font-size:13px} .claim{margin:6px 0;font-size:14px}
 .ask{background:#f3f5fa;border-radius:6px;padding:6px 8px;font-size:14px;margin:6px 0}
 a{word-break:break-all} .links a{display:block;font-size:13px;margin:2px 0}
 .choices label{margin-right:14px;white-space:nowrap} textarea{width:100%;box-sizing:border-box;margin-top:6px}
 #bar{position:sticky;top:0;background:#fff;padding:8px 0;border-bottom:1px solid #ddd;z-index:1}
 button{font:inherit;padding:6px 12px}
</style></head><body>
<div id="bar"><h1>Audit spot check</h1>
<span id="progress"></span> &nbsp; State <select id="st"><option value="">All</option></select> &nbsp; <button id="export">Export answers</button></div>
<p class="meta">Open the links in this browser like a patient would. The crawler is not involved.
Answers are kept in this page on this computer until you export them.</p>
<div id="items"></div>
<script>
const ITEMS = __ITEMS__;
const KEY = "spot-check-" + __SEED__;
let saved = {};
try { saved = JSON.parse(localStorage.getItem(KEY) || "{}"); } catch (e) {}
function save() { try { localStorage.setItem(KEY, JSON.stringify(saved)); } catch (e) {} show(); }
function esc(s) { const d = document.createElement("div"); d.textContent = s || ""; return d.innerHTML; }
function show() {
  const n = ITEMS.filter(it => (saved[it.ccn] || {}).answer).length;
  document.getElementById("progress").textContent = n + " of " + ITEMS.length + " answered";
  ITEMS.forEach(it => document.getElementById("c" + it.ccn).classList.toggle("done", !!(saved[it.ccn] || {}).answer));
}
const box = document.getElementById("items"); let last = "";
ITEMS.forEach(it => {
  if (it.bucket !== last) {
    last = it.bucket;
    box.insertAdjacentHTML("beforeend", "<h2>" + esc(it.bucket_title) + " <span class='meta'>(" +
      ITEMS.filter(x => x.bucket === it.bucket).length + " of " + it.pool + ")</span></h2>");
  }
  const a = saved[it.ccn] || {};
  const links = it.links.map(l => "<a href='" + esc(l[1]) + "' target='_blank' rel='noopener'>" + esc(l[0]) + ": " +
    esc(l[1]) + "</a>").join("");
  const opt = (v, t) => "<label><input type='radio' name='a" + it.ccn + "' value='" + v + "'" +
    (a.answer === v ? " checked" : "") + "> " + t + "</label>";
  box.insertAdjacentHTML("beforeend", "<div class='card' id='c" + it.ccn + "'><b>" + esc(it.name) + "</b> " +
    "<span class='meta'>" + esc(it.city) + ", " + esc(it.state) + " · CCN " + esc(it.ccn) + " · Hub: " +
    esc(it.hub_status || "-") + " · audit: " + esc(it.audit) + "</span>" +
    "<div class='claim'>" + esc(it.detail) + "</div><div class='ask'>" + esc(it.ask) + "</div>" +
    "<div class='links'>" + links + "</div><div class='choices'>" + opt("right", "Audit is right") +
    opt("wrong", "Audit is wrong") + opt("unsure", "Can't tell") + "</div>" +
    "<textarea rows='2' placeholder='Note (what you saw)'>" + esc(a.note || "") + "</textarea></div>");
  const card = document.getElementById("c" + it.ccn);
  card.querySelectorAll("input").forEach(i => i.addEventListener("change", () => {
    saved[it.ccn] = Object.assign(saved[it.ccn] || {}, {answer: i.value}); save(); }));
  card.querySelector("textarea").addEventListener("input", e => {
    saved[it.ccn] = Object.assign(saved[it.ccn] || {}, {note: e.target.value}); save(); });
});
document.getElementById("export").addEventListener("click", () => {
  const q = s => '"' + String(s || "").replace(/"/g, '""') + '"';
  const lines = [["bucket", "ccn", "name", "state", "audit", "answer", "note"].join(",")];
  ITEMS.forEach(it => { const a = saved[it.ccn] || {};
    lines.push([it.bucket, it.ccn, it.name, it.state, it.audit, a.answer, a.note].map(q).join(",")); });
  const url = URL.createObjectURL(new Blob([lines.join("\\n") + "\\n"], {type: "text/csv"}));
  const link = document.createElement("a"); link.href = url; link.download = "spot-check-answers.csv";
  document.body.appendChild(link); link.click(); link.remove();
});
const st = document.getElementById("st");
[...new Set(ITEMS.map(it => it.state))].sort().forEach(v => st.insertAdjacentHTML("beforeend", "<option>" + esc(v) + "</option>"));
try { st.value = localStorage.getItem(KEY + "-state") || ""; } catch (e) {}
function filter() {
  ITEMS.forEach(it => document.getElementById("c" + it.ccn).style.display = !st.value || it.state === st.value ? "" : "none");
  document.querySelectorAll("h2[data-state]").forEach(h => h.style.display = !st.value || h.dataset.state === st.value ? "" : "none");
  try { localStorage.setItem(KEY + "-state", st.value); } catch (e) {}
}
st.addEventListener("change", filter);
filter();
show();
</script></body></html>
"""


def write_page(items: list[dict], path: Path, seed: int) -> None:
    keep = ("ccn", "name", "city", "state", "hub_status", "audit", "detail", "bucket", "bucket_title", "ask", "pool")
    data = [dict({k: it.get(k, "") for k in keep}, links=_links(it)) for it in items]
    js = json.dumps(data).replace("</", "<\\/")
    path.write_text(PAGE.replace("__ITEMS__", js).replace("__SEED__", json.dumps(str(seed))), encoding="utf-8")


def write_list(items: list[dict], path: Path) -> None:
    cols = ["bucket", "ccn", "name", "city", "state", "hub_status", "audit", "detail", "hub_file", "file_checked"]
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(items)


def score(answers: Path) -> str:
    with answers.open(newline="", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    titles = {k: t for k, t, _, _ in BUCKETS}
    lines = ["| Finding | Audit right | Audit wrong | Can't tell | Not answered |", "| --- | ---: | ---: | ---: | ---: |"]
    for key in [k for k, *_ in BUCKETS if any(r["bucket"] == k for r in rows)]:
        c = Counter(r["answer"] or "" for r in rows if r["bucket"] == key)
        judged = c["right"] + c["wrong"]
        rate = f"{c['right']} of {judged}" if judged else "0"
        lines.append(f"| {titles.get(key, key)} | {rate} | {c['wrong']} | {c['unsure']} | {c['']} |")
    wrong = [r for r in rows if r["answer"] == "wrong"]
    if wrong:
        lines += ["", "Where the audit was wrong:", ""]
        lines += [f"- {r['ccn']} {r['name']} ({r['state']}), {titles.get(r['bucket'], r['bucket'])}: "
                  f"{r['note'] or '(no note)'}" for r in wrong]
    return "\n".join(lines) + "\n"


def run(audit_csv: Path, per: int, seed: int) -> tuple[Path, Path, list[dict]]:
    with audit_csv.open(newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    items = sample(rows, per, seed)
    page, lst = audit_csv.with_name("spot-check.html"), audit_csv.with_name("spot-check.csv")
    write_page(items, page, seed)
    write_list(items, lst)
    return page, lst, items

