"""What each metric is, how to read it, and how its change is measured.

Keyed by series id, or "view/series id" where a metric means something different in one view.
Change is one of:
  points   percentage points, for rates, gaps and shares
  percent  percent growth, for prices and dollar levels
  amount   the series' own unit, for totals that can be negative
  average  recent averages instead of a change, for a series that is itself a monthly change
"""

GUIDES = {
    "DGS10": ("points",
              "What the US government pays to borrow for 10 years, and a benchmark for mortgages and corporate debt.",
              "It rises when investors expect higher policy rates or inflation, or want more pay for holding long-term debt. "
              "Rising yields mean falling bond prices."),
    "equities/DGS10": ("points",
                       "What investors can earn on a 10-year US government bond, the usual yardstick for valuing stocks.",
                       "A higher yield makes future profits worth less today and bonds more competitive, which tends to weigh on "
                       "stocks. It hurts less when strong growth is the reason for the rise."),
    "DGS2": ("points",
             "What the US government pays to borrow for 2 years. It mostly reflects where investors expect the Fed's rate to go.",
             "Above the Fed funds rate hints at expected hikes, below it at expected cuts. A 2-year yield above the 10-year "
             "(an inverted curve) has often come before recessions."),
    "DFEDTARU": ("points",
                 "The top of the range the Federal Reserve sets for overnight lending between banks.",
                 "Hikes push up short-term yields most directly. The 10-year moves more on where investors think the rate is heading "
                 "than on the change itself."),
    "PCEPILFE": ("points",
                 "How much consumer prices excluding food and energy rose over 12 months. The Fed watches it to judge underlying inflation.",
                 "The Fed's 2% goal is for overall PCE inflation, so a core rate staying above 2% argues for higher policy rates and tends "
                 "to push yields up."),
    "T10YIE": ("points",
               "The average inflation rate that bond prices imply for the next 10 years: the regular 10-year yield minus the "
               "inflation-protected one.",
               "A rise means markets are pricing in more inflation, which lifts the 10-year yield. It also includes risk and liquidity "
               "effects, so it is not a pure forecast."),
    "DFII10": ("points",
               "The 10-year yield after inflation, taken from inflation-protected Treasury bonds.",
               "When it drives the 10-year yield up, the cause is growth, Fed policy or borrowing needs and not inflation fears. "
               "Higher means tighter financial conditions."),
    "equities/DFII10": ("points",
                        "The return on 10-year US government bonds after inflation.",
                        "A higher real yield tends to pull stock valuations down, especially for companies whose profits lie far in "
                        "the future. A falling one tends to support them."),
    "THREEFYTP10": ("points",
                    "An estimate of the extra yield investors want for holding a 10-year bond instead of rolling over short-term ones.",
                    "A rise points to worries about inflation risk or heavy government borrowing, not a change in the expected Fed "
                    "path. It comes from a model, so trust the direction more than the level."),
    "FYFSGDA188S": ("points",
                    "The federal budget balance for each fiscal year (October to September) as a share of the economy. Negative means a deficit.",
                    "More negative means more borrowing for the size of the economy, which can push yields up as investors absorb more bonds."),
    "UNRATE": ("points",
               "The share of people in the labor force who are out of work and looking for a job.",
               "A rising rate signals a weaker economy, which tends to bring Fed cuts and lower yields. A very low rate can feed wage "
               "and price pressure."),
    "PAYEMS": ("average",
               "How many jobs US employers outside farming added or cut in the month, in thousands.",
               "Strong gains tend to push yields up and weak ones pull them down. Single months are noisy and get revised, so compare "
               "the averages."),
    "MTSDS133FMS": ("amount",
                    "Federal revenue minus spending, added up over the latest 12 months. Negative means a deficit.",
                    "A more negative total means the Treasury has more to borrow, which can push yields up. Here a plus change means the "
                    "deficit shrank."),
    "FYGFGDQ188S": ("points",
                    "Federal debt owed to outside investors and the Fed, compared with the size of the economy.",
                    "A steady climb means debt is growing faster than the economy, which can raise the yield investors ask for over time. "
                    "It moves slowly, so look at the trend over years."),
    "T5YIFR": ("points",
               "The average inflation rate that bond prices imply for the five years that start five years from now.",
               "It looks past today's price swings, so a lasting rise suggests investors doubt that inflation will settle down."),
    "HQM_SPREAD": ("points",
                   "The extra yield that highly rated companies (AAA to A) pay over the US government to borrow for 10 years.",
                   "A widening gap means investors are getting more cautious, which often goes with a move into Treasuries and lower "
                   "yields. A narrow gap signals confidence."),
    "equities/HQM_SPREAD": ("points",
                            "The extra yield that highly rated companies (AAA to A) pay over the US government to borrow for 10 years.",
                            "A widening gap signals worry about company finances and often comes with falling stocks. A narrow gap "
                            "signals confidence, but leaves little cushion if the outlook worsens."),
    "JGB10": ("points",
              "What Japan's government pays to borrow for 10 years. Japanese investors are among the largest foreign holders of Treasuries.",
              "Higher yields at home give them less reason to hold US bonds, which can push US yields up too."),
    "WTI_FIRST_PURCHASE": ("percent",
                           "The average price US producers were paid for a barrel of West Texas Intermediate crude oil that month.",
                           "Higher oil prices feed into inflation and can lift yields, though a price spike can also slow growth. "
                           "This figure comes out two to three months late."),
    "usdcad/WTI_FIRST_PURCHASE": ("percent",
                                  "The average price US producers were paid for a barrel of West Texas Intermediate crude oil that month. "
                                  "Oil is one of Canada's biggest exports.",
                                  "Higher prices tend to strengthen the Canadian dollar, which lowers USD/CAD, but the link has varied "
                                  "over time. This figure comes out two to three months late."),
    "NCBEILQ027S": ("percent",
                    "What all shares of US companies outside the financial sector are worth. It is a broad official measure, not an index like the S&P 500.",
                    "Growth well ahead of profits means investors are paying more per dollar of earnings. It is a quarter-end snapshot, "
                    "so swings within the quarter don't show."),
    "CP": ("percent",
           "What US corporations earned after tax in the quarter, shown at a yearly pace.",
           "Profits are the main long-run support for stock prices. Stocks rising while profits stall means valuations are doing the work."),
    "FXUSDCAD": ("percent",
                 "How many Canadian dollars one US dollar buys.",
                 "Up means the US dollar is getting stronger and the Canadian dollar weaker. It often follows the interest rate gaps "
                 "below, along with oil and the market's appetite for risk."),
    "US_CA_1Y": ("points",
                 "The US 1-year government yield minus the Canadian one, which reflects where investors expect the two central banks to go over the next year.",
                 "Above zero, US dollars earn more. A widening gap tends to lift USD/CAD and a narrowing one to lower it."),
    "US_CA_10Y": ("points",
                  "The US 10-year government yield minus the Canadian one, one figure per month.",
                  "A widening gap points to stronger US growth, inflation or borrowing compared with Canada, and tends to support the US dollar."),
    "US_CA_POLICY": ("points",
                     "The top of the Fed's target range minus the Bank of Canada's policy rate.",
                     "A higher gap favors holding US dollars. Markets usually move before the decisions, so the 1-year gap tends to react first."),
}


def guide(view, sid):
    """Fields to add to a chart's entry in data.json. A metric with no guide gets none."""
    found = GUIDES.get(f"{view}/{sid}") or GUIDES.get(sid)
    return dict(zip(("change", "about", "reading"), found)) if found else {}
