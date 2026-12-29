"""Commodity prices and the series that help explain them.

Only sources whose terms allow republishing are used:
  World Bank   Commodity Price Data (the Pink Sheet), CC BY 4.0, monthly averages
  IMF          Primary Commodity Prices, for uranium, which the World Bank does not cover
  EIA          its own surveys, public domain. Its daily spot prices are Refinitiv data, so they are not used
  Federal Reserve  the broad dollar index (H.10), public domain
Functions return [[date, value], ...], oldest first, like those in agencies.py.
"""
import calendar, datetime, functools, html, io, re, zipfile
import xml.etree.ElementTree as ET

import openpyxl  # the World Bank publishes its prices as an Excel file
import xlrd

import agencies
from agencies import get, month_end, recent


# World Bank

WORLD_BANK_PAGE = "https://www.worldbank.org/en/research/commodity-markets"


@functools.cache
def _pink_sheet():
    """{column name: {(year, month): price}}. The file moves to a new folder about once a year and the old one stays up
    without being updated, so the link is read from the World Bank's page and the newest month is checked."""
    page = html.unescape(get(WORLD_BANK_PAGE).decode("utf-8", "replace"))
    link = re.search(r"https://thedocs\.worldbank\.org/[^\"'\s<>]*CMO-Historical-Data-Monthly\.xlsx", page)
    if not link:
        raise ValueError("no link to the monthly prices on the World Bank's commodity page")
    book = openpyxl.load_workbook(io.BytesIO(get(link[0])), read_only=True, data_only=True)
    names, prices = None, {}
    for row in book["Monthly Prices"].iter_rows(values_only=True):
        month = re.fullmatch(r"(\d{4})M(\d\d)", str(row[0] or "").strip())
        if month:
            for name, value in zip(names, row):
                if name and isinstance(value, (int, float)):  # gaps are marked with an ellipsis
                    prices[name][int(month[1]), int(month[2])] = value
        elif any("Crude oil, Brent" == str(c).strip() for c in row):
            names = [re.sub(r"[\s*]+$", "", str(c)).strip() if c else None for c in row]
            prices = {name: {} for name in names if name}
    newest = datetime.date.fromisoformat(month_end(*max(prices["Gold"])))
    if (agencies.TODAY - newest).days > 75:
        raise ValueError(f"the World Bank file stops at {newest}")
    return prices


def _price(column):
    return recent((month_end(*k), round(v, 4)) for k, v in _pink_sheet()[column].items())


def _ratio(top, bottom, scale=1):
    below = _pink_sheet()[bottom]
    return recent((month_end(*k), round(v / below[k] * scale, 4)) for k, v in _pink_sheet()[top].items() if k in below)


def gold():
    return _price("Gold")


def silver():
    return _price("Silver")


def oil_wti():
    return _price("Crude oil, WTI")


def oil_brent():
    return _price("Crude oil, Brent")


def copper():
    return _price("Copper")


def natural_gas():
    return _price("Natural gas, US")


def natural_gas_europe():
    return _price("Natural gas, Europe")


def wheat():
    return _price("Wheat, US HRW")


def corn():
    return _price("Maize")


def urea():
    return _price("Urea")


def gold_silver_ratio():
    """Ounces of silver that one ounce of gold buys."""
    return _ratio("Gold", "Silver")


def copper_gold_ratio():
    """Ounces of gold that one metric ton of copper buys."""
    return _ratio("Copper", "Gold")


# International Monetary Fund

def uranium():
    """Monthly index, 2023 average = 100. Asks for this one series only: the IMF does not allow automated bulk downloads.

    The IMF publishes dollars per pound, but not at the level others report. It matched the average of the UxC and TradeTech
    spot prices (listed by Cameco) until August 2021, moved oddly for a few months, and has run about 19% below it since,
    with no explanation from the IMF. The gap has held within a few points, so the changes are usable and the level is not."""
    text = get("https://api.imf.org/external/sdmx/2.1/data/IMF.RES,PCPS/G001.PURAN.USD.M"
               f"?startPeriod={min(agencies.START[:7], '2023-01')}").decode("utf-8-sig")
    prices = {}
    for node in ET.fromstring(text).iter():
        month = re.fullmatch(r"(\d{4})-M?(\d\d)", node.get("TIME_PERIOD", ""))
        if month and node.get("OBS_VALUE") not in (None, "", "NaN"):
            prices[int(month[1]), int(month[2])] = float(node.get("OBS_VALUE"))
    base = sum(prices[2023, m] for m in range(1, 13)) / 12
    return recent((month_end(*k), round(v / base * 100, 1)) for k, v in prices.items())


# Energy Information Administration

def _eia(path):
    """[(date, value), ...] for the whole history of one series."""
    book = xlrd.open_workbook(file_contents=get(f"https://www.eia.gov/dnav/{path}.xls"))
    sheet = book.sheet_by_name("Data 1")
    points = []
    for i in range(sheet.nrows):
        date, value = sheet.row(i)[:2]
        if date.ctype in (xlrd.XL_CELL_DATE, xlrd.XL_CELL_NUMBER) and value.ctype == xlrd.XL_CELL_NUMBER:
            points.append((datetime.date(*xlrd.xldate_as_tuple(date.value, book.datemode)[:3]), value.value))
    return points


def _per_day(path):
    """Monthly million cubic feet, as billion cubic feet a day so that short months compare fairly."""
    return recent((month_end(d.year, d.month), round(v / 1e3 / calendar.monthrange(d.year, d.month)[1], 2))
                  for d, v in _eia(path))


def crude_stocks():
    """Commercial crude oil in storage, without the strategic reserve, million barrels, weekly."""
    return recent((d.isoformat(), round(v / 1e3, 1)) for d, v in _eia("pet/hist_xls/WCESTUS1w"))


def crude_output():
    """Million barrels a day, weekly."""
    return recent((d.isoformat(), round(v / 1e3, 3)) for d, v in _eia("pet/hist_xls/WCRFPUS2w"))


def gas_storage_gap():
    """Working gas in storage, percent above or below the average for the same week of the five years before."""
    stored = dict(_eia("ng/hist_xls/NW2_EPG0_SWO_R48_BCFw"))
    points = []
    for d, v in stored.items():
        # 52 weeks a year falls short by a day or two, so take the week nearest to the same date.
        past = []
        for back in range(1, 6):
            same_day = d - datetime.timedelta(days=round(365.25 * back))
            past += [stored[w] for w in (same_day + datetime.timedelta(days=n) for n in range(-3, 4)) if w in stored][:1]
        if len(past) == 5:
            points.append([d.isoformat(), round((v / (sum(past) / 5) - 1) * 100, 1)])
    return recent(points)


def gas_output():
    return _per_day("ng/hist_xls/N9070US2m")


def lng_exports():
    return _per_day("ng/hist_xls/N9133US2m")


def uranium_paid_by_plants():
    """Average price per pound that US nuclear plants paid in the year, spot and long-term contracts together."""
    page = get("https://www.eia.gov/uranium/marketing/summarytable1b.php").decode("utf-8", "replace")
    points = []
    for row in re.findall(r"<tr>(.*?)</tr>", page, re.S):
        cells = [re.sub(r"<[^>]+>", "", c).strip() for c in re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)]
        if len(cells) > 1 and re.fullmatch(r"\d{4}", cells[0]) and re.fullmatch(r"\d+\.\d+", cells[1]):
            points.append([f"{cells[0]}-12-31", float(cells[1])])
    return recent(points)


# Federal Reserve

def broad_dollar():
    """The dollar against the currencies of US trading partners, January 2006 = 100, daily."""
    archive = zipfile.ZipFile(io.BytesIO(get("https://www.federalreserve.gov/releases/h10/data/FRB_h10_xml.zip")))
    points, wanted = [], False
    with archive.open("H10_data.xml") as f:
        for event, node in ET.iterparse(f, ("start", "end")):
            tag = node.tag.rpartition("}")[2]
            if tag == "Series" and event == "start":
                wanted = node.get("SERIES_NAME") == "JRXWTFB_N.B"
            elif tag == "Series":
                node.clear()
            elif wanted and tag == "Obs" and event == "end" and node.get("OBS_STATUS") == "A":
                points.append([node.get("TIME_PERIOD"), round(float(node.get("OBS_VALUE")), 2)])
    return recent(points)
