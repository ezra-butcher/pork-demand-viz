"""Fetch USDA AMS pork cutout primal values and volumes plus FRED CPI/population,
and write data.json for the pork demand index page.

Weekly sources (USDA LMR datamart, no key needed)
  comprehensive  LM_PK680  National Weekly Pork Report FOB Plant - Comprehensive (slug 2680), May 2019 -
  negotiated     LM_PK610  National Weekly Pork FOB Plant - Negotiated Sales     (slug 2500), Apr 2013 -
Daily source (same datamart)
  daily_pm       LM_PK602  National Daily Pork FOB Plant - Negotiated Sales - Afternoon (slug 2498), Jan 2013 -
Other
  FRED CPIAUCSL (CPI-U, SA, monthly), POPTHM (US population, thousands, monthly)

Daily reports publish primal values but not pounds by primal, so a day's primal volume is
the sum of total_pounds over the cuts in that primal's section (Loin, Butt, Picnic, Ham,
Belly, Sparerib Cuts). Over a week this comes to about 95% of the weekly report's primal
volumes (checked for the week ending 2026-12-04).

Usage:  python3 build_data.py [out.json]   (default data/data.json)
"""
import csv, io, json, subprocess, sys, urllib.parse
from collections import defaultdict
from datetime import date, datetime

DM = "https://mpr.datamart.ams.usda.gov/services/v1.1/reports"
FRED = "https://fred.stlouisfed.org/graph/fredgraph.csv?id={sid}&cosd=2012-01-01"
PRIMALS = ["loin", "butt", "picnic", "rib", "ham", "belly"]
WEEKLY = {"comprehensive": (2680, "05/01/2019"), "negotiated": (2500, "01/01/2013")}
DAILY_START = 2013
CUT_SECTIONS = {"loin": "Loin Cuts", "butt": "Butt Cuts", "picnic": "Picnic Cuts",
                "rib": "Sparerib Cuts", "ham": "Ham Cuts", "belly": "Belly Cuts"}


def get(url):
    # curl uses the system trust store (python.org builds often lack certificates)
    return subprocess.run(["curl", "-sSfL", "-m", "300", "--retry", "3", url],
                          check=True, capture_output=True, text=True).stdout


def num(s):
    return None if s in (None, "") else float(str(s).replace(",", ""))


def section(slug, name, start, end):
    q = urllib.parse.urlencode({"q": f"report_date={start}:{end}"})
    body = json.loads(get(f"{DM}/{slug}/{urllib.parse.quote(name)}?{q}"))
    return body.get("results", []) if isinstance(body, dict) else []


def iso(mdY):
    return datetime.strptime(mdY, "%m/%d/%Y").date().isoformat()


def fetch_weekly(slug, start):
    end = date.today().strftime("%m/%d/%Y")
    cut = {iso(r["report_for_date"]): r for r in section(slug, "Weekly Average Cutout and Primal Values", start, end)}
    vol = {iso(r["report_for_date"]): r for r in section(slug, "Primal Volumes", start, end)}
    rows = []
    for d in sorted(set(cut) & set(vol)):
        c, v = cut[d], vol[d]
        p = [num(c.get(f"avg_cutout_{k}")) for k in PRIMALS]
        q = [num(v.get(f"pounds_{k}")) for k in PRIMALS]
        if None in p or None in q:
            continue
        rows.append([d, num(c.get("avg_cutout_carcass"))] + p + q)
    return rows


def day_of(r):
    return iso(r["report_date"][:10]) if r.get("report_date") else None


def fetch_daily(slug):
    """Daily primal values plus primal pounds summed from the cut sections, by calendar year."""
    prices, pounds = {}, defaultdict(lambda: defaultdict(float))
    for y in range(DAILY_START, date.today().year + 1):
        a, b = f"01/01/{y}", f"12/31/{y}"
        for r in section(slug, "Cutout and Primal Values", a, b):
            d = day_of(r)
            p = [num(r.get(f"pork_{k}")) for k in PRIMALS]
            if d and None not in p:
                prices[d] = [num(r.get("pork_carcass"))] + p
        for k, sec in CUT_SECTIONS.items():
            for r in section(slug, sec, a, b):
                d, lb = day_of(r), num(r.get("total_pounds"))
                if d and lb:
                    pounds[d][k] += lb
        print(f"  {slug} {y}: {sum(1 for d in prices if d.startswith(str(y)))} days", file=sys.stderr)
    rows, dropped = [], 0
    for d in sorted(prices):
        q = [pounds[d].get(k, 0.0) for k in PRIMALS]
        if min(q) <= 0:          # a primal with no reported trades that day: no quantity to index
            dropped += 1
            continue
        rows.append([d] + prices[d] + q)
    if dropped:
        print(f"  {slug}: dropped {dropped} days with no volume for at least one primal", file=sys.stderr)
    return rows


def fred(sid):
    out = {}
    for r in csv.DictReader(io.StringIO(get(FRED.format(sid=sid)))):
        val = r[sid]
        if val not in ("", "."):
            out[r["observation_date"][:7]] = float(val)
    return out


def main(path):
    sources = {name: fetch_weekly(slug, start) for name, (slug, start) in WEEKLY.items()}
    sources["daily_pm"] = fetch_daily(2498)

    data = {
        "built": date.today().isoformat(),
        "primals": PRIMALS,
        "cols": ["date", "carcass"] + [f"p_{k}" for k in PRIMALS] + [f"lb_{k}" for k in PRIMALS],
        "daily": [k for k in sources if k.startswith("daily_")],
        "sources": sources,
        "cpi": fred("CPIAUCSL"),
        "pop": fred("POPTHM"),
    }
    for k, v in sources.items():
        print(f"{k}: {len(v)} rows, {v[0][0]} to {v[-1][0]}", file=sys.stderr)
    with open(path, "w") as f:
        json.dump(data, f, separators=(",", ":"))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "data/data.json")
