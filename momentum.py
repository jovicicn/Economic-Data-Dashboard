"""Rates of change for the Macro momentum view: is each measure speeding up, slowing down or turning?

Everything here works on [[date, value], ...] lists, oldest first. The rules are also written out on the page
(index.html), so change both together.
"""
import bisect, calendar, datetime

AVERAGES = (50, 200)  # trading days


def months_before(date, months):
    """The same day some months earlier. The last day of a month maps to the last day of the earlier month."""
    d = datetime.date.fromisoformat(date)
    year, month = divmod(d.year * 12 + d.month - 1 - months, 12)
    last = calendar.monthrange(year, month + 1)[1]
    at_end = d.day == calendar.monthrange(d.year, d.month)[1]
    return datetime.date(year, month + 1, last if at_end else min(d.day, last)).isoformat()


def value_at(points, date):
    """The latest value on or before a date, or None if the nearest one is more than 10 days older."""
    i = bisect.bisect_right(points, date, key=lambda p: p[0]) - 1
    if i < 0 or (datetime.date.fromisoformat(date) - datetime.date.fromisoformat(points[i][0])).days > 10:
        return None
    return points[i][1]


def _against(points, months, compare):
    pairs = ((d, v, value_at(points, months_before(d, months))) for d, v in points)
    return [[d, round(compare(v, old), 4)] for d, v, old in pairs if old is not None]


def change(points, months):
    return _against(points, months, lambda new, old: new - old)


def growth(points, months):
    return _against(points, months, lambda new, old: (new / old - 1) * 100)


def annualized(points, months):
    return _against(points, months, lambda new, old: ((new / old) ** (12 / months) - 1) * 100)


def average(points, count):
    """Average of each value and the ones before it, count in all."""
    return [[points[i][0], sum(v for _, v in points[i - count + 1:i + 1]) / count] for i in range(count - 1, len(points))]


def minus(a, b):
    b = dict(b)
    return [[d, round(v - b[d], 4)] for d, v in a if d in b]


def distance(points, count, percent):
    """How far each value is from its own moving average."""
    mean = dict(average(points, count))
    return [[d, round((v / mean[d] - 1) * 100 if percent else v - mean[d], 4)] for d, v in points if d in mean]


def signal(recent, earlier, steady):
    """Compare the recent pace with the earlier one."""
    if abs(recent - earlier) < steady:
        return "Steady"
    if recent * earlier < 0 or (earlier == 0 and recent):
        return "Turning up" if recent > 0 else "Turning down"
    return "Accelerating" if abs(recent) > abs(earlier) else "Slowing"


def against_before(pace, months):
    """(date, latest pace, the pace that many months earlier)"""
    date, recent = pace[-1]
    earlier = value_at(pace, months_before(date, months))
    if earlier is None:
        raise ValueError("not enough history to compare with")
    return date, recent, earlier


def against_trend(short, long):
    """(date, latest short-run pace, the 12-month pace on the same date)"""
    date, recent = short[-1]
    return date, recent, dict(long)[date]


def trend(points, percent):
    """Price action for one price."""
    pace = growth if percent else change
    date, last = points[-1]
    fast, slow = (average(points, n)[-1][1] for n in AVERAGES)
    if last > fast > slow:
        direction = "Uptrend"
    elif last < fast < slow:
        direction = "Downtrend"
    else:
        direction = "Mixed"
    return {"date": date, "last": last, "trend": direction,
            "from50": distance(points, AVERAGES[0], percent)[-1][1], "from200": distance(points, AVERAGES[1], percent)[-1][1],
            "change3": pace(points, 3)[-1][1], "change12": pace(points, 12)[-1][1]}


def divergence(price, driver, percent, price_min, driver_min):
    """Compare 3-month moves up to the latest date that both have. The driver normally pushes the price the same way."""
    moves = dict((growth if percent else change)(price, 3))
    date, driver_move = next(p for p in reversed(change(driver, 3)) if p[0] in moves)
    price_move = moves[date]
    if abs(price_move) < price_min or abs(driver_move) < driver_min:
        flag = "No clear move"
    else:
        flag = "Confirming" if price_move * driver_move > 0 else "Diverging"
    return {"date": date, "price": price_move, "driver": driver_move, "flag": flag}


# ---------- the tables at the top of the view ----------

def _signed(v, unit, digits):
    text = f"{abs(v):,.{digits}f}"
    sign = "" if not text.strip("0.,") else "+" if v > 0 else "\u2212"
    if unit.startswith("$"):  # "$bn" puts the dollar sign in front
        return f"{sign}${text}{unit[1:]}"
    return f"{sign}{text}{unit}"


# How each signal is measured. steady is the smallest difference between the two paces that counts. Each is a
# judgment, set so that roughly 10% to 40% of comparisons over the past five years count as steady.
# (group, name, unit, digits, steady, recent pace, compared with, words for up and down, pace from the inputs)
def _signals(get):
    before = lambda pace, months: lambda: against_before(pace(), months)
    curve = lambda: minus(get("us10"), get("us2"))
    in_billions = lambda: [[d, v * 1000] for d, v in get("net_liquidity")]
    short_vs_year = lambda key: lambda: against_trend(annualized(get(key), 3), annualized(get(key), 12))
    rising, steeper = ("Rising", "Falling"), ("Steepening", "Flattening")
    # Three-month averages against the three months before, because single months are noisy.
    smoothed = lambda key: lambda: growth(average(get(key), 3), 3)
    return [
        ("Liquidity", "Net liquidity", "$bn", 0, 50, "3-month change", "3 months earlier", rising,
         before(lambda: change(in_billions(), 3), 3)),
        ("Liquidity", "Fed funds target", " pp", 2, 0.25, "6-month change", "6 months earlier", rising,
         before(lambda: change(get("fed"), 6), 6)),
        ("Liquidity", "2-year Treasury yield", " pp", 2, 0.25, "6-month change", "6 months earlier", rising,
         before(lambda: change(get("us2"), 6), 6)),
        ("Liquidity", "Yield curve, 10-year minus 2-year", " pp", 2, 0.1, "3-month change", "3 months earlier", steeper,
         before(lambda: change(curve(), 3), 3)),
        ("Growth and inflation", "Core PCE prices", "%", 1, 0.25, "3-month annualized", "12-month pace", rising,
         short_vs_year("core_pce")),
        ("Growth and inflation", "Payrolls", "k a month", 0, 20, "3-month average", "12-month average", rising,
         lambda: against_trend(average(get("payrolls"), 3), average(get("payrolls"), 12))),
        ("Growth and inflation", "Corporate profits", "%", 1, 3, "Latest quarter annualized", "12-month pace", rising,
         short_vs_year("profits")),
        ("Early movers", "Building permits", "%", 1, 2, "3-month average, change over 3 months", "3 months earlier", rising,
         before(smoothed("permits"), 3)),
        ("Early movers", "Core capital goods orders", "%", 1, 0.5, "3-month average, change over 3 months", "3 months earlier", rising,
         before(smoothed("orders"), 3)),
        ("Early movers", "Jobless claims (rising means weaker)", "%", 1, 2, "13-week average, change over 3 months", "3 months earlier",
         rising, before(lambda: growth(average(get("claims"), 13), 3), 3)),
    ]


# (name, input, percent change or not, decimals of the price, steady)
PRICES = [("10-year Treasury yield", "us10", False, 2, 0.15), ("USD/CAD", "usdcad", True, 4, 1)]

# (price name, price input, percent, smallest price move that counts, driver name, driver input). Driver moves are in
# percentage points and 0.10 is the smallest that counts.
PAIRS = [
    ("10-year Treasury yield", "us10", False, 0.1, "2-year Treasury yield", "us2"),
    ("10-year Treasury yield", "us10", False, 0.1, "10-year breakeven inflation", "breakeven"),
    ("10-year Treasury yield", "us10", False, 0.1, "Japan 10-year yield", "japan10"),
    ("USD/CAD", "usdcad", True, 0.75, "1-year yield gap, US minus Canada", "gap1"),
    ("USD/CAD", "usdcad", True, 0.75, "10-year yield gap, US minus Canada", "gap10"),
    ("USD/CAD", "usdcad", True, 0.75, "Policy rate gap, US minus Canada", "gap_policy"),
]
DRIVER_MIN = 0.1


def _signal_row(name, unit, digits, steady, recent_label, earlier_label, words, measure):
    date, recent, earlier = measure()
    show = lambda v: _signed(v, unit, digits)
    return {"name": name, "date": date, "recent": show(recent), "recentLabel": recent_label, "earlier": show(earlier),
            "earlierLabel": earlier_label, # The difference between two percentages is in percentage points.
            "steady": _signed(steady, " pp" if unit == "%" else unit, 2 if steady % 1 else 0).lstrip("+"),
            "direction": words[0] if recent > 0 else words[1] if recent < 0 else "Unchanged",
            "signal": signal(recent, earlier, steady)}


def _price_row(name, points, percent, decimals, steady):
    row, unit, digits = trend(points, percent), "%" if percent else " pp", 1 if percent else 2
    pace = (growth if percent else change)(points, 3)
    _, recent, earlier = against_before(pace, 3)
    show = lambda v: _signed(v, unit, digits)
    return {"name": name, "date": row["date"], "last": f"{row['last']:.{decimals}f}{'' if percent else '%'}", "trend": row["trend"],
            **{k: show(row[k]) for k in ("from50", "from200", "change3", "change12")}, "earlier3": show(earlier),
            "signal": signal(recent, earlier, steady)}


def _pair_row(price, points, percent, price_min, driver, driver_points):
    row = divergence(points, driver_points, percent, price_min, DRIVER_MIN)
    return {"price": price, "driver": driver, "date": row["date"], "flag": row["flag"],
            "priceMove": _signed(row["price"], "%" if percent else " pp", 1 if percent else 2),
            "driverMove": _signed(row["driver"], " pp", 2)}


def tables(get):
    """Rows for the page. get(name) returns the points of an input and raises if they could not be fetched.
    A row that cannot be worked out is marked, and the others still show."""
    def attempt(labels, build, *args):
        try:
            return {**labels, **build(*args)}
        except Exception as e:
            print(f"::warning::momentum table, {' / '.join(labels.values())} failed: {type(e).__name__}: {e}")
            return {**labels, "error": True}

    return {
        "signals": [attempt({"group": group, "name": name}, _signal_row, name, *rest) for group, name, *rest in _signals(get)],
        "prices": [attempt({"name": name}, lambda: _price_row(name, get(key), *rest)) for name, key, *rest in PRICES],
        "pairs": [attempt({"price": price, "driver": driver},
                          lambda: _pair_row(price, get(key), percent, least, driver, get(driver_key)))
                  for price, key, percent, least, driver, driver_key in PAIRS],
    }
