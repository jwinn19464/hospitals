"""Merge the audit with the NPI Registry check, and look for a link between them.

The question: do hospitals whose names differ between sources (the Hub, the price file and the NPI
Registry: renamed, merged or known by a "doing business as" name) turn out harder to check, or take
longer?

    python scripts/npi_merge.py            # -> data/review/audit-npi.csv and audit-npi-stats.md
    python scripts/npi_merge.py --plots    # also charts in data/review/plots/

audit-npi.csv is audit.csv with one NPI summary per hospital added:
  npi_verdict          the best result among the hospital's NPIs (matches > partly matches > ...)
  npi_count            how many NPIs were looked up for it
  npi_name_score       how well the best registry name matches the Hub's name (0-1, other names included)
  npi_legal_name_score the same for the registry's legal name only
  npi_other_name_only  yes when the hospital matches only under another registered name (a DBA or
                       former name), not its legal name
  file_name_score      how well the name inside the price file matches the Hub's name
  name_differs         yes when the NPI Registry names the hospital differently (score < 0.8)
  file_name_differs    yes when the price file names it differently; kept apart, because the audit
                       itself uses the file's name to judge the file

It also adds the other things that can make a hospital harder or slower, so names aren't blamed for
them: system (its health system, if any), website_used, hospitals_on_website and shared_website (a
site shared by several hospitals), file_on_other_site (the price file kept on a vendor's or the
parent system's site) and file_lists_several (one file for several locations).

The statistics: a table of audit result by NPI verdict (counts and row shares) with a chi-square
test of independence, and the time per hospital (five-number summary) for hospitals whose names
differ and those whose don't, with a Mann-Whitney U test; each other factor on its own; names compared
within shared and own websites; and a regression of time on all the factors together.
"""

from __future__ import annotations

import argparse
import csv
import math
import statistics as st
import urllib.parse as up
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import audit_stats as ast  # noqa: E402
import review_hospitals as rh  # noqa: E402

RANK = ["matches", "partly matches: same name, different ZIP", "partly matches: same ZIP, different name",
        "different name and ZIP", "registered in another state", "an individual's NPI, not the hospital's",
        "deactivated", "not in the registry", "no NPI on the Hub or in the price file"]
ADDED = ["npi_verdict", "npi_count", "npi_name_score", "npi_legal_name_score", "npi_other_name_only",
         "file_name_score", "name_differs", "file_name_differs", "system", "website_used", "hospitals_on_website", "shared_website",
         "file_on_other_site", "file_lists_several"]


def rank(v: str) -> int:
    return RANK.index(v) if v in RANK else len(RANK)


def summarise(npi_rows: list[dict]) -> dict[str, dict]:
    by = defaultdict(list)
    for r in npi_rows:
        by[r["ccn"]].append(r)
    out = {}
    for ccn, rows in by.items():
        found = [r for r in rows if r.get("in_registry") == "yes"]
        best = min(rows, key=lambda r: rank(r["verdict"]))
        top = max(found, key=lambda r: float(r.get("name_score") or 0), default={})
        ns, ls = float(top.get("name_score") or 0), float(top.get("legal_name_score") or top.get("name_score") or 0)
        out[ccn] = {"npi_verdict": best["verdict"] if not best["verdict"].startswith("couldn't") else "couldn't check",
                    "npi_count": sum(1 for r in rows if r.get("npi")),
                    "npi_name_score": round(ns, 2) if found else "",
                    "npi_legal_name_score": round(ls, 2) if found else "",
                    "npi_other_name_only": ("yes" if ns >= 0.8 > ls else "no") if found else ""}
    return out


def site(u: str) -> str:
    """A website's own name without www. and subdomains kept short: 'resources.selectmedical.com' -> 'selectmedical.com'."""
    h = up.urlparse(u if "://" in (u or "") else "https://" + (u or "")).netloc.lower().removeprefix("www.")
    parts = h.split(".")
    return ".".join(parts[-3:]) if len(parts) > 2 and len(parts[-1]) == 2 and len(parts[-2]) <= 3 else ".".join(parts[-2:])


def merge(audit: list[dict], npi: dict[str, dict], catalog: dict[str, dict] | None = None) -> list[dict]:
    """Each hospital's audit row with its NPI summary and the things that might explain both:
    a health system, a website shared by many hospitals, a price file kept on another site (a vendor
    or the parent system), and a file that lists several locations."""
    catalog = catalog or {}
    used = {r["ccn"]: site(r.get("website_found") or r.get("hub_website", "")) for r in audit}
    on_site = Counter(v for v in used.values() if v)
    out = []
    for r in audit:
        m = dict(r, **npi.get(r["ccn"], {"npi_verdict": "not looked up"}))
        w = used[r["ccn"]]
        f = r.get("file_checked") or r.get("hub_file", "")
        m.update(system=catalog.get(r["ccn"], {}).get("system", ""), website_used=w,
                 hospitals_on_website=on_site[w] if w else "", shared_website=("yes" if on_site[w] > 1 else "no") if w else "",
                 file_on_other_site=("yes" if site(f) != w else "no") if f and w else "",
                 file_lists_several=("yes" if "|" in r.get("file_hospital_name", "") or
                                     r.get("file_hospital_name", "").count(" / ") > 1 else "no")
                 if r.get("file_hospital_name") else "")
        fn = r.get("file_hospital_name", "")
        m["file_name_score"] = round(max([rh.name_score(r["name"], r.get("city", ""), n.strip())
                                          for n in fn.split("/") if n.strip()] or [0]), 2) if fn else ""
        # Names in the NPI Registry are independent of the audit, so they answer the question; a name
        # inside the price file is part of how the audit judges the file, so it is kept apart.
        ns = m.get("npi_name_score")
        m["name_differs"] = ("yes" if float(ns) < 0.8 else "no") if ns not in ("", None) else ""
        m["file_name_differs"] = ("yes" if float(m["file_name_score"]) < 0.8 else "no") if m["file_name_score"] != "" else ""
        out.append(m)
    return out


def crosstab(rows: list[dict], a: str, b: str) -> tuple[list[str], list[str], dict]:
    t = Counter((r.get(a, ""), r.get(b, "")) for r in rows)
    ra = [k for k, _ in Counter(r.get(a, "") for r in rows).most_common()]
    rb = [k for k, _ in Counter(r.get(b, "") for r in rows).most_common()]
    return ra, rb, t


def chi2(ra, rb, t) -> str:
    try:
        from scipy.stats import chi2_contingency
    except ImportError:
        return "(install scipy for the chi-square test: pip install scipy)"
    keep_r = [x for x in ra if sum(t[(x, y)] for y in rb) > 0]
    keep_c = [y for y in rb if sum(t[(x, y)] for x in ra) > 0]
    if len(keep_r) < 2 or len(keep_c) < 2:
        return "(not enough categories for a chi-square test)"
    c, p, dof, exp = chi2_contingency([[t[(x, y)] for y in keep_c] for x in keep_r])
    n = sum(t.values())
    v = (c / (n * (min(len(keep_r), len(keep_c)) - 1))) ** 0.5
    small = sum(1 for row in exp for e in row if e < 5)
    note = f" {small} expected cell counts are under 5, so read the p-value with care." if small else ""
    return f"Chi-square = {c:.1f}, df = {dof}, p = {p:.3g}; Cramér's V = {v:.2f} (0 = no link, 1 = complete).{note}"


def mwu(x: list[float], y: list[float]) -> str:
    try:
        from scipy.stats import mannwhitneyu
    except ImportError:
        return "(install scipy for the Mann-Whitney test)"
    if len(x) < 3 or len(y) < 3:
        return "(too few hospitals for a test)"
    u, p = mannwhitneyu(x, y, alternative="two-sided")
    return f"Mann-Whitney U = {u:.0f}, p = {p:.3g} (two-sided)."


def NAMEISH(r: dict) -> bool:
    """The audit's result rests on the name inside the file."""
    d = r.get("detail", "")
    return "names another hospital" in d or "clearly name this hospital" in d


def report(rows: list[dict]) -> str:
    lines = ["# Audit and NPI Registry", "", f"{len(rows)} hospitals.", ""]
    ra, rb, t = crosstab(rows, "audit", "npi_verdict")
    lines += ["## Audit result by NPI verdict (counts)", "", "| Audit \\ NPI | " + " | ".join(rb) + " | Total |",
              "| --- |" + " ---: |" * (len(rb) + 1)]
    for x in ra:
        tot = sum(t[(x, y)] for y in rb)
        lines.append(f"| {x} | " + " | ".join(str(t[(x, y)]) for y in rb) + f" | {tot} |")
    lines += ["", "Row shares (% of each audit result):", "", "| Audit \\ NPI | " + " | ".join(rb) + " |",
              "| --- |" + " ---: |" * len(rb)]
    for x in ra:
        tot = sum(t[(x, y)] for y in rb) or 1
        lines.append(f"| {x} | " + " | ".join(f"{100 * t[(x, y)] / tot:.0f}%" for y in rb) + " |")
    lines += ["", chi2(ra, rb, t), ""]

    looked = sum(1 for r in rows if r["name_differs"])
    lines += [f"NPI Registry names known for {looked} of {len(rows)} hospitals."
              + ("" if looked > len(rows) / 2 else " Run python scripts/npi_check.py for all hospitals before reading "
                 "the sections that use registry names."), ""]
    for col, title, note in (
            ("name_differs", "Audit result when the NPI Registry names the hospital differently", ""),
            ("file_name_differs", "Audit result when the price file names the hospital differently",
             "Hospitals whose result is itself about the name (the file names another hospital, or doesn't clearly "
             "name this one) are left out here, since the audit used the file's name to reach them.")):
        sub = [r for r in rows if r[col] and not (col == "file_name_differs" and NAMEISH(r))]
        ra, rb, t = crosstab(sub, col, "audit")
        lines += [f"## {title}", ""] + ([note, ""] if note else []) + \
            ["| Names differ | " + " | ".join(rb) + " | Total |", "| --- |" + " ---: |" * (len(rb) + 1)]
        for x in ra:
            tot = sum(t[(x, y)] for y in rb) or 1
            lines.append(f"| {x} | " + " | ".join(f"{t[(x, y)]} ({100 * t[(x, y)] / tot:.0f}%)" for y in rb) + f" | {tot} |")
        lines += ["", chi2(ra, rb, t), ""]

    timed = ast.timed([dict(r) for r in rows])
    lines += ["## Time per hospital (seconds)", "", "| Group | Hospitals | Min | Q1 | Median | Q3 | Max | Mean |",
              "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"]
    groups = {}
    for label, test in (("names differ", lambda r: r["name_differs"] == "yes"),
                        ("names agree", lambda r: r["name_differs"] == "no"),
                        ("price file names it differently", lambda r: r["file_name_differs"] == "yes" and not NAMEISH(r)),
                        ("price file name agrees", lambda r: r["file_name_differs"] == "no"),
                        ("matches only under another registered name", lambda r: r.get("npi_other_name_only") == "yes")):
        v = [r["_s"] for r in timed if test(r)]
        groups[label] = v
        if v:
            mn, q1, med, q3, mx = ast.five(v)
            lines.append(f"| {label} | {len(v)} | {mn} | {q1} | {med} | {q3} | {mx} | {st.mean(v):.1f} |")
    for v in sorted({r["npi_verdict"] for r in timed}, key=rank):
        x = [r["_s"] for r in timed if r["npi_verdict"] == v]
        mn, q1, med, q3, mx = ast.five(x)
        lines.append(f"| NPI: {v} | {len(x)} | {mn} | {q1} | {med} | {q3} | {mx} | {st.mean(x):.1f} |")
    lines += ["", "Names differ vs names agree: " + mwu(groups.get("names differ", []), groups.get("names agree", [])), ""]
    lines += other_reasons(rows, timed)
    return "\n".join(lines)


FACTORS = [("name_differs", "NPI Registry names it differently"), ("shared_website", "website shared with other hospitals"),
           ("file_on_other_site", "price file on another site (vendor or parent system)"),
           ("file_lists_several", "price file lists several locations"), ("in_system", "part of a health system")]


def flag(r: dict, col: str) -> str:
    if col == "in_system":
        return "yes" if r.get("system") else "no"
    return r.get(col, "")


def other_reasons(rows: list[dict], timed: list[dict]) -> list[str]:
    """Shared system websites, vendor-hosted files and multi-location files travel with renamed
    hospitals, so each is shown on its own, then names are compared within each kind of website,
    then all of them together in one regression."""
    hard = {"couldn't check", "file has a problem", "no file found", "deferred"}
    lines = ["## Other reasons a hospital can be harder or slower", "",
             "Each factor on its own: how common it is, how often the audit couldn't settle the hospital "
             "(couldn't check, a file problem or no file), and the time.", "",
             "| Factor | Yes / No | Hospitals | Not settled | Median s (yes) | Median s (no) |",
             "| --- | --- | ---: | ---: | ---: | ---: |"]
    for col, label in FACTORS:
        for g in ("yes", "no"):
            sub = [r for r in rows if flag(r, col) == g]
            if not sub:
                continue
            t = [r["_s"] for r in timed if flag(r, col) == g]
            share = 100 * sum(1 for r in sub if r["audit"] in hard) / len(sub)
            lines.append(f"| {label} | {g} | {len(sub)} | {share:.0f}% | " +
                         (f"{st.median(t):.1f}" if t and g == "yes" else "") + " | " +
                         (f"{st.median(t):.1f}" if t and g == "no" else "") + " |")
    lines += ["", "### Names differ vs agree, within each kind of website", "",
              "If names still matter once the website is the same kind, the gap shows up within each row.", "",
              "| Website | Names | Hospitals | Not settled | Median s | Test |", "| --- | --- | ---: | ---: | ---: | --- |"]
    for w in ("yes", "no"):
        test = mwu([r["_s"] for r in timed if r.get("shared_website") == w and r["name_differs"] == "yes"],
                   [r["_s"] for r in timed if r.get("shared_website") == w and r["name_differs"] == "no"])
        for g in ("yes", "no"):
            sub = [r for r in rows if r.get("shared_website") == w and r["name_differs"] == g]
            t = [r["_s"] for r in timed if r.get("shared_website") == w and r["name_differs"] == g]
            if sub:
                share = 100 * sum(1 for r in sub if r["audit"] in hard) / len(sub)
                lines.append(f"| {'shared' if w == 'yes' else 'own'} | {'differ' if g == 'yes' else 'agree'} | {len(sub)} | "
                             f"{share:.0f}% | {st.median(t):.1f} | {test if g == 'yes' else ''} |" if t else
                             f"| {'shared' if w == 'yes' else 'own'} | {'differ' if g == 'yes' else 'agree'} | {len(sub)} | "
                             f"{share:.0f}% | | |")
    lines += ["", "### All factors together", ""] + regression(timed) + [""]
    lines += ["A link here is an association, not proof of a cause; the regression only adjusts for the factors listed.", ""]
    return lines


def regression(timed: list[dict]) -> list[str]:
    """Least squares on log(seconds) with every factor at once: each one's effect on time with the
    others held equal, as a multiplier (1.30 = 30% slower) with a 95% confidence interval."""
    try:
        import numpy as np
    except ImportError:
        return ["(install numpy for the regression)"]
    use = [r for r in timed if all(flag(r, c) in ("yes", "no") for c, _ in FACTORS) and r["_s"] > 0]
    if len(use) < len(FACTORS) + 10:
        return ["(too few hospitals with every factor known for a regression)"]
    X = np.array([[1.0] + [1.0 if flag(r, c) == "yes" else 0.0 for c, _ in FACTORS] for r in use])
    y = np.log(np.array([r["_s"] for r in use]))
    keep, notes = [0], []
    for j in range(1, X.shape[1]):
        if not 0 < X[:, j].sum() < len(use):
            notes.append(f"{FACTORS[j - 1][1]} left out: every hospital has the same value")
            continue
        twin = next((k for k in keep[1:] if abs(np.corrcoef(X[:, j], X[:, k])[0, 1]) > 0.9), None)
        if twin is not None:   # two factors that nearly always go together can't be told apart
            notes.append(f"{FACTORS[j - 1][1]} left out: it almost always goes with {FACTORS[twin - 1][1]}, "
                         f"so their effects can't be separated")
            continue
        keep.append(j)
    X = X[:, keep]
    beta, *_ = np.linalg.lstsq(X, y, rcond=None)
    resid = y - X @ beta
    dof = len(y) - X.shape[1]
    cov = (resid @ resid / dof) * np.linalg.pinv(X.T @ X)
    se = np.sqrt(np.diag(cov))
    out = [f"Hospitals used: {len(use)} (those with every factor known). Time multiplier with the other factors held equal:", "",
           "| Factor | Multiplier | 95% interval |", "| --- | ---: | --- |"]
    for k, j in enumerate(keep[1:], start=1):
        b, e = beta[k], se[k]
        out.append(f"| {FACTORS[j - 1][1]} | {math.exp(b):.2f} | {math.exp(b - 1.96 * e):.2f} to {math.exp(b + 1.96 * e):.2f} |")
    out += ["", "A multiplier whose interval includes 1.00 shows no clear effect on its own."]
    out += [f"- {n}" for n in notes]
    return out


def plots(rows: list[dict], folder: Path) -> list[Path]:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import matplotlib.ticker  # noqa: F401
    folder.mkdir(parents=True, exist_ok=True)
    made = []
    # Share of each audit result, for names that differ vs agree
    res = [k for k, _ in Counter(r["audit"] for r in rows).most_common()]
    grp = [("no", "Names agree"), ("yes", "Names differ")]
    fig, ax = plt.subplots(figsize=(8, 0.5 * len(res) + 1.6))
    for j, (g, label) in enumerate(grp):
        sub = [r for r in rows if r["name_differs"] == g]
        n = len(sub) or 1
        share = [100 * sum(1 for r in sub if r["audit"] == k) / n for k in res]
        ax.barh([i + (0.2 if j else -0.2) for i in range(len(res))], share, height=0.38,
                color=ast.ACCENT if j else ast.GREY, label=f"{label} (n={len(sub)})")
    ax.set_yticks(range(len(res)), res)
    ax.invert_yaxis()
    ax.set_xlabel("% of hospitals in the group")
    ax.set_title("Audit result when the hospital's names agree or differ across sources", loc="left", color=ast.INK)
    ax.legend(frameon=False, loc="lower right")
    ax.grid(axis="x", color=ast.GRID, linewidth=0.6)
    ax.set_axisbelow(True)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    made.append(folder / "audit-by-name-differs.png")
    fig.tight_layout(); fig.savefig(made[-1], dpi=150); plt.close(fig)
    # Time per hospital, names differ vs agree
    timed = ast.timed([dict(r) for r in rows])
    data = [[r["_s"] for r in timed if r["name_differs"] == g] for g, _ in grp]
    if all(data):
        fig, ax = plt.subplots(figsize=(7, 4))
        names = [f"{label}\n(n={len(d)})" for (_, label), d in zip(grp, data)]
        style = dict(widths=0.5, medianprops={"color": ast.ACCENT, "linewidth": 2},
                     flierprops={"markersize": 3, "alpha": 0.4})
        try:
            ax.boxplot(data, tick_labels=names, **style)       # matplotlib 3.9+
        except TypeError:
            ax.boxplot(data, labels=names, **style)
        ax.set_yscale("log")
        ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda x, _: f"{x:g}"))
        ax.set_ylabel("Seconds per hospital (log scale)")
        meds = [st.median(d) for d in data]
        ax.set_title(f"Median time: {meds[0]:.1f} s when names agree, {meds[1]:.1f} s when they differ", loc="left",
                     color=ast.INK)
        ax.grid(axis="y", color=ast.GRID, linewidth=0.6)
        for sp in ("top", "right"):
            ax.spines[sp].set_visible(False)
        made.append(folder / "time-by-name-differs.png")
        fig.tight_layout(); fig.savefig(made[-1], dpi=150); plt.close(fig)
    return made


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--plots", action="store_true")
    ap.add_argument("--run", metavar="NAME", default="", help="merge a separate run made with audit_hub.py --run NAME")
    a = ap.parse_args(argv)
    npi_path = rh.REVIEW_DIR / "npi-check.csv"          # NPIs don't depend on the run, so one check serves all
    review = rh.REVIEW_DIR / "runs" / a.run if a.run else rh.REVIEW_DIR
    with (review / "audit.csv").open(newline="", encoding="utf-8") as f:
        audit = list(csv.DictReader(f))
    if not npi_path.exists():
        print("No npi-check.csv yet: run python scripts/npi_check.py first.")
        return
    with npi_path.open(newline="", encoding="utf-8-sig") as f:
        npi = summarise(list(csv.DictReader(f)))
    catalog = {}
    with rh.CATALOG.open(newline="", encoding="utf-8") as f:
        for c in csv.DictReader(f):
            catalog.setdefault(c["ccn"], c)
    rows = merge(audit, npi, catalog)
    out = review / "audit-npi.csv"
    cols = list(audit[0].keys()) + [c for c in ADDED if c not in audit[0]]
    with out.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    text = report(rows)
    (review / "audit-npi-stats.md").write_text(text, encoding="utf-8")
    print(text)
    print(f"-> {out}\n-> {review / 'audit-npi-stats.md'}")
    if a.plots:
        for p in plots(rows, review / "plots"):
            print(f"-> {p}")


if __name__ == "__main__":
    main()
