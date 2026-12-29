import datetime, json, os, sys, time, urllib.error, urllib.parse, urllib.request

import agencies

KEY = os.environ.get("FRED_API_KEY", "")  # only the series still labelled FRED need it
START = agencies.START


# Sources. Each returns a function that fetches [[date, value], ...], oldest first.
def fred(sid, units="lin"):
    return lambda: cached((sid, units))


def agency(key):
    return lambda: cached(key)


def spread(a, b):
    """a minus b, on the dates that both have."""
    def run():
        other = dict(cached(b))
        return [[d, round(v - other[d], 4)] for d, v in cached(a) if d in other]
    return run


# Raw inputs that the spreads are built from.
US2, US10, FED = agencies.treasury_2y, agencies.treasury_10y, agencies.fed_target_upper
CA2, CA10, BOC = "BD.CDN.2YR.DQ.YLD", "BD.CDN.10YR.DQ.YLD", "V39079"

CREDIT_SPREAD = ("HQM_SPREAD", "High-quality corporate credit spread, 10-year, rated AAA to A (monthly)", "%",
                 "calculated from US Treasury", agency(agencies.credit_spread))

WTI = ("WTI_FIRST_PURCHASE", "WTI oil, price paid to US producers, $ per barrel (monthly)", "", "EIA F003048623",
       agency(agencies.wti_first_purchase))

# One entry per dashboard view. The first series is the headline chart, the rest are its drivers.
# (series id, chart title, suffix, source label, fetcher)
INDICATORS = [
    {"id": "us10y", "name": "US 10-year yield", "title": "US 10-year yield drivers", "series": [
        ("DGS10", "10-year Treasury yield (target)", "%", "US Treasury", agency(US10)),
        ("DGS2", "2-year Treasury yield", "%", "US Treasury", agency(US2)),
        ("DFEDTARU", "Fed funds target, upper limit", "%", "New York Fed", agency(FED)),
        ("PCEPILFE", "Core PCE inflation, year on year", "%", "calculated from BEA", agency(agencies.core_pce_inflation)),
        ("T10YIE", "10-year breakeven inflation", "%", "calculated from US Treasury", agency(agencies.breakeven_10y)),
        ("DFII10", "10-year real yield", "%", "US Treasury", agency(agencies.real_10y)),
        ("THREEFYTP10", "10-year term premium", "%", "Federal Reserve Board", agency(agencies.term_premium_10y)),
        ("FYFSGDA188S", "Federal surplus or deficit, % of GDP (fiscal years)", "%", "calculated from US Treasury and BEA",
         agency(agencies.budget_balance_pct_gdp)),
        ("UNRATE", "Unemployment rate", "%", "BLS LNS14000000", agency(agencies.unemployment)),
        ("PAYEMS", "Payrolls, monthly change (thousands)", "k", "calculated from BLS CES0000000001", agency(agencies.payrolls_change)),
        ("MTSDS133FMS", "Federal surplus or deficit, 12-month total ($ trillions)", "tn", "calculated from US Treasury",
         agency(agencies.budget_balance_12m)),
        ("FYGFGDQ188S", "Debt held by the public, % of GDP", "%", "calculated from US Treasury and BEA",
         agency(agencies.public_debt_pct_gdp)),
        ("T5YIFR", "5-year, 5-year forward inflation", "%", "calculated from US Treasury", agency(agencies.forward_inflation_5y5y)),
        CREDIT_SPREAD,
        ("JGB10", "Japan 10-year yield", "%", "Japan Ministry of Finance", agency(agencies.japan_10y)),
        WTI,
    ]},
    {"id": "equities", "name": "US equities", "title": "US equity market value and drivers", "series": [
        ("NCBEILQ027S", "Market value of US nonfinancial corporate equities ($ trillions, quarterly)", "tn",
         "Federal Reserve Z.1, LM103164105", agency(agencies.equity_market_value)),
        ("CP", "Corporate profits after tax, annualized ($ trillions, quarterly)", "tn", "BEA A055RC",
         agency(agencies.corporate_profits)),
        CREDIT_SPREAD,
        ("DGS10", "10-year Treasury yield", "%", "US Treasury", agency(US10)),
        ("DFII10", "10-year real yield", "%", "US Treasury", agency(agencies.real_10y)),
    ]},
    {"id": "usdcad", "name": "USD/CAD", "title": "USD/CAD drivers", "series": [
        ("DEXCAUS", "USD/CAD, Canadian dollars per US dollar (target)", "", "FRED DEXCAUS", fred("DEXCAUS")),
        ("US_CA_2Y", "2-year yield gap, US minus Canada (percentage points)", "", f"US Treasury, Bank of Canada {CA2}", spread(US2, CA2)),
        ("US_CA_10Y", "10-year yield gap, US minus Canada (percentage points)", "", f"US Treasury, Bank of Canada {CA10}", spread(US10, CA10)),
        ("US_CA_POLICY", "Policy rate gap, Fed upper limit minus Bank of Canada target (percentage points)", "",
         f"New York Fed, Bank of Canada {BOC}", spread(FED, BOC)),
        WTI,
    ]},
]


DECIMALS = {"DEXCAUS": 4}  # the page shows 2 decimals unless a series is listed here


def get_json(url):
    for attempt in range(3):
        try:
            with urllib.request.urlopen(url, timeout=30) as response:
                return json.load(response)
        except (OSError, ValueError) as e:
            # A 4xx other than "too many requests" will not fix itself.
            permanent = isinstance(e, urllib.error.HTTPError) and e.code < 500 and e.code != 429
            if permanent or attempt == 2:
                raise
            time.sleep(2 * (attempt + 1))
        finally:
            time.sleep(0.5)


_cache = {}


def cached(key):
    """Points for an agencies.py function, a FRED (id, units) pair or a Bank of Canada id, fetched at most once per run."""
    if key not in _cache:
        try:
            _cache[key] = download(key)
        except Exception as e:
            _cache[key] = e
    if isinstance(_cache[key], Exception):
        raise _cache[key]
    return _cache[key]


def download(key):
    if callable(key):
        return key()
    if isinstance(key, tuple):
        sid, units = key
        query = urllib.parse.urlencode({
            "series_id": sid, "api_key": KEY, "file_type": "json",
            "units": units, "observation_start": START,
        })
        rows = get_json("https://api.stlouisfed.org/fred/series/observations?" + query)["observations"]
        return [[r["date"], float(r["value"])] for r in rows if r["value"] != "."]
    rows = get_json(f"https://www.bankofcanada.ca/valet/observations/{key}/json?start_date={START}")["observations"]
    points = [[r["d"], float(r[key]["v"])] for r in rows if r.get(key, {}).get("v")]
    return sorted(points)


def main():
    ok = failed = 0
    indicators = []
    for ind in INDICATORS:
        series = []
        for sid, title, suffix, source, fetch in ind["series"]:
            entry = {"id": sid, "title": title, "suffix": suffix, "source": source, "points": []}
            if sid in DECIMALS:
                entry["decimals"] = DECIMALS[sid]
            try:
                entry["points"] = fetch()
                if not entry["points"]:
                    raise ValueError("no data returned")
                ok += 1
            except Exception as e:  # one bad series must not stop the others
                failed += 1
                entry["error"] = True
                print(f"::warning::{ind['id']}/{sid} failed: {type(e).__name__}: {e}")
            series.append(entry)
        indicators.append({"id": ind["id"], "name": ind["name"], "title": ind["title"], "series": series})

    print(f"{ok} series fetched, {failed} failed")
    if not ok:
        sys.exit("Every series failed, so data.json was not written")
    with open("data.json", "w") as f:
        json.dump({"updated": datetime.date.today().isoformat(), "indicators": indicators}, f)


if __name__ == "__main__":
    main()
