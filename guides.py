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
    "PRICE_TO_PROFITS": ("percent",
                         "The market value of nonfinancial companies divided by their after-tax profits over the past year, "
                         "like a P/E ratio for the whole market.",
                         "Higher means investors pay more for each dollar of profit. Compare it with its own past and not with an S&P 500 "
                         "P/E: these profits leave out what companies earn through overseas units, so the level runs high."),
    "EARNINGS_YIELD_GAP": ("points",
                           "A year of nonfinancial companies' after-tax profits as a percentage of their market value, minus the "
                           "10-year real yield.",
                           "It shows roughly how much more stocks earn than inflation-protected bonds. A small or negative gap means "
                           "stocks offer little extra for their risk. The direction says more than the level."),
    "VALUE_TO_GDP": ("points",
                     "The market value of nonfinancial companies as a share of the US economy, often called the Buffett indicator.",
                     "Higher means stocks are expensive for the size of the economy. It can stay high for years, because large "
                     "companies also earn abroad, so it is a poor guide to timing."),
    "PROFIT_MARGIN": ("points",
                      "How much of the value that nonfinancial companies produce in the US is left as profit after tax.",
                      "Rising margins lift profits even when sales are slow. High margins can be squeezed by wages, interest costs or "
                      "taxes, which would weigh on stocks."),
    "REAL_GDP": ("points",
                 "How much more the US economy produced than in the same quarter a year earlier, after inflation.",
                 "Faster growth supports company sales and profits. Very fast growth can also bring higher interest rates, which work "
                 "against stocks."),
    "NET_BUYBACKS": ("amount",
                     "Shares that nonfinancial companies bought back or retired in takeovers, minus new shares they sold, over the past year.",
                     "Positive means companies are shrinking the supply of shares, which supports prices. Negative means they "
                     "are selling more stock than they retire, as in busy periods for new listings."),
    "FED_ASSETS": ("percent",
                   "Everything the Federal Reserve owns, mostly Treasury and mortgage bonds.",
                   "When it grows, the Fed is adding money to the financial system, which tends to help stocks. When it shrinks, "
                   "that support fades. The link is loose, so treat it as background."),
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
    "USDEUR": ("percent",
               "How many euros one US dollar buys, quoted the same way round as USD/CAD. News reports usually quote the reverse, "
               "EUR/USD: 0.93 here is about 1.07 there.",
               "Up means the US dollar is getting stronger and the euro weaker. It often follows the interest rate gaps below. The Fed "
               "publishes these daily rates once a week, so the latest one can be about a week old."),
    "US_EU_2Y": ("points",
                 "The US 2-year government yield minus the yield on the euro area's safest (AAA-rated) government bonds. It reflects "
                 "where investors expect the two central banks to go.",
                 "Above zero, US dollars earn more. A widening gap tends to lift USD/EUR and a narrowing one to lower it."),
    "US_DE_10Y": ("points",
                  "The US 10-year government yield minus Germany's, the usual benchmark for the euro area, one figure per month.",
                  "A widening gap tends to support the US dollar. The exception is when US yields rise because investors worry about US "
                  "debt or policy, which can weaken the dollar at the same time."),
    "US_EU_POLICY": ("points",
                     "The top of the Fed's target range minus the rate the European Central Bank pays banks on overnight deposits, its main policy rate.",
                     "A higher gap favors holding US dollars. Markets usually move before the decisions, so the 2-year gap tends to react first. Spikes "
                     "lasting a few days appear when both move in the same month but their changes start on different dates."),
    "US_EU_CORE": ("points",
                   "US inflation minus euro area inflation, both over 12 months and without food and energy. Each side uses the measure "
                   "its central bank watches, and the two baskets differ somewhat.",
                   "A widening gap argues for higher US rates compared with the euro area, which tends to lift USD/EUR at first. Over many "
                   "years, higher inflation tends to weaken a currency instead."),
    "IT_DE_10Y": ("points",
                  "The extra yield Italy pays over Germany to borrow for 10 years, a common gauge of stress inside the euro area.",
                  "A widening gap means investors are worried about weaker euro area governments, which tends to hurt the euro and lift "
                  "USD/EUR. A narrow gap signals calm."),
    "NET_LIQUIDITY": ("percent",
                      "Everything the Fed owns, minus the cash the Treasury keeps at the Fed and the cash that money market funds park "
                      "there overnight. It is a rough gauge of money available to markets.",
                      "Rising means more money that can flow into stocks and bonds. Falling means it is being drained. The link to "
                      "prices is loose, and it leaves out bank lending and other central banks."),
    "NET_LIQUIDITY_3M": ("amount",
                         "How much net liquidity has grown or shrunk over the past three months.",
                         "Above zero, money is being added. A line that climbs while still below zero means the drain is easing, "
                         "which is often the first sign of a turn. Tax dates and debt limit fights also move it."),
    "FED_6M": ("amount",
               "How far the Fed has moved its policy rate over the past six months.",
               "Above zero the Fed has been raising, below zero cutting. A move back toward zero means it is slowing down or pausing."),
    "US2_6M": ("amount",
               "How far the 2-year yield has moved over six months. It shows where investors think Fed policy is going.",
               "It usually turns before the Fed does. A rise means markets expect tighter money, a fall means easier money."),
    "CURVE": ("amount",
              "The 10-year Treasury yield minus the 2-year yield.",
              "Below zero (inverted) has often come before recessions. Rising is steepening, falling is flattening. Steepening because "
              "the 2-year is dropping points to expected cuts, and because the 10-year is climbing to growth, inflation or debt worries."),
    "PCE_ACCEL": ("amount",
                  "Whether core inflation is running faster or slower lately than over the past year.",
                  "Above zero, inflation is speeding up, which makes Fed cuts less likely. Below zero, it is cooling, even if the "
                  "yearly rate still looks high."),
    "PAYROLLS_ACCEL": ("amount",
                       "Whether job growth over the past three months beats its average over the past year.",
                       "Above zero, hiring is picking up. Below zero, it is losing steam. Recent months are often revised, so a small "
                       "move can disappear."),
    "PROFITS_ACCEL": ("amount",
                      "Whether profits grew faster in the latest quarter than over the past year.",
                      "Above zero, profit growth is picking up, which supports stocks. It is quarterly, late and jumpy, so treat one "
                      "quarter as a hint and two as a signal."),
    "PERMITS": ("percent",
                "How many new homes builders got permission to start, shown at a yearly pace.",
                "Housing reacts early to interest rates, so permits tend to turn before the wider economy. Look for several months "
                "in the same direction."),
    "CORE_ORDERS": ("percent",
                    "New orders for business equipment, leaving out defense and aircraft because a few huge orders swamp the total. "
                    "Prices are not adjusted for inflation.",
                    "Rising orders mean companies are confident enough to invest, and output usually follows. A stall is an early warning."),
    "CLAIMS": ("percent",
               "How many people filed for unemployment benefits for the first time that week.",
               "Up is bad news here: a steady climb is one of the earliest signs of a weakening job market. Single weeks jump "
               "around holidays."),
    "US10_FROM_200D": ("amount",
                       "How far the 10-year yield is above or below its average of the past 200 trading days.",
                       "Above zero, yields are in a rising trend, which means falling bond prices. A cross through zero suggests the "
                       "trend is changing. A very large gap often shrinks."),
    "USDCAD_FROM_200D": ("points",
                         "How far USD/CAD is above or below its average of the past 200 trading days.",
                         "Above zero, the US dollar is in a rising trend against the Canadian dollar. A cross through zero suggests the "
                         "trend is changing. A very large gap often shrinks."),
}


def guide(view, sid):
    """Fields to add to a chart's entry in data.json. A metric with no guide gets none."""
    found = GUIDES.get(f"{view}/{sid}") or GUIDES.get(sid)
    return dict(zip(("change", "about", "reading"), found)) if found else {}
