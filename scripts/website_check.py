"""Website corrections from the audit, for a person to confirm one by one before they go into
data/registry/domains.csv.

    python scripts/audit_hub.py --website-check          # -> data/review/website-check.html
    python scripts/apply_review.py ~/Downloads/website-decisions.csv --domains <domains.csv to change>

A hospital is a candidate when the audit's website review found a good price file for it on a
website other than the one the Hub uses. The page shows the current and proposed websites with the
links to open (the proposed site's home page and cms-hpt.txt, the price page, the file). Confirm only
what you saw yourself: the next crawl accepts a website only if its cms-hpt.txt lists the hospital.
"""

from __future__ import annotations

import csv
import json
import urllib.parse as up
from pathlib import Path


def host(u: str) -> str:
    u = (u or "").strip().lower()
    h = up.urlparse(u if "://" in u else "https://" + u).netloc
    return h.removeprefix("www.")


def candidates(rows: list[dict]) -> list[dict]:
    out = []
    for r in rows:
        new = host(r.get("website_found", ""))
        if not new or new == host(r.get("hub_website", "")):
            continue
        if r.get("audit") != "found a different file" and r.get("website_verdict") != "better website found":
            continue
        name, addr = r.get("file_hospital_name", ""), r.get("file_address", "")
        f = r.get("file_checked", "")
        hint = (f"price file names {name}" + (f" at {addr}" if addr else "") if name else "") + \
            (f"; file {up.unquote(f.rsplit('/', 1)[-1])[:90]}" if f else "")
        out.append(dict(r, new_website=new, hint=hint.strip("; ")))
    return sorted(out, key=lambda r: (r["state"], r["name"]))


PAGE = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Website check</title>
<style>
 body{font:15px/1.45 system-ui,sans-serif;max-width:900px;margin:24px auto;padding:0 16px;color:#1d1d1f}
 h1{font-size:22px;margin:0 0 4px} h2{font-size:17px;margin:24px 0 6px}
 .card{border:1px solid #ddd;border-radius:8px;padding:12px 14px;margin:10px 0}
 .card.done{background:#f6f8f6} .meta{color:#666;font-size:13px}
 .sites{margin:6px 0;font-size:14px} .links a{display:block;font-size:13px;margin:2px 0;word-break:break-all}
 .choices label{margin-right:14px;white-space:nowrap} textarea{width:100%;box-sizing:border-box;margin-top:6px}
 #bar{position:sticky;top:0;background:#fff;padding:8px 0;border-bottom:1px solid #ddd;z-index:1}
 button,input{font:inherit;padding:5px 10px}
</style></head><body>
<div id="bar"><h1>Website check</h1>
<span id="progress"></span> &nbsp; State <select id="st"><option value="">All</option></select> &nbsp; Reviewer <input id="who" size="14"> &nbsp; <button id="export">Export decisions</button></div>
<p class="meta">For each hospital, open the proposed website. Confirm it only if the site is this hospital's
(name and address) and its cms-hpt.txt lists the hospital: the Hub's next crawl accepts a website only then.
Write what you saw in the note; it becomes the note in domains.csv, followed by the date.</p>
<div id="items"></div>
<script>
const ITEMS = __ITEMS__;
const KEY = "website-check";
let saved = {};
try { saved = JSON.parse(localStorage.getItem(KEY) || "{}"); } catch (e) {}
function save() { try { localStorage.setItem(KEY, JSON.stringify(saved)); } catch (e) {} show(); }
function esc(s) { const d = document.createElement("div"); d.textContent = s || ""; return d.innerHTML; }
function show() {
  const n = ITEMS.filter(it => (saved[it.ccn] || {}).d).length;
  document.getElementById("progress").textContent = n + " of " + ITEMS.length + " decided";
  ITEMS.forEach(it => document.getElementById("c" + it.ccn).classList.toggle("done", !!(saved[it.ccn] || {}).d));
}
const who = document.getElementById("who");
who.value = saved._who || ""; who.addEventListener("input", () => { saved._who = who.value; save(); });
const box = document.getElementById("items"); let last = "";
ITEMS.forEach(it => {
  if (it.state !== last) { last = it.state; box.insertAdjacentHTML("beforeend", "<h2 data-state='" + esc(it.state) + "'>" + esc(it.state) + "</h2>"); }
  const a = saved[it.ccn] || {};
  const link = (t, u) => u ? "<a href='" + esc(u) + "' target='_blank' rel='noopener'>" + esc(t) + ": " + esc(u) + "</a>" : "";
  const opt = (v, t) => "<label><input type='radio' name='d" + it.ccn + "' value='" + v + "'" +
    (a.d === v ? " checked" : "") + "> " + t + "</label>";
  box.insertAdjacentHTML("beforeend", "<div class='card' id='c" + it.ccn + "'><b>" + esc(it.name) + "</b> <span class='meta'>" +
    esc(it.city) + ", " + esc(it.state) + " · CCN " + esc(it.ccn) + " · Hub: " + esc(it.hub_status || "-") + "</span>" +
    "<div class='sites'>Hub uses <b>" + esc(it.hub_website || "no website") + "</b> → proposed <b>" + esc(it.new_website) +
    "</b></div><div class='meta'>" + esc(it.detail) + "</div><div class='links'>" +
    link("Proposed website", "https://" + it.new_website + "/") + link("Its cms-hpt.txt", "https://" + it.new_website + "/cms-hpt.txt") +
    link("Price page", it.price_page) + link("Price file", it.file_checked) + "</div><div class='choices'>" +
    opt("suggested", "Use " + esc(it.new_website)) + opt("current", "Keep the Hub's") + opt("unsure", "Not sure") + "</div>" +
    "<textarea rows='2'>" + esc(a.note !== undefined ? a.note : it.hint) + "</textarea></div>");
  const card = document.getElementById("c" + it.ccn);
  card.querySelectorAll("input[type=radio]").forEach(i => i.addEventListener("change", () => {
    saved[it.ccn] = Object.assign(saved[it.ccn] || {}, {d: i.value}); save(); }));
  card.querySelector("textarea").addEventListener("input", e => {
    saved[it.ccn] = Object.assign(saved[it.ccn] || {}, {note: e.target.value}); save(); });
});
document.getElementById("export").addEventListener("click", () => {
  const q = s => '"' + String(s || "").replace(/"/g, '""') + '"';
  const today = new Date().toISOString().slice(0, 10);
  const lines = [["ccn", "name", "website_decision", "website", "file_check", "notes", "reviewer", "reviewed_on"].join(",")];
  ITEMS.forEach(it => { const a = saved[it.ccn] || {}; if (!a.d) return;
    lines.push([it.ccn, it.name, a.d, a.d === "suggested" ? it.new_website : it.hub_website, "",
                a.note !== undefined ? a.note : it.hint, saved._who, today].map(q).join(",")); });
  const url = URL.createObjectURL(new Blob([lines.join("\\n") + "\\n"], {type: "text/csv"}));
  const el = document.createElement("a"); el.href = url; el.download = "website-decisions.csv";
  document.body.appendChild(el); el.click(); el.remove();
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


def run(audit_csv: Path, checked: Path | None = None) -> tuple[Path, list[dict]]:
    """checked: spot-check answers; keep only hospitals you marked "Audit is right" there, with your note."""
    with audit_csv.open(newline="", encoding="utf-8") as f:
        items = candidates(list(csv.DictReader(f)))
    if checked:
        with checked.open(newline="", encoding="utf-8-sig") as f:
            mine = {r["ccn"].zfill(6): r for r in csv.DictReader(f) if r.get("answer") == "right"}
        items = [dict(it, hint=(mine[it["ccn"]].get("note") or it["hint"])) for it in items if it["ccn"] in mine]
    keep = ("ccn", "name", "city", "state", "hub_status", "hub_website", "new_website", "detail", "price_page",
            "file_checked", "hint")
    data = [{k: it.get(k, "") for k in keep} for it in items]
    page = audit_csv.with_name("website-check.html")
    page.write_text(PAGE.replace("__ITEMS__", json.dumps(data).replace("</", "<\\/")), encoding="utf-8")
    return page, items
