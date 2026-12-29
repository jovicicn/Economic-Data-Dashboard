import csv, datetime, io, json, sys, time, urllib.error, urllib.parse, urllib.request

import agencies
from guides import guide

START = agencies.START


# Sources. Each returns a function that fetches [[date, value], ...], oldest first.
def agency(key):
    return lambda: cached(key)


def spread(a, b):
    """a minus b, on the dates that both have."""
    def run():
        other = dict(cached(b))
        return [[d, round(v - other[d], 4)] for d, v in cached(a) if d in other]
    return run


# Raw inputs that the spreads are built from.
US1, US10, FED = agencies.treasury_1y, agencies.treasury_10y, agencies.fed_target_upper
CA1, BOC = "TB.CDN.1Y.MID", "V39079"
# The Bank of Canada also has 2- and 10-year bond yields (BD.CDN.*), but they belong to CanDeal and
# may not be republished, so the short gap uses 1-year treasury bills and the long one the OECD's monthly yields.
US10M, CA10M = "OECD:USA", "OECD:CAN"

CREDIT_SPREAD = ("HQM_SPREAD", "High-quality corporate credit spread, 10-year, rated AAA to A (monthly)", "%",
                 "calculated from US Treasury", agency(agencies.credit_spread))

WTI = ("WTI_FIRST_PURCHASE", "WTI oil, price paid to US producers, $ per barrel (monthly)", "", "EIA F003048623",
       agency(agencies.wti_first_purchase))

# One entry per dashboard view. The first series is the headline chart, the rest are its drivers.
# (series id, chart title, suffix, source label, fetcher)
# Give each new series an entry in guides.py too.
INDICATORS = [
    {"id": "us10y", "name": "US 10-year yield", "title": "US 10-year yield drivers", "series": [
        ("DGS10", "10-year Treasury yield (target)", "%", "US Treasury", agency(US10)),
        ("DGS2", "2-year Treasury yield", "%", "US Treasury", agency(agencies.treasury_2y)),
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
        ("PRICE_TO_PROFITS", "Price to profits, nonfinancial corporations (quarterly)", "x",
         "calculated from Federal Reserve Z.1 and BEA", agency(agencies.price_to_profits)),
        ("EARNINGS_YIELD_GAP", "Earnings yield minus 10-year real yield (percentage points, quarterly)", "",
         "calculated from Federal Reserve Z.1, BEA and US Treasury", agency(agencies.earnings_yield_gap)),
        ("VALUE_TO_GDP", "Equity market value, % of GDP (quarterly)", "%", "calculated from Federal Reserve Z.1 and BEA",
         agency(agencies.market_value_to_gdp)),
        ("CP", "Corporate profits after tax, annualized ($ trillions, quarterly)", "tn", "BEA A055RC",
         agency(agencies.corporate_profits)),
        ("PROFIT_MARGIN", "Profit margin of nonfinancial corporations, after tax (quarterly)", "%",
         "calculated from BEA A466RC and A455RC", agency(agencies.profit_margin)),
        ("REAL_GDP", "Real GDP growth, year on year (quarterly)", "%", "BEA A191RO", agency(agencies.real_gdp_growth)),
        ("NET_BUYBACKS", "Net share buybacks, nonfinancial corporations, 12-month total ($ billions, quarterly)", "bn",
         "calculated from Federal Reserve Z.1, FA103164105", agency(agencies.net_buybacks)),
        ("FED_ASSETS", "Fed balance sheet, total assets ($ trillions, weekly)", "tn", "Federal Reserve H.4.1",
         agency(agencies.fed_balance_sheet)),
        CREDIT_SPREAD,
        ("DGS10", "10-year Treasury yield", "%", "US Treasury", agency(US10)),
        ("DFII10", "10-year real yield", "%", "US Treasury", agency(agencies.real_10y)),
    ]},
    {"id": "usdcad", "name": "USD/CAD", "title": "USD/CAD drivers", "series": [
        ("FXUSDCAD", "USD/CAD, Canadian dollars per US dollar (target)", "", "Bank of Canada FXUSDCAD", agency("FXUSDCAD")),
        ("US_CA_1Y", "1-year yield gap, US minus Canada (percentage points)", "",
         f"calculated from US Treasury, Bank of Canada {CA1}", spread(US1, CA1)),
        ("US_CA_10Y", "10-year yield gap, US minus Canada (percentage points, monthly)", "",
         "calculated from OECD long-term interest rates", spread(US10M, CA10M)),
        ("US_CA_POLICY", "Policy rate gap, Fed upper limit minus Bank of Canada target (percentage points)", "",
         f"calculated from New York Fed, Bank of Canada {BOC}", spread(FED, BOC)),
        WTI,
    ]},
]


DECIMALS = {"FXUSDCAD": 4}  # the page shows 2 decimals unless a series is listed here


def get_json(url):
    return json.loads(get_text(url))


def get_text(url):
    # The OECD refuses Python's default user agent, so say what this is.
    request = urllib.request.Request(url, headers={"User-Agent": "dashboard-data-fetcher/1.0"})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                return response.read().decode("utf-8-sig")
        except OSError as e:
            # A 4xx other than "too many requests" will not fix itself.
            permanent = isinstance(e, urllib.error.HTTPError) and e.code < 500 and e.code != 429
            if permanent or attempt == 2:
                raise
            time.sleep(2 * (attempt + 1))
        finally:
            time.sleep(0.5)


_cache = {}


def cached(key):
    """Points for an agencies.py function, "OECD:<country>" or a Bank of Canada id, fetched at most once per run."""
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
    if key.startswith("OECD:"):  # monthly 10-year government bond yield
        return download_oecd(key.removeprefix("OECD:"))
    rows = get_json(f"https://www.bankofcanada.ca/valet/observations/{key}/json?start_date={START}")["observations"]
    points = [[r["d"], float(r[key]["v"])] for r in rows if r.get(key, {}).get("v")]
    return sorted(points)


def download_oecd(country):
    url = ("https://sdmx.oecd.org/public/rest/data/OECD.SDD.STES,DSD_STES@DF_FINMARK,4.0/"
           f"{country}.M.IRLT.PA.....?startPeriod={START[:7]}&dimensionAtObservation=AllDimensions&format=csvfile")
    rows = csv.DictReader(io.StringIO(get_text(url)))
    return sorted([agencies.month_end(*map(int, r["TIME_PERIOD"].split("-"))), float(r["OBS_VALUE"])] for r in rows if r["OBS_VALUE"])


def main():
    ok = failed = 0
    indicators = []
    for ind in INDICATORS:
        series = []
        for sid, title, suffix, source, fetch in ind["series"]:
            entry = {"id": sid, "title": title, "suffix": suffix, "source": source, **guide(ind["id"], sid), "points": []}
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
