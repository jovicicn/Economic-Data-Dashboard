"""Series fetched straight from the agencies that publish them.

Each public function returns [[date, value], ...], oldest first. Quarterly, monthly and fiscal-year
figures are dated at the end of the period they cover. Downloads that several series share happen once per run.
"""
import calendar, csv, datetime, functools, io, json, math, os, re, time, urllib.error, urllib.parse, urllib.request, zipfile
import xml.etree.ElementTree as ET

import pypdf  # the Labor Department's latest jobless claims are only in a PDF
import xlrd  # the Treasury and the EIA publish some series only as old-style Excel files

TODAY = datetime.date.today()
START = (TODAY - datetime.timedelta(days=5 * 365)).isoformat()
FIRST_YEAR = int(START[:4])
MONTHS = {name: n for n, name in enumerate(calendar.month_name) if name}


def get(url, body=None, form=None):
    headers = {"User-Agent": "economic-data-dashboard/1.0", "Accept": "*/*"}  # the EIA refuses requests without these
    if body is not None:
        body = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    if form is not None:
        body = urllib.parse.urlencode(form).encode()
    for attempt in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, body, headers), timeout=120) as response:
                return response.read()
        except OSError as e:
            # A 4xx other than "too many requests" will not fix itself.
            permanent = isinstance(e, urllib.error.HTTPError) and e.code < 500 and e.code != 429
            if permanent or attempt == 2:
                raise
            time.sleep(2 * (attempt + 1))


def month_end(year, month):
    return f"{year}-{month:02d}-{calendar.monthrange(year, month)[1]}"


def quarter_end(year, quarter):
    return month_end(year, quarter * 3)


def recent(points):
    return sorted([d, v] for d, v in points if d >= START)


# US Treasury, daily par yield curves

@functools.cache
def _curve(kind):
    """{date: {maturity: yield}}. The nominal and real files spell maturities "10 Yr" and "10 YR"."""
    days = {}
    for year in range(FIRST_YEAR, TODAY.year + 1):
        text = get("https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rates.csv/"
                   f"{year}/all?type={kind}&field_tdr_date_value={year}&page&_format=csv").decode("utf-8-sig")
        for row in csv.DictReader(io.StringIO(text)):
            m, d, y = row.pop("Date").split("/")
            days[f"{y}-{m}-{d}"] = {k.upper(): float(v) for k, v in row.items() if k and v}
    return days


def _yields(kind, maturity):
    return recent((d, row[maturity]) for d, row in _curve(kind).items() if maturity in row)


def treasury_1y():
    return _yields("daily_treasury_yield_curve", "1 YR")


def treasury_2y():
    return _yields("daily_treasury_yield_curve", "2 YR")


def treasury_10y():
    return _yields("daily_treasury_yield_curve", "10 YR")


def real_10y():
    return _yields("daily_treasury_real_yield_curve", "10 YR")


def _breakeven(maturity):
    real = dict(_yields("daily_treasury_real_yield_curve", maturity))
    return {d: v - real[d] for d, v in _yields("daily_treasury_yield_curve", maturity) if d in real}


def breakeven_10y():
    return [[d, round(v, 2)] for d, v in _breakeven("10 YR").items()]


def forward_inflation_5y5y():
    """Average inflation priced in for years 6 to 10: the 10-year breakeven with the 5-year one taken out."""
    five, ten = _breakeven("5 YR"), _breakeven("10 YR")
    return [[d, round((((1 + ten[d] / 100) ** 10 / (1 + five[d] / 100) ** 5) ** 0.2 - 1) * 100, 2)]
            for d in ten if d in five]


# US Treasury, high-quality (AAA to A) corporate bond yields

def credit_spread():
    """10-year corporate par yield minus the 10-year Treasury yield, both monthly averages."""
    treasury = {}
    for d, row in _curve("daily_treasury_yield_curve").items():
        if "10 YR" in row:
            treasury.setdefault(d[:7], []).append(row["10 YR"])
    sheet = xlrd.open_workbook(
        file_contents=get("https://home.treasury.gov/system/files/226/hqm_qh_pars.xls")).sheet_by_index(0)
    rows = [sheet.row_values(i) for i in range(sheet.nrows)]
    column = next(row.index("10 Years") for row in rows if "10 Years" in row)
    points = []
    for row in rows:
        try:
            month = datetime.datetime.strptime(str(row[0]), "%b %Y")
        except ValueError:  # headings
            continue
        days = treasury.get(f"{month:%Y-%m}")
        if days and row[column] != "":
            points.append([month_end(month.year, month.month), round(row[column] - sum(days) / len(days), 2)])
    return recent(points)


# US Treasury, budget and debt

FISCAL = "https://api.fiscaldata.treasury.gov/services/api/fiscal_service/"


def _fiscal(path, **query):
    query = urllib.parse.urlencode({"page[size]": 10000, "sort": "record_date", **query})
    reply = json.loads(get(f"{FISCAL}{path}?{query}"))
    if reply["meta"]["total-pages"] > 1:
        raise ValueError(f"{path} returned more than one page")
    return reply["data"]


@functools.cache
def _budget_balance():
    """{(year, month): balance in dollars}, surplus positive. The Treasury's own sign is deficit positive."""
    months = {}
    for row in _fiscal("v1/accounting/mts/mts_table_1", filter=f"record_date:gte:{FIRST_YEAR - 2}-10-01"):
        # Each statement lists every month of last fiscal year, then of this one. Statements come
        # oldest first, so a month ends up with its latest revision.
        month = MONTHS.get(row["classification_desc"])
        if not month or row["current_month_dfct_sur_amt"] == "null":
            continue
        fiscal_year = int(row["record_fiscal_year"]) - (row["sequence_number_cd"].split(".")[0] == "1")
        months[fiscal_year - (month >= 10), month] = -float(row["current_month_dfct_sur_amt"])
    return months


def _balance_over_year_to(year, month):
    """12-month total, or None if a month is missing."""
    keys = [((year * 12 + month - 1 - back) // 12, (month - 1 - back) % 12 + 1) for back in range(12)]
    months = _budget_balance()
    return sum(months[k] for k in keys) if all(k in months for k in keys) else None


def budget_balance_12m():
    """$ trillions."""
    totals = ((month_end(*k), _balance_over_year_to(*k)) for k in _budget_balance())
    return recent((d, round(v / 1e12, 4)) for d, v in totals if v is not None)


def budget_balance_pct_gdp():
    """Fiscal years, against GDP over the same October to September."""
    gdp = _gdp()
    points = []
    for year in range(FIRST_YEAR, TODAY.year + 1):
        balance = _balance_over_year_to(year, 9)
        quarters = [quarter_end(year - 1, 4)] + [quarter_end(year, q) for q in (1, 2, 3)]
        if balance is not None and all(q in gdp for q in quarters):
            points.append([quarters[-1], round(balance / (sum(gdp[q] for q in quarters) / 4) * 100, 2)])
    return recent(points)


def public_debt_pct_gdp():
    """Debt held by the public on the last business day of each quarter, against that quarter's annualized GDP."""
    debt = {}
    for row in _fiscal("v2/accounting/od/debt_to_penny", filter=f"record_date:gte:{START}",
                       fields="record_date,debt_held_public_amt"):
        year, month = map(int, row["record_date"].split("-")[:2])
        debt[quarter_end(year, (month + 2) // 3)] = float(row["debt_held_public_amt"])
    # GDP comes out after the quarter ends, so the quarter in progress drops out here.
    return recent((q, round(debt[q] / v * 100, 2)) for q, v in _gdp().items() if q in debt)


# Bureau of Economic Analysis, national accounts

@functools.cache
def _nipa(frequency):
    """{series code: {(year, period): value}} for the few codes used here. The files hold every BEA series."""
    wanted = {"A191RC", "A191RO", "A055RC", "A455RC", "A466RC", "DPCCRG"}
    series = {code: {} for code in wanted}
    text = get(f"https://apps.bea.gov/national/Release/TXT/NipaData{frequency}.txt").decode()
    for code, period, value in csv.reader(io.StringIO(text)):
        if code in wanted:
            series[code][int(period[:4]), int(period[5:])] = float(value.replace(",", ""))
    return series


@functools.cache
def _gdp():
    """{quarter end: annualized GDP in dollars}"""
    return {quarter_end(*k): v * 1e6 for k, v in _nipa("Q")["A191RC"].items()}


def corporate_profits():
    """$ trillions, annualized."""
    return recent((quarter_end(*k), round(v / 1e6, 4)) for k, v in _nipa("Q")["A055RC"].items())


def real_gdp_growth():
    """Percent change from the same quarter a year earlier, as BEA publishes it."""
    return recent((quarter_end(*k), v) for k, v in _nipa("Q")["A191RO"].items())


def profit_margin():
    """After-tax profits of nonfinancial corporations as a share of their gross value added."""
    value_added = _nipa("Q")["A455RC"]
    return recent((quarter_end(*k), round(v / value_added[k] * 100, 2))
                  for k, v in _nipa("Q")["A466RC"].items() if k in value_added)


def _over_four_quarters(quarters):
    """{(year, quarter): average of it and the three before}. For annualized figures that is the 12-month total."""
    result = {}
    for year, quarter in quarters:
        keys = [((year * 4 + quarter - 1 - back) // 4, (quarter - 1 - back) % 4 + 1) for back in range(4)]
        if all(k in quarters for k in keys):
            result[year, quarter] = sum(quarters[k] for k in keys) / 4
    return result


def core_pce_inflation():
    index = _nipa("M")["DPCCRG"]
    return recent((month_end(y, m), round((v / index[y - 1, m] - 1) * 100, 2))
                  for (y, m), v in index.items() if (y - 1, m) in index)


def core_pce_index():
    """Price level, from two years before the charts start so that 12-month rates cover all of them."""
    return sorted([month_end(y, m), v] for (y, m), v in _nipa("M")["DPCCRG"].items() if y >= FIRST_YEAR - 2)


# Bureau of Labor Statistics

@functools.cache
def _bls():
    """Both series in one request. Without a key the BLS caps requests per IP address, and hosted
    runners share addresses, so BLS_API_KEY (free) makes this dependable."""
    ids = ["LNS14000000", "CES0000000001"]
    body = {"seriesid": ids, "startyear": str(FIRST_YEAR - 1), "endyear": str(TODAY.year)}
    if os.environ.get("BLS_API_KEY"):
        body["registrationkey"] = os.environ["BLS_API_KEY"]
    reply = json.loads(get("https://api.bls.gov/publicAPI/v2/timeseries/data/", body))
    if reply["status"] != "REQUEST_SUCCEEDED":
        raise RuntimeError("BLS: " + " ".join(reply["message"]))
    return {s["seriesID"]: {(int(r["year"]), int(r["period"][1:])): float(r["value"].replace(",", ""))
                            for r in s["data"] if r["value"] != "-" and r["period"] != "M13"}
            for s in reply["Results"]["series"]}


def unemployment():
    return recent((month_end(*k), v) for k, v in _bls()["LNS14000000"].items())


def payrolls_change():
    """Thousands. A month whose previous month is missing is left out."""
    jobs = _bls()["CES0000000001"]
    before = lambda y, m: (y, m - 1) if m > 1 else (y - 1, 12)
    return recent((month_end(*k), v - jobs[before(*k)]) for k, v in jobs.items() if before(*k) in jobs)


# Census Bureau

def _census(program, category, measure):
    """Seasonally adjusted US figures, by month. The file is several small tables one after the other, each with a
    heading line, a line of column names and then rows. The last one, DATA, refers to the others by number."""
    archive = zipfile.ZipFile(io.BytesIO(get(f"https://www.census.gov/econ_getzippedfile/?programCode={program}")))
    text = archive.read(f"{program}-mf.csv").decode("utf-8-sig")
    tables, table = {}, None
    for row in csv.reader(io.StringIO(text)):
        if len(row) == 1 and row[0].isupper():
            table = tables[row[0]] = []
        elif row and table is not None:
            table.append(row)
    number = lambda name, code: next(r[0] for r in tables[name] if r[1] == code)
    wanted = {"cat_idx": number("CATEGORIES", category), "dt_idx": number("DATA TYPES", measure),
              "geo_idx": number("GEO LEVELS", "US"), "is_adj": "1"}
    months = dict(tables["TIME PERIODS"])
    columns, *rows = tables["DATA"]
    points = []
    for row in rows:
        row = dict(zip(columns, row))
        if all(row[k] == v for k, v in wanted.items()) and row.get("et_idx", "0") == "0":
            month = datetime.datetime.strptime(months[row["per_idx"]], "%b-%Y")
            try:
                points.append([month_end(month.year, month.month), float(row["val"])])
            except ValueError:  # "NA" and similar
                continue
    return points


def building_permits():
    """Thousands of homes, annual rate."""
    return recent(_census("RESCONST", "APERMITS", "TOTAL"))


def capital_goods_orders():
    """Nondefense capital goods excluding aircraft, $ billions a month. From the advance report, which comes out first."""
    return recent((d, round(v / 1e3, 3)) for d, v in _census("M3ADV", "NXA", "NO"))


# Department of Labor

def jobless_claims():
    """Initial claims, seasonally adjusted, thousands, by week ending Saturday. The downloadable history runs about
    a month behind, so the latest weeks come from the table in the weekly news release."""
    form = {"level": "us", "final_yr": TODAY.year + 1, "strtdate": FIRST_YEAR, "enddate": TODAY.year, "filetype": "xml"}
    root = ET.fromstring(get("https://oui.doleta.gov/unemploy/wkclaims/report.asp", form=form))
    points = {}
    for week in root.iter("week"):
        value = (week.findtext("InitialClaims/SA") or "").replace(",", "").strip()
        if value:  # weeks still to come are listed without a figure
            m, d, y = week.findtext("weekEnded").split("/")
            points[f"{y}-{m}-{d}"] = float(value) / 1e3
    try:
        points.update(_claims_release())
    except Exception as e:  # late figures are better than none
        print(f"::warning::jobless claims news release failed, using the older table: {type(e).__name__}: {e}")
    return recent(points.items())


def _claims_release():
    """{week: thousands} for the past year, from a PDF. Its rows look like "December 19, 2026 181 0 184.50"."""
    pages = pypdf.PdfReader(io.BytesIO(get("https://www.dol.gov/ui/data.pdf"))).pages
    text = next(t for t in (page.extract_text() for page in pages) if "Seasonally Adjusted US Weekly UI Claims" in t)
    weeks = {}
    for month, day, year, claims in re.findall(r"^\s*([A-Z][a-z]+) (\d+), (\d{4})\s+([\d,]+)\s", text, re.M):
        date = datetime.date(int(year), MONTHS[month], int(day))
        if date.weekday() == 5:
            weeks[date.isoformat()] = float(claims.replace(",", ""))
    if len(weeks) < 40:
        raise ValueError(f"found only {len(weeks)} weeks in the table")
    return weeks


# Federal Reserve

def fed_target_upper():
    query = urllib.parse.urlencode({"startDate": START, "endDate": TODAY.isoformat(), "type": "rate"})
    rows = json.loads(get(f"https://markets.newyorkfed.org/api/rates/unsecured/effr/search.json?{query}"))["refRates"]
    return recent((r["effectiveDate"], r["targetRateTo"]) for r in rows if r.get("targetRateTo") is not None)


def usdeur():
    """Euros per US dollar. The Fed's H.10 release quotes dollars per euro, so its figure is turned upside down."""
    page = get("https://www.federalreserve.gov/releases/h10/hist/dat00_eu.htm").decode()
    rows = re.findall(r"<th[^>]*>\s*(\d+-[A-Z]{3}-\d\d)\s*</th>\s*<td[^>]*>\s*([\d.]+)\s*</td>", page)  # holidays say "ND"
    return recent((datetime.datetime.strptime(d, "%d-%b-%y").date().isoformat(), round(1 / float(v), 4)) for d, v in rows)


def term_premium_10y():
    lines = get("https://www.federalreserve.gov/data/yield-curve-tables/feds200533.csv").decode().splitlines()
    header = next(i for i, line in enumerate(lines) if line.startswith("Date,"))
    points = []
    for row in csv.DictReader(lines[header:]):
        try:
            points.append([row["Date"], round(float(row["THREEFYTP1000.B"]), 4)])
        except ValueError:  # blank or "NA" on days with no estimate
            continue
    return recent(points)


@functools.cache
def _z1_archive():
    return zipfile.ZipFile(io.BytesIO(get("https://www.federalreserve.gov/releases/z1/current/z1_csv_files.zip")))


def _z1(table, code):
    """{(year, quarter): value in $ millions}. Dates in the files look like 2026:Q3."""
    with _z1_archive().open(f"csv/{table}.csv") as f:
        return {(int(r["date"][:4]), int(r["date"][-1])): float(r[code])
                for r in csv.DictReader(io.TextIOWrapper(f)) if r[code] not in ("", "ND", "NA")}


def _equity_value():
    return _z1("S11_1_b", "LM103164105.Q")


def equity_market_value():
    """Nonfinancial corporate equities at market value, end of quarter, $ trillions."""
    return recent((quarter_end(*k), round(v / 1e6, 4)) for k, v in _equity_value().items())


# The ratios below compare that market value with the after-tax profits of the same companies, nonfinancial
# corporations (A466RC), and not with the all-corporation profits (A055RC) charted on their own.

def _price_and_profits():
    """{(year, quarter): (market value, profits over the past four quarters)}, both $ millions."""
    profits = _over_four_quarters(_nipa("Q")["A466RC"])
    return {k: (v, profits[k]) for k, v in _equity_value().items() if k in profits}


def price_to_profits():
    return recent((quarter_end(*k), round(value / profits, 2)) for k, (value, profits) in _price_and_profits().items())


def earnings_yield_gap():
    """Profits as a percentage of market value, minus the 10-year real yield on the quarter's last trading day."""
    real = {}
    for d, v in real_10y():
        year, month = int(d[:4]), int(d[5:7])
        real[year, (month + 2) // 3] = v
    return recent((quarter_end(*k), round(profits / value * 100 - real[k], 2))
                  for k, (value, profits) in _price_and_profits().items() if k in real)


def market_value_to_gdp():
    gdp = _gdp()
    return recent((quarter_end(*k), round(v * 1e6 / gdp[quarter_end(*k)] * 100, 1))
                  for k, v in _equity_value().items() if quarter_end(*k) in gdp)


def net_buybacks():
    """Shares nonfinancial corporations retired minus shares issued, past four quarters, $ billions.
    The Fed publishes net issuance at an annual rate, so the sign is flipped."""
    issuance = _over_four_quarters(_z1("F51_1_t", "FA103164105.Q"))
    return recent((quarter_end(*k), round(-v / 1e3, 1)) for k, v in issuance.items())


# H.4.1 series, all Wednesday levels.
FED_ASSETS, TREASURY_CASH, REVERSE_REPOS = "RESPPMA_N.WW", "RESPPLLDT_N.WW", "RESPPLLRD_N.WW"


@functools.cache
def _h41():
    """{series: {date: $ millions}} for the series above. The file is large, so it is read as a stream."""
    archive = zipfile.ZipFile(io.BytesIO(get("https://www.federalreserve.gov/releases/h41/data/FRB_h41_xml.zip")))
    found, name = {}, None
    with archive.open("H41_data.xml") as f:
        for event, node in ET.iterparse(f, ("start", "end")):
            tag = node.tag.rpartition("}")[2]
            if tag == "Series" and event == "start":
                name = node.get("SERIES_NAME")
                if name in (FED_ASSETS, TREASURY_CASH, REVERSE_REPOS):
                    found[name] = {}
            elif tag == "Series":
                node.clear()
                name = None
                if len(found) == 3:
                    break
            elif name in found and tag == "Obs" and event == "end" and node.get("OBS_STATUS") == "A":
                found[name][node.get("TIME_PERIOD")] = float(node.get("OBS_VALUE"))
    return found


def fed_balance_sheet():
    """Total assets of the Federal Reserve Banks each Wednesday, $ trillions."""
    return recent((d, round(v / 1e6, 4)) for d, v in _h41()[FED_ASSETS].items())


def net_liquidity():
    """Fed assets minus the Treasury's cash at the Fed and domestic reverse repos, $ trillions.
    Reverse repos with foreign central banks are not subtracted, as is usual for this measure."""
    cash, repos = _h41()[TREASURY_CASH], _h41()[REVERSE_REPOS]
    return recent((d, round((v - cash[d] - repos[d]) / 1e6, 4))
                  for d, v in _h41()[FED_ASSETS].items() if d in cash and d in repos)


# Energy Information Administration

def wti_first_purchase():
    """Monthly average price US producers were paid, from the EIA's own survey (Form EIA-182).
    The EIA's daily WTI spot price is Refinitiv data, so it is not used here."""
    book = xlrd.open_workbook(file_contents=get("https://www.eia.gov/dnav/pet/hist_xls/F003048623m.xls"))
    sheet = book.sheet_by_name("Data 1")
    points = []
    for i in range(sheet.nrows):
        date, price = sheet.row(i)[:2]
        if date.ctype in (xlrd.XL_CELL_DATE, xlrd.XL_CELL_NUMBER) and price.ctype == xlrd.XL_CELL_NUMBER:
            points.append([month_end(*xlrd.xldate_as_tuple(date.value, book.datemode)[:2]), price.value])
    return recent(points)


# European Central Bank

def _ecb(key):
    """[[date, value], ...] for a series key such as "FM.D.U2.EUR.4F.KR.DFR.LEV"."""
    dataset, _, series = key.partition(".")
    text = get(f"https://data-api.ecb.europa.eu/service/data/{dataset}/{series}?format=csvdata&startPeriod={START}").decode("utf-8-sig")
    return recent((r["TIME_PERIOD"], float(r["OBS_VALUE"])) for r in csv.DictReader(io.StringIO(text)) if r["OBS_VALUE"])


def ecb_deposit_rate():
    return _ecb("FM.D.U2.EUR.4F.KR.DFR.LEV")


def euro_core_inflation():
    """Consumer prices excluding energy, food, alcohol and tobacco, percent change from a year earlier."""
    return [[month_end(*map(int, d.split("-"))), v] for d, v in _ecb("HICP.M.U2.N.XEF000.4D0.ANR")]


def euro_2y():
    """2-year yield on AAA-rated euro area government bonds, from the ECB's yield curve. The ECB compounds
    continuously and the US Treasury twice a year, so the figure is restated the Treasury's way."""
    return [[d, round(200 * (math.exp(v / 200) - 1), 4)] for d, v in _ecb("YC.B.U2.EUR.4F.G_N_A.SV_C_YM.SR_2Y")]


# Japan's Ministry of Finance

def japan_10y():
    """Two files: every past month, and the current month."""
    base = "https://www.mof.go.jp/english/policy/jgbs/reference/interest_rate/"
    points = {}
    for name in ("historical/jgbcme_all.csv", "jgbcme.csv"):
        lines = get(base + name).decode("shift_jis").splitlines()
        for row in csv.DictReader(lines[1:]):
            parts = (row["Date"] or "").split("/")
            if len(parts) == 3 and row["10Y"] not in (None, "", "-"):
                y, m, d = map(int, parts)
                points[f"{y}-{m:02d}-{d:02d}"] = float(row["10Y"])
    return recent(points.items())
