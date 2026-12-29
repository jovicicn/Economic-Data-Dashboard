import csv, datetime, io, json, os, sys, time, urllib.error, urllib.parse, urllib.request

KEY = os.environ["FRED_API_KEY"]
START = (datetime.date.today() - datetime.timedelta(days=5 * 365)).isoformat()


# Sources. Each returns a function that fetches [[date, value], ...], oldest first.
def fred(sid, units="lin"):
    return lambda: cached((sid, units))


def spread(a, b):
    """a minus b, on the dates that both have."""
    def run():
        other = dict(cached(b))
        return [[d, round(v - other[d], 4)] for d, v in cached(a) if d in other]
    return run


# Raw inputs that the spreads are built from.
US1, FED = ("DGS1", "lin"), ("DFEDTARU", "lin")
CA1, BOC = "TB.CDN.1Y.MID", "V39079"
# The Bank of Canada also has 2- and 10-year bond yields (BD.CDN.*), but they belong to CanDeal and
# may not be republished, so the short gap uses 1-year treasury bills and the long one the OECD's monthly yields.
US10M, CA10M = "OECD:USA", "OECD:CAN"

# One entry per dashboard view. The first series is the headline chart, the rest are its drivers.
# (series id, chart title, suffix, source label, fetcher)
INDICATORS = [
    {"id": "us10y", "name": "US 10-year yield", "title": "US 10-year yield drivers", "series": [
        ("DGS10", "10-year Treasury yield (target)", "%", "FRED DGS10", fred("DGS10")),
        ("DGS2", "2-year Treasury yield", "%", "FRED DGS2", fred("DGS2")),
        ("DFEDTARU", "Fed funds target, upper limit", "%", "FRED DFEDTARU", fred("DFEDTARU")),
        ("PCEPILFE", "Core PCE inflation, year on year", "%", "FRED PCEPILFE", fred("PCEPILFE", "pc1")),
        ("T10YIE", "10-year breakeven inflation", "%", "FRED T10YIE", fred("T10YIE")),
        ("DFII10", "10-year real yield", "%", "FRED DFII10", fred("DFII10")),
        ("THREEFYTP10", "10-year term premium", "%", "FRED THREEFYTP10", fred("THREEFYTP10")),
        ("FYFSGDA188S", "Federal surplus or deficit, % of GDP (annual)", "%", "FRED FYFSGDA188S", fred("FYFSGDA188S")),
        ("UNRATE", "Unemployment rate", "%", "FRED UNRATE", fred("UNRATE")),
        ("PAYEMS", "Payrolls, monthly change (thousands)", "k", "FRED PAYEMS", fred("PAYEMS", "chg")),
        ("MTSDS133FMS", "Federal surplus or deficit, 12-month total ($ trillions)", "tn", "FRED MTSDS133FMS",
         lambda: rolling_year_trillions(cached(("MTSDS133FMS", "lin")))),
        ("FYGFGDQ188S", "Debt held by the public, % of GDP", "%", "FRED FYGFGDQ188S", fred("FYGFGDQ188S")),
        ("T5YIFR", "5-year, 5-year forward inflation", "%", "FRED T5YIFR", fred("T5YIFR")),
        ("BAMLC0A0CM", "Investment-grade credit spread", "%", "FRED BAMLC0A0CM", fred("BAMLC0A0CM")),
        ("IRLTLT01JPM156N", "Japan 10-year yield (monthly)", "%", "FRED IRLTLT01JPM156N", fred("IRLTLT01JPM156N")),
        ("DCOILWTICO", "WTI oil, $ per barrel", "", "FRED DCOILWTICO", fred("DCOILWTICO")),
    ]},
    {"id": "usdcad", "name": "USD/CAD", "title": "USD/CAD drivers", "series": [
        ("FXUSDCAD", "USD/CAD, Canadian dollars per US dollar (target)", "", "Bank of Canada FXUSDCAD", lambda: cached("FXUSDCAD")),
        ("US_CA_1Y", "1-year yield gap, US minus Canada (percentage points)", "",
         f"calculated from FRED DGS1, Bank of Canada {CA1}", spread(US1, CA1)),
        ("US_CA_10Y", "10-year yield gap, US minus Canada (percentage points, monthly)", "",
         "calculated from OECD long-term interest rates", spread(US10M, CA10M)),
        ("US_CA_POLICY", "Policy rate gap, Fed upper limit minus Bank of Canada target (percentage points)", "",
         f"calculated from FRED DFEDTARU, Bank of Canada {BOC}", spread(FED, BOC)),
        ("DCOILWTICO", "WTI oil, $ per barrel", "", "FRED DCOILWTICO", fred("DCOILWTICO")),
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
    """Points for a FRED (id, units) pair, "OECD:<country>" or a Bank of Canada id, fetched at most once per run."""
    if key not in _cache:
        try:
            _cache[key] = download(key)
        except Exception as e:
            _cache[key] = e
    if isinstance(_cache[key], Exception):
        raise _cache[key]
    return _cache[key]


def download(key):
    if isinstance(key, tuple):
        sid, units = key
        query = urllib.parse.urlencode({
            "series_id": sid, "api_key": KEY, "file_type": "json",
            "units": units, "observation_start": START,
        })
        rows = get_json("https://api.stlouisfed.org/fred/series/observations?" + query)["observations"]
        return [[r["date"], float(r["value"])] for r in rows if r["value"] != "."]
    if key.startswith("OECD:"):  # monthly 10-year government bond yield
        return download_oecd(key.removeprefix("OECD:"))
    rows = get_json(f"https://www.bankofcanada.ca/valet/observations/{key}/json?start_date={START}")["observations"]
    points = [[r["d"], float(r[key]["v"])] for r in rows if r.get(key, {}).get("v")]
    return sorted(points)


def download_oecd(country):
    url = ("https://sdmx.oecd.org/public/rest/data/OECD.SDD.STES,DSD_STES@DF_FINMARK,4.0/"
           f"{country}.M.IRLT.PA.....?startPeriod={START[:7]}&dimensionAtObservation=AllDimensions&format=csvfile")
    rows = csv.DictReader(io.StringIO(get_text(url)))
    return sorted([r["TIME_PERIOD"] + "-01", float(r["OBS_VALUE"])] for r in rows if r["OBS_VALUE"])


def rolling_year_trillions(points):
    """Monthly $ millions -> rolling 12-month $ trillions."""
    return [[points[i][0], sum(v for _, v in points[i - 11:i + 1]) / 1e6] for i in range(11, len(points))]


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
