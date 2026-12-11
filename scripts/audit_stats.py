"""How long the audit took, by kind of hospital and result; charts; and the slowest hospitals to re-run.

    python scripts/audit_stats.py                    # five-number summary of time per category -> data/review/time-by-category.csv/.md
    python scripts/audit_stats.py --plots            # also charts -> data/review/plots/*.png (needs matplotlib)
    python scripts/audit_stats.py --outliers         # list the unusually slow ones -> data/review/outliers.csv
    python scripts/audit_stats.py --rerun-outliers   # audit them again into runs/<name>/, and compare side by side

Times come from the timed audit.csv (the `seconds` column). Free-text columns (hub_reason, detail,
file_verdict) are grouped by kind, without website names, dates or counts, so alike rows count together.
An outlier is a hospital slower than Q3 + 1.5 x IQR (the usual box-plot rule).
"""

from __future__ import annotations

import argparse
import csv
import re
import statistics as st
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import audit_hub as ah  # noqa: E402

COLUMNS = ["hub_status", "hub_reason", "audit", "agrees", "detail", "file_verdict", "website_verdict",
           "requests", "sites_contacted", "most_requests_one_site", "time_note"]
NUMERIC = {"requests", "sites_contacted", "most_requests_one_site"}
HOST = re.compile(r"\b[\w-]+(\.[\w-]+)*\.(com|org|net|edu|gov|us|info|health|care|io|co)\b", re.I)

ACCENT, GREY, INK, MUTED, GRID = "#257de0", "#9a9a9a", "#1d1d1f", "#6b6b6b", "#e7e7e7"


def kind_of_text(col: str, v: str) -> str:
    """One category for a free-text value: no website names, dates, day counts or links."""
    v = (v or "").strip()
    if not v:
        return "(blank)"
    if col == "time_note":
        return re.sub(r"\s*\(.*|:.*", "", v)[:60]
    if col == "detail":
        return ah.kind(v) or "(blank)"
    v = v.split(";")[0]
    v = re.sub(r"https?://\S+", "<link>", v)
    v = HOST.sub("<site>", v)
    v = re.sub(r"\d+ days ago", "N days ago", v)
    v = re.sub(r"\(\d{1,4}[-/]\d{1,2}[-/]\d{1,4}\)", "", v)
    v = re.sub(r"(another hospital|name this hospital): .*$", r"\1", v)   # drop the other hospital's name
    return re.sub(r"\s+", " ", v).strip(" :;,")[:90] or "(blank)"


def bucket(n: str) -> str:
    try:
        n = int(n)
    except (TypeError, ValueError):
        return "(blank)"
    for hi, label in ((10, None), (20, "11-20"), (50, "21-50")):
        if n <= hi:
            return label or str(n)
    return "51+"


def category(col: str, r: dict) -> str:
    return bucket(r.get(col)) if col in NUMERIC else kind_of_text(col, r.get(col, ""))


def timed(rows: list[dict]) -> list[dict]:
    """Rows with a finished time. Deferred placeholders stopped at the time limit, so their time is not theirs."""
    out = []
    for r in rows:
        if r.get("audit") == "deferred":
            continue
        try:
            r["_s"] = float(r.get("seconds") or "")
        except ValueError:
            continue
        out.append(r)
    return out


def by_category(rows: list[dict]) -> list[dict]:
    out = []
    for col in COLUMNS:
        groups = defaultdict(list)
        for r in rows:
            groups[category(col, r)].append(r["_s"])
        order = sorted(groups, key=lambda k: (int(k) if k.isdigit() else 10**6, -len(groups[k]), k)) if col in NUMERIC \
            else sorted(groups, key=lambda k: -len(groups[k]))
        for k in order:
            v = groups[k]
            mn, q1, med, q3, mx = five(v)
            out.append({"column": col, "category": k, "hospitals": len(v), "min_seconds": mn, "q1_seconds": q1,
                        "median_seconds": med, "q3_seconds": q3, "max_seconds": mx,
                        "mean_seconds": round(st.mean(v), 1)})
    return out


def five(v: list[float]) -> tuple[float, float, float, float, float]:
    """The five-number summary: minimum, first quartile, median, third quartile, maximum (1 decimal)."""
    s = sorted(v)
    if len(s) == 1:
        q1 = q3 = s[0]
    else:
        q1, _, q3 = st.quantiles(s, n=4, method="inclusive")
    return tuple(round(x, 1) for x in (s[0], q1, st.median(s), q3, s[-1]))


def outliers(rows: list[dict]) -> tuple[float, list[dict]]:
    s = sorted(r["_s"] for r in rows)
    if len(s) < 4:
        return float("inf"), []
    q1, _, q3 = st.quantiles(s, n=4)
    cut = q3 + 1.5 * (q3 - q1)
    return cut, sorted((r for r in rows if r["_s"] > cut), key=lambda r: -r["_s"])


def rerun(slow: list[dict], name: str = "") -> Path:
    """Audit the outliers again into data/review/runs/<name>/audit.csv, leaving every earlier file as it was.
    The name defaults to outliers-<date>-<time>, so each re-run gets its own folder."""
    import datetime as dt
    name = name or "outliers-" + dt.datetime.now().strftime("%Y%m%d-%H%M")
    folder = ah.run_dir(name)
    run_before = ah.RUN_DIR
    folder.mkdir(parents=True, exist_ok=True)
    new_path = folder / "audit.csv"
    if new_path.exists():
        raise SystemExit(f"{new_path} already exists; pick another name with --as, so it isn't overwritten.")
    print(f"\nRe-running {len(slow)} outliers into {new_path} ...")
    real = ah.audit_path
    ah.audit_path = lambda: new_path
    try:
        ah.main(["--ccn", *[r["ccn"] for r in slow]])
    finally:
        ah.audit_path = real
        ah.RUN_DIR = run_before
    return new_path


COMPARE = ["seconds", "time_note", "slowest_request_seconds", "timeouts", "cut_off", "requests", "sites_contacted",
           "most_requests_one_site", "seconds_waiting", "audit", "agrees", "detail", "checked_at"]


def compare(old_rows: list[dict], new_path: Path, out: Path) -> int:
    """One row per hospital: each measure before and after, side by side, and what changed."""
    with new_path.open(newline="", encoding="utf-8") as f:
        new = {r["ccn"]: r for r in csv.DictReader(f)}
    cols = ["ccn", "name", "state"] + [f"{w}_{c}" for c in COMPARE for w in ("old", "new")] + \
        ["seconds_change", "result_changed"]
    rows = []
    for o in old_rows:
        n = new.get(o["ccn"], {})
        row = {"ccn": o["ccn"], "name": o["name"], "state": o.get("state", "")}
        for c in COMPARE:
            row[f"old_{c}"], row[f"new_{c}"] = o.get(c, ""), n.get(c, "")
        try:
            row["seconds_change"] = round(float(n["seconds"]) - float(o["seconds"]), 1)
        except (KeyError, ValueError):
            row["seconds_change"] = ""
        row["result_changed"] = "" if not n else ("yes" if n.get("audit") != o.get("audit") else "no")
        rows.append(row)
    with out.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)
    return len(rows)


def report(cats: list[dict], n: int, total: int) -> str:
    lines = [f"# Audit time by category", "", f"{n} of {total} hospitals have a time. Times are seconds per hospital.", ""]
    for col in COLUMNS:
        lines += [f"## {col}", "", "| Category | Hospitals | Min | Q1 | Median | Q3 | Max | Mean |",
                  "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"]
        lines += [f"| {c['category']} | {c['hospitals']} | {c['min_seconds']} | {c['q1_seconds']} | {c['median_seconds']} | "
                  f"{c['q3_seconds']} | {c['max_seconds']} | {c['mean_seconds']} |" for c in cats if c["column"] == col]
        lines.append("")
    return "\n".join(lines)


def plots(rows: list[dict], cats: list[dict], cut: float, folder: Path) -> list[Path]:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import matplotlib.ticker  # noqa: F401
    folder.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update({"font.size": 10, "axes.edgecolor": GRID, "axes.labelcolor": MUTED, "xtick.color": MUTED,
                         "ytick.color": MUTED, "axes.spines.top": False, "axes.spines.right": False})
    made = []
    secs = [r["_s"] for r in rows]
    med = st.median(secs)

    # 1. How long hospitals take: a skewed spread, so a log axis
    fig, ax = plt.subplots(figsize=(8, 4.2))
    lo = max(min(secs), 0.1)
    bins = [lo * (max(secs) / lo) ** (i / 40) for i in range(41)] if max(secs) > lo else 20
    ax.hist(secs, bins=bins, color=GREY, edgecolor="white", linewidth=0.6)
    ax.set_xscale("log")
    ax.xaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda x, _: f"{x:g}"))
    ax.axvline(med, color=ACCENT, linewidth=2)
    ax.text(med, ax.get_ylim()[1] * 0.95, f" median {med:.1f} s", color=INK, va="top")
    if cut != float("inf"):
        ax.axvline(cut, color=MUTED, linewidth=1, linestyle="--")
        ax.text(cut, ax.get_ylim()[1] * 0.80, f" outlier above {cut:.0f} s", color=MUTED, va="top")
    ax.set_title(f"Most hospitals took about {med:.0f} s; a long tail took much longer", loc="left", color=INK)
    ax.set_xlabel("Seconds per hospital (log scale)")
    ax.set_ylabel("Hospitals")
    ax.grid(axis="y", color=GRID, linewidth=0.6)
    made.append(folder / "time-per-hospital.png")
    fig.tight_layout(); fig.savefig(made[-1], dpi=150); plt.close(fig)

    # 2-4. Mean time by audit result, Hub status and file verdict
    for col, title in (("audit", "Mean time by audit result"), ("hub_status", "Mean time by Hub status"),
                       ("file_verdict", "Mean time by file verdict (top 12)")):
        c = sorted([x for x in cats if x["column"] == col], key=lambda x: x["mean_seconds"])[-12:]
        fig, ax = plt.subplots(figsize=(8, 0.45 * len(c) + 1.4))
        slow = max(range(len(c)), key=lambda i: c[i]["mean_seconds"]) if c else -1
        ax.barh([x["category"] for x in c], [x["mean_seconds"] for x in c],
                color=[ACCENT if i == slow else GREY for i in range(len(c))], height=0.6)
        for i, x in enumerate(c):
            ax.text(x["mean_seconds"], i, f"  {x['mean_seconds']:.0f} s  (n={x['hospitals']})", va="center", color=INK, fontsize=9)
        ax.set_xlim(0, max((x["mean_seconds"] for x in c), default=1) * 1.35)
        ax.set_title(f"{title}: slowest is {c[slow]['category'][:40]}" if c else title, loc="left", color=INK)
        ax.set_xlabel("Mean seconds per hospital")
        ax.tick_params(axis="y", length=0)
        ax.grid(axis="x", color=GRID, linewidth=0.6)
        ax.set_axisbelow(True)
        made.append(folder / f"time-by-{col}.png")
        fig.tight_layout(); fig.savefig(made[-1], dpi=150); plt.close(fig)

    # 5. More requests, more time (the 1 s spacing per site)
    fig, ax = plt.subplots(figsize=(8, 4.5))
    req = [int(r.get("requests") or 0) for r in rows]
    ax.scatter(req, secs, s=10, color=GREY, alpha=0.5, edgecolors="none")
    ax.set_yscale("log")
    ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda x, _: f"{x:g}"))
    ax.set_title("Time grows with the number of requests (1 s between requests to one site)", loc="left", color=INK)
    ax.set_xlabel("Requests for the hospital")
    ax.set_ylabel("Seconds (log scale)")
    ax.grid(color=GRID, linewidth=0.6)
    made.append(folder / "time-vs-requests.png")
    fig.tight_layout(); fig.savefig(made[-1], dpi=150); plt.close(fig)
    return made


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--plots", action="store_true")
    ap.add_argument("--outliers", action="store_true")
    ap.add_argument("--rerun-outliers", action="store_true")
    ap.add_argument("--as", dest="as_name", default="", metavar="NAME",
                    help="with --rerun-outliers: the name of the new run folder (default outliers-<date>-<time>)")
    ap.add_argument("--run", metavar="NAME", default="", help="a separate run made with audit_hub.py --run NAME")
    a = ap.parse_args(argv)
    ah.RUN_DIR = ah.run_dir(a.run) if a.run else None
    path = ah.audit_path()
    if not path.exists():
        print(f"No audit yet ({path}).")
        return
    with path.open(newline="", encoding="utf-8") as f:
        allrows = list(csv.DictReader(f))
    rows = timed(allrows)
    if not rows:
        print("No timed rows yet: run the audit with the timing patch applied.")
        return
    cats = by_category(rows)
    out = path.with_name("time-by-category.csv")
    with out.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(cats[0]))
        w.writeheader()
        w.writerows(cats)
    path.with_name("time-by-category.md").write_text(report(cats, len(rows), len(allrows)), encoding="utf-8")
    nd = sum(1 for r in allrows if r.get("audit") == "deferred")
    if nd:
        print(f"({nd} deferred hospitals are left out until they're finished with audit_hub.py --deferred)")
    s = [r["_s"] for r in rows]
    mn, q1, med, q3, mx = five(s)
    print(f"{len(rows)} timed hospitals, seconds: min {mn}, Q1 {q1}, median {med}, Q3 {q3}, max {mx} (mean {st.mean(s):.1f})")
    for col in ("hub_status", "audit"):
        print(f"\n  by {col}:{'':33} n     min     Q1  median     Q3     max    mean")
        for c in (c for c in cats if c["column"] == col):
            print(f"    {c['category'][:40]:40} {c['hospitals']:5} {c['min_seconds']:7} {c['q1_seconds']:6} {c['median_seconds']:7} "
                  f"{c['q3_seconds']:6} {c['max_seconds']:7} {c['mean_seconds']:7}")
    print(f"\n-> {out}\n-> {path.with_name('time-by-category.md')} (every column)")
    cut, slow = outliers(rows)
    if a.outliers or a.rerun_outliers:
        cols = ["ccn", "name", "state", "seconds", "time_note", "slowest_request_seconds", "slowest_request_site", "timeouts",
                "cut_off", "skipped_dead_site", "requests", "sites_contacted", "most_requests_one_site", "audit", "detail"]
        o = path.with_name("outliers.csv")
        with o.open("w", newline="", encoding="utf-8-sig") as f:
            w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
            w.writeheader()
            w.writerows(slow)
        print(f"\n{len(slow)} outliers (slower than {cut:.0f} s) -> {o}")
        for r in slow[:15]:
            print(f"  {r['ccn']} {r['name'][:40]:40} {r['_s']:7.0f} s  {r.get('requests', '')} requests  {r['audit']}")
    if a.rerun_outliers and slow:
        new_path = rerun(slow, a.as_name)
        cmp = new_path.parent / "outliers-compare.csv"
        n = compare(slow, new_path, cmp)
        print(f"\nNew results: {new_path}\nSide by side ({n} hospitals): {cmp}\n(audit.csv still holds the original results.)")
    if a.plots:
        for p in plots(rows, cats, cut, path.parent / "plots"):
            print(f"-> {p}")


if __name__ == "__main__":
    main()
