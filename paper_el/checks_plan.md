# Checks for the Economics Letters version: specification fixed before estimation

Written 13 Dec 2026, before any of these numbers were computed. Every outcome is reported in
output/el_checks/results.json and in the author note, whatever its sign or precision.
Script: scripts/el_checks.py. Data and definitions as in paper A (output/wide/trades, FirstRate 1-minute bars).

## Check 1. Did sellers and buyers trade in different minutes on 12 November?

Windows: 08:48-09:30 and 09:30-11:00 ET on 12 Nov 2026, NVDAx on Kraken, matched trades.
Premium trade: adjusted price more than 100 bp above the share's same-minute high (paper A definition).

1a. Original: each side's premium share = premium dollars / that side's dollars in the window.
1b. Retained minutes: minutes with seller AND buyer dollars > 0 (trades already require a valid bar).
    Report retained minutes, all minutes, and dollar coverage by side. Recompute 1a in these minutes.
1c. Common weights: in each retained minute, each side's premium share; weight w = min(seller $, buyer $),
    normalised within the window; each side's share = sum w * share.
Statistics: seller and buyer shares per window under 1a-1c, buyer minus seller in each window,
and the difference between the two sides' declines from the first to the second window.
Selection effect = 1b - 1a. Weighting effect = 1c - 1b.

1d. Timing sensitivity: premium against the highest share price in minutes t-1, t, t+1.
    Same coverage for both definitions: trades whose three bars all exist. Report trades and dollars lost.
    Recompute 1a on the common coverage with both definitions.

## Check 2. Matched 15-minute design with the reverse sides on one sample

Same intervals, thresholds (top 2% of |R| per token, |R| < 20 cap, top 0.5% bin), strata
(token, session, clock hour, size bin, lagged-volume tercile), seed and 9,999 date draws as paper A.
Sample: large moves with seller AND buyer volume. Calm intervals (|R| at or below the token median)
with seller AND buyer volume. Four calm means by token and session: seller rich, buyer cheap,
buyer rich, seller cheap.
Contrast A = seller rich on down moves minus buyer cheap on up moves (each net of its calm mean).
Contrast B (reverse) = buyer rich on down moves minus seller cheap on up moves.
Both use the same cells and the same min-count weights. Primary statistic: A - B.
Bootstrap: dates with an eligible move drawn with replacement, weights recomputed in each draw,
calm means held fixed (the paper A procedure), same draws for A, B and A - B.
Report: coverage (moves, cells, weight base), A, B, A - B with 95% intervals and two-sided tail
probabilities, for 15 tokens and without NVDA. Also A on this restricted sample next to the
published 0.91 to show the effect of the restriction.

Decision rule (from the brief): if the interval for A - B is wide or includes zero, the letter keeps the
Nvidia execution evidence central and calls the panel evidence suggestive. A significant A and an
insignificant B is not read as a difference between them.

## Not done

Check 3 (new dates after 27 Nov 2026) needs new FirstRate share bars, which only the author can download.

# Addendum R1 (13 Dec 2026): checks requested by the first simulated EL report

Written after reading Economics_Letters_Referee_Report_R1.pdf and before any of the numbers below were computed.
Same script (scripts/el_checks.py), same data, same seed and number of draws. All outcomes are reported.

## R1.1 Pooled shares with the same filters
For each 12 November window, the premium share of all matched Kraken dollars (both sides together), next to the
seller-initiated and buyer-initiated shares. Paper A reports 95.3 and 50.5; the EL code must reproduce them.
Also the fill (trade-count) share of seller-initiated trades, 63.2 in paper A for 08:48-09:30.

## R1.2 Exact zeros
Numerators in USD and trade counts, not rounded shares, for: seller-initiated and buyer-initiated premium trades
on the 298 normal days in 08:48-09:30 and 09:30-11:00; seller-initiated premium trades on 12 November
07:30-08:48 and 11:00-16:00; buyer-initiated discount trades on 23 November 08:55-09:30 and 09:30-11:00.
"No such executions" is written only where the numerator is exactly zero.

## R1.3 Direct within-direction gaps in the matched 15-minute design
Same sample as check 2 (large moves and calm intervals with both sides), same cells, same min-count cell weights,
same calm means by token and session, same date draws.
  d = buyer premium minus seller premium on down moves, each net of its calm mean
      = sum_c w_c * mean over down moves in c of [(br - calm br) - (sr - calm sr)] / sum_c w_c
  u = seller discount minus buyer discount on up moves, each net of its calm mean
      = sum_c w_c * mean over up moves in c of [(sc - calm sc) - (bc - calm bc)] / sum_c w_c
By construction u - d = A - B; the script checks this for the point estimate and every draw.
Report d, u, u - d with 95% intervals and two-sided tail probabilities, for 15 tokens and without NVDA.
Exploratory, as is the rest of the panel.

## R1.4 Transaction-price gap between the two sides (the constant-spread objection)
NVDAx on Kraken, windows 08:48-09:30 (W1) and 09:30-11:00 (W2).
In every minute with buyer- and seller-initiated trades, g = 10,000 x (USD-weighted median of ln(P/m) over
buyer-initiated trades minus the same over seller-initiated trades), with the lower weighted median (first value
at which the cumulative weight reaches one half). Window value G = sum of w g with w = min(seller $, buyer $)
normalised within the window, as in Table 1 Panel D. Change = G(W2) - G(W1).
Benchmark: paper A's 298 normal days before 29 October, same clock windows, days with at least one two-sided
minute in both windows (count reported; sensitivity: at least five in each window).
Report 12 November's G(W1), G(W2) and change, the normal-day median and 5th and 95th percentiles of each,
and the share of normal days with a value at least as large as 12 November's.
This is a gap between transaction prices that may be seconds apart within the minute, not a quoted spread.
Decision rule (from the report):
  - 12 November change inside the normal-day range (share of normal days at least as large > 5%):
    keep the descriptive result, delete any claim that bids and offers adjusted differently.
  - change above the 95th percentile of normal days: report it in bp against the normal-day distribution,
    and do not attribute a cause.
  - fewer than 20 qualifying normal days: report the coverage and restrict the conclusion to 12 November.

## R1.5 Side flag
Document from Kraken's API reference what the REST side field records. No live comparison with the
WebSocket feed is attempted (the sample period has ended; a capture today would not cover it).

## R1.6 Added after seeing R1.4 (not specified in advance)
R1.4 gave a negative buyer-minus-seller gap before the open, driven by three minutes (09:17, 09:19, 09:20).
Listing those trades showed seller-initiated trades at one price, USD 163.28, more than 6% above the share's high,
right after buy orders had swept the offers below. Reported descriptively: dollars and trades of seller-initiated
trades at the most frequent seller price in 08:48-09:30, their time span and distance from the share's high,
and the seller premium share without them. Also the unweighted median of the minute gaps in each window.

# Addendum R2 (13 Dec 2026): checks requested by the second simulated EL report

Written after reading Economics_Letters_Referee_Report_R2.pdf and before computing the numbers below.

## R2.1 Sequence of the trades at USD 163.28 (12 November, 08:48-09:30)
From the raw Kraken file (data/kraken/trades/NVDAxUSD.parquet) and the matched file:
duplicate trade IDs; whether trade IDs increase with time; time zone of the conversion to ET; the multiplier m on
the day; number of distinct timestamps among the 42 fills and how many share a timestamp with other trades;
size and order type of the 42 fills; for each fill, the nearest earlier and nearest later buyer-initiated trade
at a lower price and the time separation (median, maximum); trades at lower prices between the first and last
fill, by side; the order type and last price of buy sweeps that end within five seconds before a fill.

## R2.2 Pre-open estimates without the 42 fills
(a) Pooled seller-initiated and buyer-initiated premium shares, 08:48-09:30, without the 42 fills.
(b) Same minutes and common weights after removing the 42 fills: minutes with both kinds of trade recomputed,
    weights recomputed.
(c) Stricter: remove all trades, both kinds, in every minute that contains one of the fills. Report retained
    minutes and dollars, pooled and common-weight shares.
(d) The buyer-minus-seller price gap (R1.4 definition) under (b) and (c).
The post-open window is unchanged. Reported beside the full-sample figures, whatever they show.

## R2.3 Sample counts
Matched trades in the 15 tokens (both filters: completed bar within 60 s and a bar for the trade's minute),
against the 1,313,627 raw trades. Which filters the daily panel (Table 2, Panel A) uses.
Number of normal days with at least one two-sided minute in 09:30-11:00 alone (for the level comparison).

## R2.4 SNDK split
Multiplier m and the share's close around the split, the token basis on the days around it, and the
close-to-close return used to sign extreme days. A return beyond 20% in absolute value or a basis jump
beyond 500 bp on the split date counts as a coding problem to be fixed and propagated.

R2.3 extension, added after seeing the count of 198 days (not specified in advance): the post-open level of the
price gap on all normal days with at least one two-sided minute in 09:30-11:00 (median, 95th percentile, maximum,
share at least as large as 12 November). R2.4 extension: share of SNDK trades on 19-23 November with |b| > 500 bp.

# Addendum R3 (14 Dec 2026): checks requested by the third simulated EL report

Written before computing the numbers below. Descriptive, no new estimator.

## R3.1 Weight of the five minutes before the open
Share of the pre-open common weight (min of the two kinds' dollars per two-sided minute, normalised over
08:48-09:30) carried by the minutes that contain one of the 42 trades at USD 163.28. The report derives a
lower bound of about 77% from displayed values; a value well below that would point to an error.

## R3.2 Influence of single minutes after the open
For 09:30-11:00: the largest normalised minute weight, and the range of the common-weight buyer-minus-seller
gap when each of the 69 two-sided minutes is left out in turn (weights renormalised).

# Addendum R4 (14 Dec 2026): final submission check
No new estimate. The 5th percentile of the post-open price gap over the 198 normal days (R2.3 extension) is
added to the saved output, because Table A.4 left that cell empty.
