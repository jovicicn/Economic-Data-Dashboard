import csv, datetime, io, json, sys, time, urllib.error, urllib.parse, urllib.request

import agencies, momentum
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
US1, US2, US10, FED = agencies.treasury_1y, agencies.treasury_2y, agencies.treasury_10y, agencies.fed_target_upper
CA1, BOC = "TB.CDN.1Y.MID", "V39079"
# The Bank of Canada also has 2- and 10-year bond yields (BD.CDN.*), but they belong to CanDeal and
# may not be republished, so the short gap uses 1-year treasury bills and the long one the OECD's monthly yields.
US10M, CA10M = "OECD:USA", "OECD:CAN"

CREDIT_SPREAD = ("HQM_SPREAD", "High-quality corporate credit spread, 10-year, rated AAA to A (monthly)", "%",
                 "calculated from US Treasury", agency(agencies.credit_spread))

WTI = ("WTI_FIRST_PURCHASE", "WTI oil, price paid to US producers, $ per barrel (monthly)", "", "EIA F003048623",
       agency(agencies.wti_first_purchase))

GAP_1Y, GAP_10Y, GAP_POLICY = spread(US1, CA1), spread(US10M, CA10M), spread(FED, BOC)

# The ECB's own figures for the short gaps, the OECD's monthly averages for the long ones.
DFR, EU2, DE10M, IT10M = agencies.ecb_deposit_rate, agencies.euro_2y, "OECD:DEU", "OECD:ITA"


# Rates of change for the Macro momentum view.
def pace(measure, key, *args):
    """A momentum.py measure of another series, such as pace(momentum.change, FED, 6)."""
    return lambda: agencies.recent(measure(cached(key), *args))


def acceleration(measure, key, short, long):
    """The short-run pace minus the 12-month pace. Above zero means speeding up."""
    return lambda: agencies.recent(momentum.minus(measure(cached(key), short), measure(cached(key), long)))


# What the tables at the top of that view are worked out from.
MOMENTUM_INPUTS = {
    "net_liquidity": agency(agencies.net_liquidity), "fed": agency(FED), "us2": agency(US2), "us10": agency(US10),
    "core_pce": agency(agencies.core_pce_index), "payrolls": agency(agencies.payrolls_change),
    "profits": agency(agencies.corporate_profits), "permits": agency(agencies.building_permits),
    "orders": agency(agencies.capital_goods_orders), "claims": agency(agencies.jobless_claims),
    "usdcad": agency("FXUSDCAD"), "breakeven": agency(agencies.breakeven_10y), "japan10": agency(agencies.japan_10y),
    "gap1": GAP_1Y, "gap10": GAP_10Y, "gap_policy": GAP_POLICY,
}

# One entry per dashboard view. The first series is the headline chart, the rest are its drivers.
# (series id, chart title, suffix, source label, fetcher)
# Give each new series an entry in guides.py too.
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
         f"calculated from US Treasury, Bank of Canada {CA1}", GAP_1Y),
        ("US_CA_10Y", "10-year yield gap, US minus Canada (percentage points, monthly)", "",
         "calculated from OECD long-term interest rates", GAP_10Y),
        ("US_CA_POLICY", "Policy rate gap, Fed upper limit minus Bank of Canada target (percentage points)", "",
         f"calculated from New York Fed, Bank of Canada {BOC}", GAP_POLICY),
        WTI,
    ]},
    {"id": "usdeur", "name": "USD/EUR", "title": "USD/EUR drivers", "series": [
        ("USDEUR", "USD/EUR, euros per US dollar (target)", "", "calculated from Federal Reserve H.10", agency(agencies.usdeur)),
        ("US_EU_2Y", "2-year yield gap, US minus euro area AAA (percentage points)", "", "calculated from US Treasury and ECB",
         spread(US2, EU2)),
        ("US_DE_10Y", "10-year yield gap, US minus Germany (percentage points, monthly)", "",
         "calculated from OECD long-term interest rates", spread(US10M, DE10M)),
        ("US_EU_POLICY", "Policy rate gap, Fed upper limit minus ECB deposit rate (percentage points)", "",
         "calculated from New York Fed and ECB", spread(FED, DFR)),
        ("US_EU_CORE", "Core inflation gap, US PCE minus euro area HICP (percentage points, monthly)", "",
         "calculated from BEA and ECB", spread(agencies.core_pce_inflation, agencies.euro_core_inflation)),
        ("IT_DE_10Y", "Italy-Germany 10-year yield gap (percentage points, monthly)", "",
         "calculated from OECD long-term interest rates", spread(IT10M, DE10M)),
    ]},
    {"id": "momentum", "name": "Macro momentum", "title": "Macro momentum", "series": [
        ("NET_LIQUIDITY", "Net liquidity ($ trillions, weekly)", "tn", "calculated from Federal Reserve H.4.1",
         agency(agencies.net_liquidity)),
        ("NET_LIQUIDITY_3M", "Net liquidity, 3-month change ($ trillions)", "tn", "calculated from Federal Reserve H.4.1",
         pace(momentum.change, agencies.net_liquidity, 3)),
        ("FED_6M", "Fed funds target, 6-month change (percentage points)", "", "calculated from New York Fed",
         pace(momentum.change, FED, 6)),
        ("US2_6M", "2-year Treasury yield, 6-month change (percentage points)", "", "calculated from US Treasury",
         pace(momentum.change, US2, 6)),
        ("CURVE", "Yield curve, 10-year minus 2-year (percentage points)", "", "calculated from US Treasury", spread(US10, US2)),
        ("PCE_ACCEL", "Core PCE prices, 3-month annualized pace minus 12-month pace (percentage points)", "", "calculated from BEA",
         acceleration(momentum.annualized, agencies.core_pce_index, 3, 12)),
        ("PAYROLLS_ACCEL", "Payrolls, 3-month average gain minus 12-month average (thousands a month)", "k",
         "calculated from BLS CES0000000001", acceleration(momentum.average, agencies.payrolls_change, 3, 12)),
        ("PROFITS_ACCEL", "Corporate profits, latest quarter annualized minus 12-month pace (percentage points)", "",
         "calculated from BEA A055RC", acceleration(momentum.annualized, agencies.corporate_profits, 3, 12)),
        ("PERMITS", "Building permits, annual rate (thousands of homes, monthly)", "k", "US Census Bureau",
         agency(agencies.building_permits)),
        ("CORE_ORDERS", "Core capital goods orders ($ billions, monthly)", "bn", "US Census Bureau",
         agency(agencies.capital_goods_orders)),
        ("CLAIMS", "Initial jobless claims (thousands, weekly)", "k", "US Department of Labor", agency(agencies.jobless_claims)),
        ("US10_FROM_200D", "10-year Treasury yield, distance from its 200-day average (percentage points)", "",
         "calculated from US Treasury", pace(momentum.distance, US10, 200, False)),
        ("USDCAD_FROM_200D", "USD/CAD, distance from its 200-day average", "%", "calculated from Bank of Canada FXUSDCAD",
         pace(momentum.distance, "FXUSDCAD", 200, True)),
    ], "tables": lambda: momentum.tables(lambda name: MOMENTUM_INPUTS[name]())},
]


DECIMALS = {"FXUSDCAD": 4, "USDEUR": 4, "PAYROLLS_ACCEL": 0}  # the page shows 2 decimals unless a series is listed here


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
        view = {"id": ind["id"], "name": ind["name"], "title": ind["title"], "series": series}
        if "tables" in ind:
            view["tables"] = ind["tables"]()
        indicators.append(view)

    print(f"{ok} series fetched, {failed} failed")
    if not ok:
        sys.exit("Every series failed, so data.json was not written")
    with open("data.json", "w") as f:
        json.dump({"updated": datetime.date.today().isoformat(), "indicators": indicators}, f)


if __name__ == "__main__":
    main()
