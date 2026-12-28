import datetime, json, os, time, urllib.parse, urllib.request

KEY = os.environ["FRED_API_KEY"]
# (series id, chart title, FRED units, suffix)
SERIES = [
    ("DGS10", "10-year Treasury yield (target)", "lin", "%"),
    ("DGS2", "2-year Treasury yield", "lin", "%"),
    ("DFEDTARU", "Fed funds target, upper limit", "lin", "%"),
    ("PCEPILFE", "Core PCE inflation, year on year", "pc1", "%"),
    ("T10YIE", "10-year breakeven inflation", "lin", "%"),
    ("DFII10", "10-year real yield", "lin", "%"),
    ("THREEFYTP10", "10-year term premium", "lin", "%"),
    ("FYFSGDA188S", "Federal surplus or deficit, % of GDP (annual)", "lin", "%"),
    ("UNRATE", "Unemployment rate", "lin", "%"),
    ("PAYEMS", "Payrolls, monthly change (thousands)", "chg", "k"),
    ("MTSDS133FMS", "Federal surplus or deficit, 12-month total ($ trillions)", "lin", "tn"),
    ("FYGFGDQ188S", "Debt held by the public, % of GDP", "lin", "%"),
    ("T5YIFR", "5-year, 5-year forward inflation", "lin", "%"),
    ("BAMLC0A0CM", "Investment-grade credit spread", "lin", "%"),
    ("IRLTLT01JPM156N", "Japan 10-year yield (monthly)", "lin", "%"),
    ("DCOILWTICO", "WTI oil, $ per barrel", "lin", ""),
]

start = (datetime.date.today() - datetime.timedelta(days=5 * 365)).isoformat()
out = []
for sid, title, units, suffix in SERIES:
    query = urllib.parse.urlencode({
        "series_id": sid, "api_key": KEY, "file_type": "json",
        "units": units, "observation_start": start,
    })
    url = "https://api.stlouisfed.org/fred/series/observations?" + query
    with urllib.request.urlopen(url, timeout=30) as response:
        rows = json.load(response)["observations"]
    points = [[r["date"], float(r["value"])] for r in rows if r["value"] != "."]
    if sid == "MTSDS133FMS":  # monthly, $ millions -> rolling 12-month $ trillions
        points = [[points[i][0], sum(v for _, v in points[i - 11:i + 1]) / 1e6]
                  for i in range(11, len(points))]
    if not points:
        raise SystemExit(f"No data returned for {sid}")
    out.append({"id": sid, "title": title, "suffix": suffix, "points": points})
    time.sleep(0.5)

with open("data.json", "w") as f:
    json.dump({"updated": datetime.date.today().isoformat(), "series": out}, f)
