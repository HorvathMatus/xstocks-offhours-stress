#!/usr/bin/env python3
"""
Paper A tables after the third referee round (writes tables 5, 5b, 9 and A1 of paper_nvda/tables_a, patches the note of
table 7, appends \\nc macros to paper_nvda/numbers_a.tex).

  Table 5   Kraken trades in windows anchored at the press releases (08:48 and 08:55 ET), with the 8-K acceptance on
            12 November as a sensitivity, and the same clock on the 298 normal days before 29 October
  Table 5b  Kraken and Bybit in the minutes in which both traded: per-venue signed basis, median paired gap, share of
            minutes above the threshold and per-venue dollar volume
  Table 9   the side-specific test with the reverse-side comparison in the same draws, a decomposition into incidence
            and conditional share, and influence diagnostics
  Table A1  the matched 15-minute design: eligibility, cells, weights, balance, excluded intervals and estimates
Usage: python3 -I scripts/nvda_tables_rev3.py   (after nvda_tables_rev2.py and nvda_revision3.py)
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from nvda_tables import num, wrap   # noqa: E402

OUT = "paper_nvda/tables_a"
Q3 = json.load(open("output/nvda_revision3/results.json"))
Q2 = json.load(open("output/nvda_revision2/results.json"))


Q4 = json.load(open("output/nvda_revision4/results.json")) if os.path.exists("output/nvda_revision4/results.json") else None


def decomposition():
    """Midpoint split of each mean change into incidence and conditional share (round 4)."""
    D = Q3["decomposition"]

    def one(e, n):
        p1, p0 = D[e]["incidence_pct"] / 100, D[n]["incidence_pct"] / 100
        m1, m0 = D[e]["mean_given_positive"], D[n]["mean_given_positive"]
        inc, size = (p1 - p0) * (m1 + m0) / 2, (m1 - m0) * (p1 + p0) / 2
        return {"inc": inc, "size": size, "tot": inc + size}
    return {"a": one("seller_rich_down", "seller_rich_normal"), "b": one("buyer_cheap_up", "buyer_cheap_normal")}


def n_(x, d=1):
    return "" if x is None else num(x, d)


def ci(c, d=2):
    return f"[{num(c[0], d)}, {num(c[1], d)}]"


def table5():
    A, B, N = Q3["nov12"], Q2["windows"]["2026-11-23"], Q3["normal_days"]
    head = ["& Trades & USD & Median & Rich & \\multicolumn{2}{c}{Seller rich} & Buyer rich \\\\",
            "\\cmidrule(lr){6-7}", "Window (ET) & & (th.) & $b$ (bp) & (\\%) & USD (\\%) & fills (\\%) & USD (\\%) \\\\", "\\midrule"]

    def row(lab, z, d=1):
        return (f"{lab} & {z['trades']:,} & {num(z['usd_k'], 0)} & {num(z['med_b'], 0 if d == 1 else 1)} & {num(z['rich_pct'], d)} & "
                f"{n_(z.get('sell_rich_usd'), d)} & {n_(z.get('sell_rich_fills'), d)} & {n_(z.get('buy_rich_usd'), d)} \\\\")
    body = head + ["\\multicolumn{8}{l}{\\textit{Panel A: 12 November (press release 08:48, 8-K accepted 08:52:41)}} \\\\"]
    for k in ("04:00-07:30", "07:30-08:48", "08:48-09:30", "09:30-11:00", "11:00-16:00", "16:00-20:00"):
        body.append(row(k.replace("-", "--"), A[k]))
    body.append(row("Day", Q2["windows"]["2026-11-12"]["day"]))
    body.append(row("\\textit{07:30--08:52:41, filing}", A["sens 07:30-08:52:41"]))
    body.append(row("\\textit{08:52:41--09:30, filing}", A["sens 08:52:41-09:30"]))
    body.append("\\multicolumn{8}{l}{\\textit{Panel B: 23 November (press release and share's jump 08:55, 8-K accepted 08:57:54)}} \\\\")
    for k in ("04:00-08:55", "08:55-09:30", "09:30-11:00", "11:00-16:00", "16:00-20:00"):
        body.append(row(k.replace("-", "--"), B[k]))
    body.append(row("Day", B["day"]))
    body.append(row("\\textit{08:55--09:00, nested}", Q3["nov23_first5"]))
    body.append(f"\\multicolumn{{8}}{{l}}{{\\textit{{Panel C: all {N['days']} normal days before 29 October, same clock}}}} \\\\")
    for k in ("04:00-07:30", "07:30-08:48", "08:48-09:30", "09:30-11:00", "11:00-16:00"):
        body.append(row(k.replace("-", "--"), N[k], d=2))
    notes = ("Matched NVDAx trades on Kraken, in non-overlapping windows that cover 04:00--20:00 ET and add up to the day "
             "(sensitivity and nested windows in italics). Windows start at the press releases distributed through GlobeNewswire "
             "\\citep{NvidiaCEO2026,NvidiaReinstate2026}. The filing rows start at the SEC acceptance time "
             "\\citep{NvidiaForm8K2026a}, using exact trade timestamps. Rich: token dollar volume more than 100~bp above the "
             "share's same-minute high, in percent of all token volume. Seller rich: seller-initiated dollars or fills more "
             "than 100~bp above the high, in percent of seller-initiated dollars or fills. Buyer rich: the same for "
             "buyer-initiated dollars. Panel C pools the trades of all normal days in each window, with the same definitions.")
    t = wrap("tab:windows", "Event windows on Kraken: prices and sides.", "lrrrrrrr", "\n".join(body), notes, size="\\scriptsize")
    return t.replace("3.5pt", "3.0pt")


def table5b():
    A, B, N = Q3["nov12"], Q2["windows"]["2026-11-23"], Q3["normal_days"]
    head = ["& Paired & \\multicolumn{2}{c}{Median $b$ (bp)} & Median & \\multicolumn{2}{c}{$>$100~bp (\\%)} & \\multicolumn{2}{c}{USD (th.)} \\\\",
            "\\cmidrule(lr){3-4}\\cmidrule(lr){6-7}\\cmidrule(lr){8-9}",
            "Window (ET) & min. & Kraken & Bybit & gap (bp) & Kraken & Bybit & Kraken & Bybit \\\\", "\\midrule"]

    def row(lab, v, kusd_scale=1e3, d=0):
        if not v or not v.get("paired"):
            return f"{lab} & 0 & & & & & & & \\\\"
        k, y = v["kraken"], v["bybit"]
        ka = k.get("above100_pct", k.get("above_high_100_pct"))
        ya = y.get("above100_pct", y.get("above_high_100_pct"))
        ku = "" if k.get("usd_k") is None else num(k["usd_k"] / kusd_scale, 0)
        yu = "" if y.get("usd_k") is None else num(y["usd_k"], 0)
        return (f"{lab} & {v['paired']:,} & {num(k['med_b'], d)} & {num(y['med_b'], d)} & {num(v['med_gap'], d)} & "
                f"{num(ka, d)} & {num(ya, d)} & {ku} & {yu} \\\\")
    body = head + ["\\multicolumn{9}{l}{\\textit{Panel A: 12 November}} \\\\"]
    for k in ("04:00-07:30", "07:30-08:48", "08:48-09:30", "09:30-11:00", "11:00-16:00", "16:00-20:00"):
        body.append(row(k.replace("-", "--"), A[k]["venue"]))
    body.append(row("\\textit{08:53--09:30, filing}", A["sens 08:52:41-09:30"]["venue"]))
    body.append("\\multicolumn{9}{l}{\\textit{Panel B: 23 November}} \\\\")
    for k in ("04:00-08:55", "08:55-09:30", "09:30-11:00", "11:00-16:00", "16:00-20:00"):
        body.append(row(k.replace("-", "--"), B[k]["venue"]))
    body.append(row("\\textit{08:55--09:00, nested}", Q3["nov23_first5"]["venue"]))
    body.append(f"\\multicolumn{{9}}{{l}}{{\\textit{{Panel C: normal days before 29 October, medians across days}}}} \\\\")
    for k in ("04:00-07:30", "07:30-08:48", "08:48-09:30", "09:30-11:00", "11:00-16:00"):
        v = N[k]["venue"]
        body.append(f"{k.replace('-', '--')} & {v['paired']:,} ({v['days']}) & {num(v['kraken']['med_b'], 1)} & {num(v['bybit']['med_b'], 1)} & "
                    f"{num(v['med_gap'], 1)} & {num(v['kraken']['above100_pct'], 1)} & {num(v['bybit']['above100_pct'], 1)} & & \\\\")
    notes = ("Minutes in which both venues traded. In each, the last Kraken trade and Bybit's 1-minute close (converted from "
             "USDT at Bybit's USDC/USDT close) are divided by $m$ and compared with the same share bar. Median $b$: signed basis "
             "against the share's previous close. Median gap: median over paired minutes of the log difference between the "
             "Kraken and Bybit prices, which need not equal the difference of the two medians. $>$100~bp: percent of paired "
             "minutes in which the venue's price was more than 100~bp above the share's same-minute high. USD: each venue's "
             "dollar volume in the paired minutes. The filing row starts at 08:53, the first full minute after the 8-K "
             "acceptance. Panel C: for each normal day, the same statistics over that day's paired minutes, then the median "
             "across days (mean for the $>$100~bp columns), with all paired minutes and, in parentheses, the number of days "
             "with paired minutes. Bybit does not report the aggressor side.")
    t = wrap("tab:venues", "Kraken and Bybit in the minutes in which both traded.", "lrrrrrrrr", "\n".join(body), notes, size="\\scriptsize")
    return t.replace("3.5pt", "3.0pt")


def table7_patch():
    p = f"{OUT}/table7.tex"
    t = open(p).read()
    ex = Q2["persist"]["example"]
    new = (f"Example on 12 November: {len(ex) - 1} buyer-initiated fills at {ex[0]['t']}, the first at $b$ = {num(ex[0]['b'], 0)}~bp "
           f"and ORD = {num(ex[0]['ord'], 0)}~bp, the last at $b$ = {num(ex[-2]['b'], 0)} and ORD = {num(ex[-2]['ord'], 0)}, "
           f"and a buyer-initiated fill at {ex[-1]['t']} with $b$ = {num(ex[-1]['b'], 0)}~bp that ends the episode.")
    t = re.sub(r"Example on 12 November \(time, aggressor, \$b\$ in bp\):.*?b 11\.", new, t, flags=re.S)
    t = re.sub(r"Example on 12 November: \d+ buyer-initiated fills.*?ends the episode\.", new, t, flags=re.S)
    t = t.replace("Episodes are censored at 60 minutes or at 20:00 ET.",
                  "Episodes still open after 60 minutes or at 20:00 ET are censored, and the median trade counts use completed "
                  "episodes only.")
    t = t.replace("At 10~bp, 58\\% of the deviation is in seller-initiated trades.",
                  "At 10~bp, 58\\% of the deviation from 29 October to 27 November is in seller-initiated trades, a "
                  "distance-weighted share that differs from the buyer share of rich dollars on 12 November in the text.")
    open(p, "w").write(t)


def table8_patch():
    """Table 9 (extreme days): state numerator and denominator of the volume shares (round 4)."""
    p = f"{OUT}/table8.tex"
    t = open(p).read()
    old = ("Volume shares divide by the dollar volume of all matched trades, those with a share close in the previous 60 "
           "seconds. Numerators count trades with ORD above the threshold, which requires a share bar in the same minute, so "
           "trades in minutes without a share bar enter the denominator and count as within the range. Table~\\ref{tab:side} "
           "instead divides by trades with a same-minute share bar.")
    new = ("Volume shares are in dollars. They divide the dollar volume of trades with ORD above the threshold, which "
           "requires a share bar in the same minute, by the dollar volume of all trades matched to a share close in the "
           "previous 60 seconds. Trades without a same-minute share bar contribute only to the denominator. "
           "Table~\\ref{tab:side} restricts both numerator and denominator to trades with a same-minute bar.")
    t = t.replace(old, new)
    if "Volume shares are in dollars" not in t:
        i = t.index("\\end{minipage}")
        t = t[:i].rstrip() + " " + new + "\n" + t[i:]
    open(p, "w").write(t)


def table9():
    S2, S3, D = Q2["side"], Q3["side"], Q3["decomposition"]
    body = ["Specification & Est. & s.e. & $p$ & Dates 95\\% & Weeks 95\\% & Stock-days & Down/up & Tail \\\\", "\\midrule",
            "\\multicolumn{9}{l}{\\textit{Panel A: Stock-days, 15 tokens}} \\\\"]
    labels = [("dollars", "Seller rich vs.\\ buyer cheap, dollars (H3)"), ("fills", "Same, fills"),
              ("all_trades", "All trades: rich vs.\\ cheap (H2)"), ("other_sides", "Reverse sides: buyer rich vs.\\ seller cheap"),
              ("min_activity", "H3, both sides $\\geq$ USD 1,000 and 5 fills"), ("abs_return_rule", "H3, extreme = $|$return$|\\geq$5\\%"),
              ("pre_turnover_panel", "H3, panel by turnover before 29 Oct."), ("ex_nvda", "H3, without NVDA"),
              ("margin_post", "H3, margin pairs, from 20 Feb.\\ 2026"), ("other_post", "H3, other tokens, from 20 Feb.\\ 2026")]
    for k, lab in labels:
        z = S2[k]
        body.append(f"{lab} & {num(z['point'], 2)} & {num(z['ols']['se'], 2)} & {num(z['ols']['p'], 3)} & "
                    f"{ci(z['ci_dates'])} & {ci(z['ci_weeks'])} & {z['stock_days']:,} & {z['down_days']}/{z['up_days']} & "
                    f"{z['down_days_with_tail']}/{z['up_days_with_tail']} \\\\")
    for k, lab in (("h3_minus_reverse", "H3 minus reverse sides (same draws)"), ("h3_minus_h2", "H3 minus H2 (same draws)")):
        a, w = S3[f"{k}_dates"], S3[f"{k}_weeks"]
        body.append(f"{lab} & {num(a['point'], 2)} & & {num(a['p'], 3)}$^{{\\dagger}}$ & {ci(a['ci'])} & {ci(w['ci'])} & & & \\\\")
    a, w = S2["margin_minus_other_dates"], S2["margin_minus_other_weeks"]
    body.append(f"Margin minus other (same draws) & {num(a['point'], 2)} & & {num(a['p'], 3)}$^{{\\dagger}}$ & {ci(a['ci'])} & {ci(w['ci'])} & & & \\\\")
    lo, lt = S3["leave_one_date_out"], S3["leave_one_token_out"]
    import datetime as _dt
    dlab = _dt.date.fromisoformat(lo["most_influential_date"]).strftime("%-d %b.\\ %Y")
    body.append(f"H3, leaving out one date & \\multicolumn{{4}}{{l}}{{{num(lo['min'], 2)} to {num(lo['max'], 2)}, "
                f"the lowest without {dlab}}} & & & \\\\")
    body.append(f"H3, leaving out one token & \\multicolumn{{4}}{{l}}{{{num(lt['min'], 2)} (without {lt['min_token']}) to "
                f"{num(lt['max'], 2)} (without {lt['max_token']})}} & & & \\\\")
    body += ["\\midrule", "\\multicolumn{9}{l}{\\textit{Panel B: Incidence and size of the tail outcomes}} \\\\",
             "Outcome, days & Stock- & With & Incid. & Mean if & Mean & Tokens & Dates & \\\\",
             "& days & tail & (\\%) & tail (pp) & (pp) & & & \\\\", "\\midrule"]
    for k, lab in (("seller_rich_normal", "Seller rich, normal"), ("seller_rich_down", "Seller rich, extreme down"),
                   ("buyer_cheap_normal", "Buyer cheap, normal"), ("buyer_cheap_up", "Buyer cheap, extreme up"),
                   ("buyer_rich_down", "Buyer rich, extreme down"), ("seller_cheap_up", "Seller cheap, extreme up")):
        z = D[k]
        body.append(f"{lab} & {z['days']:,} & {z['positive_days']} & {num(z['incidence_pct'], 1)} & {n_(z['mean_given_positive'], 1)} & "
                    f"{num(z['mean'], 2)} & {len(z['tokens'])} & {z['dates']} & \\\\")
    dec = decomposition()
    body += ["\\midrule", "\\multicolumn{9}{l}{\\textit{Panel C: Decomposition of the H3 estimate (pp)}} \\\\",
             "& Seller & Buyer & Diff. & & & & & \\\\", "& rich & cheap & & & & & & \\\\", "\\midrule"]
    for k, lab in (("inc", "Incidence of any tail execution"), ("size", "Volume share when positive"), ("tot", "Total change from normal days")):
        body.append(f"{lab} & {num(dec['a'][k], 2)} & {num(dec['b'][k], 2)} & {num(dec['a'][k] - dec['b'][k], 2)} & & & & & \\\\")
    notes = ("Shares, regression and bootstrap as defined in Section~\\ref{sec:method}. Panel A: estimates in percentage "
             "points, standard errors clustered by date, and percentile intervals from 9,999 draws of dates or of calendar "
             "weeks. Unmarked $p$-values come from the clustered standard errors. $^{\\dagger}$Bootstrap tail probability over "
             "the date draws. Fills: the same shares computed from counts of fills. Down/up: extreme down and up stock-days. "
             "Tail: extreme down (up) stock-days with a positive value of the row's first (second) outcome. Leaving out one "
             "date or one token: point estimates of the H3 row. Panel B: stock-days with volume on the side, those with a "
             "positive outcome and their percentage, the mean outcome on those days, the mean over all stock-days (incidence "
             "times conditional mean), and the distinct tokens and dates with a positive outcome. Panel C: each change from "
             "normal to extreme days split into $(p_1-p_0)(m_1+m_0)/2$ from incidence $p$ and $(m_1-m_0)(p_1+p_0)/2$ from the "
             "conditional mean $m$, with 1 for extreme and 0 for normal days, from unrounded values.")
    t = wrap("tab:side", "Do sellers trade far above the share on down days more than buyers trade far below it on up days?",
             ">{\\raggedright\\arraybackslash}p{3.7cm}cccccccc", "\n".join(body), notes, size="\\scriptsize")
    return t.replace("3.5pt", "2.2pt").replace("\\begin{table}[!t]", "\\begin{table}[p]")


def tableA1():
    M, Dg = Q3["matched"], Q3["matched"]["design"]
    a, x = M["all"], M["ex_nvda"]

    def two(k, d=0, f=lambda z, k: z[k]):
        return f"{num(f(a, k), d)} & {num(f(x, k), d)}"
    rows = [("\\multicolumn{3}{l}{\\textit{Panel A: Eligible intervals}}", None),
            ("15-minute intervals with token trades and a share return", f"{Dg['after_abs_return_cap']:,} & "),
            ("Large down moves / with seller volume", f"{Dg['large_down']:,} / {Dg['large_down_with_seller_volume']:,} & "),
            ("Large up moves / with buyer volume", f"{Dg['large_up']:,} / {Dg['large_up_with_buyer_volume']:,} & "),
            ("\\multicolumn{3}{l}{\\textit{Panel B: Matched cells}}", None),
            ("Eligible down / up moves", f"{a['eligible_down']:,} / {a['eligible_up']:,} & {x['eligible_down']:,} / {x['eligible_up']:,}"),
            ("Down / up moves in common cells", f"{a['down_in_cells']:,} / {a['up_in_cells']:,} & {x['down_in_cells']:,} / {x['up_in_cells']:,}"),
            ("Cells with both directions", two("cells")),
            ("Sum of minimum counts (weight base)", two("sum_min_counts")),
            ("Largest cell weight (\\%)", f"{num(100 * a['max_cell_weight'], 1)} & {num(100 * x['max_cell_weight'], 1)}"),
            ("Ten largest cells, weight (\\%)", f"{num(100 * a['top10_cells_weight'], 1)} & {num(100 * x['top10_cells_weight'], 1)}"),
            ("Largest token weight (\\%)", f"{num(100 * max(a['weight_by_token'].values()), 1)} ({max(a['weight_by_token'], key=a['weight_by_token'].get)}) & "
                                            f"{num(100 * max(x['weight_by_token'].values()), 1)} ({max(x['weight_by_token'], key=x['weight_by_token'].get)})"),
            ("Dates with an eligible interval", two("dates")),
            ("\\multicolumn{3}{l}{\\textit{Panel C: Balance, means}}", None),
            ("$|R|$ (\\%), eligible down / up", f"{num(a['balance_unmatched']['absR_down'], 2)} / {num(a['balance_unmatched']['absR_up'], 2)} & "
                                                f"{num(x['balance_unmatched']['absR_down'], 2)} / {num(x['balance_unmatched']['absR_up'], 2)}"),
            ("$|R|$ (\\%), weighted cells, down / up", f"{num(a['balance_weighted']['absR_down'], 2)} / {num(a['balance_weighted']['absR_up'], 2)} & "
                                                       f"{num(x['balance_weighted']['absR_down'], 2)} / {num(x['balance_weighted']['absR_up'], 2)}"),
            ("Lagged token volume (USD th.), weighted, down / up", f"{num(a['balance_weighted']['lag_usd_down'] / 1e3, 1)} / {num(a['balance_weighted']['lag_usd_up'] / 1e3, 1)} & "
                                                                    f"{num(x['balance_weighted']['lag_usd_down'] / 1e3, 1)} / {num(x['balance_weighted']['lag_usd_up'] / 1e3, 1)}"),
            ("Excluded intervals", f"{a['excluded']['n']:,} & {x['excluded']['n']:,}"),
            ("$|R|$ (\\%), excluded / retained", f"{num(a['excluded']['absR_mean'], 2)} / {num(a['excluded']['absR_mean_kept'], 2)} & "
                                                 f"{num(x['excluded']['absR_mean'], 2)} / {num(x['excluded']['absR_mean_kept'], 2)}"),
            ("Excluded in the largest-move bin (\\%)", f"{num(100 * a['excluded']['share_top_half_pct_excluded'], 0)} & {num(100 * x['excluded']['share_top_half_pct_excluded'], 0)}"),
            ("\\multicolumn{3}{l}{\\textit{Panel D: Estimates (pp)}}", None),
            ("Seller rich, down moves, net of calm", f"{num(a['component_seller_rich_excess_down'], 2)} & {num(x['component_seller_rich_excess_down'], 2)}"),
            ("Buyer cheap, up moves, net of calm", f"{num(a['component_buyer_cheap_excess_up'], 2)} & {num(x['component_buyer_cheap_excess_up'], 2)}"),
            ("Difference", f"{num(a['effect'], 2)} & {num(x['effect'], 2)}"),
            ("95\\% interval, dates", f"{ci(a['ci'])} & {ci(x['ci'])}"),
            ("$p$", f"{num(a['p'], 3)} & {num(x['p'], 3)}"),
            ("Bootstrap draws", f"{a['draws']:,} & {x['draws']:,}")]
    if Q4:
        b4, o4 = Q4["baseline"], Q4["outlier_reinstated"]
        fx, rc = b4["fixed_calm_all_dates"], b4["recomputed_calm_all_dates"]
        rows += [("\\multicolumn{3}{l}{\\textit{Panel E: Influence and sensitivity, 15 tokens}}", None),
                 ("NVDA weight units / share of the weighted contrast (\\%)",
                  f"{num(b4['nvda_weight_units'], 0)} / {num(100 * b4['nvda_contribution_share'], 1)} & "),
                 ("Estimate with the dropped interval reinstated", f"{num(o4['fixed_calm_eligible_dates']['effect'], 2)} & "),
                 ("\\quad 95\\% interval, dates ($p$)", f"{ci(o4['fixed_calm_eligible_dates']['ci'])} ({num(o4['fixed_calm_eligible_dates']['p'], 3)}) & "),
                 (f"Interval, all {b4['all_dates']} dates drawn, calm means fixed ($p$)", f"{ci(fx['ci'])} ({num(fx['p'], 3)}) & "),
                 ("Interval, same draws, calm means re-estimated ($p$)", f"{ci(rc['ci'])} ({num(rc['p'], 3)}) & ")]
    body = ["& 15 tokens & Without NVDA \\\\", "\\midrule"]
    for lab, v in rows:
        body.append(f"{lab} \\\\" if v is None else f"{lab} & {v} \\\\")
    notes = ("Construction in \\ref{app:matched}. $R$: the share's 15-minute log return in percent. Large moves: the "
             "top 2\\% of a token's $|R|$ among its intervals with token trades. Weights: the smaller of the down and up counts "
             "in each cell, normalised to sum to one. Balance and component means use these weights. Excluded intervals: "
             "eligible large moves in cells without a move in the other direction. Largest-move bin: the top 0.5\\% of $|R|$. "
             "Bootstrap: dates drawn with replacement jointly across tokens, cells and weights recomputed in each draw, "
             "thresholds, terciles and calm means held at their full-sample values, so the intervals are conditional on them. "
             "$p$: bootstrap tail probability as in Table~\\ref{tab:side}. Panel E: the share of the weighted contrast is "
             "the sum over NVDA cells of weight times (down mean minus up mean), divided by the same sum over all cells. The "
             "dropped interval is the one with $|R|>20$, and reinstating it also changes the ranks of its token's moves. The "
             "last two rows draw from all dates with any interval, with the calm means either fixed or re-estimated from the "
             "drawn dates.")
    return wrap("tab:matched", "Matched 15-minute comparison: design and estimates.", "lcc", "\n".join(body), notes, size="\\scriptsize")


def macros():
    A, N, S3, D, M = Q3["nov12"], Q3["normal_days"], Q3["side"], Q3["decomposition"], Q3["matched"]
    r, o, f = A["08:48-09:30"], A["09:30-11:00"], A["sens 08:52:41-09:30"]
    pre, cl, sel = A["pre_release"], A["clusters_0848_0930"], A["sellers_0848_0930"]
    n23 = Q3["nov23_first5"]
    m = {"RelMedB": num(r["med_b"], 0), "RelRich": num(r["rich_pct"], 0), "RelSellRichUsd": num(r["sell_rich_usd"], 1),
         "RelSellRichFills": num(r["sell_rich_fills"], 0), "RelBuyRichUsd": num(r["buy_rich_usd"], 0), "RelBuy": num(r["buy_pct"], 0),
         "RelKrakenB": num(r["venue"]["kraken"]["med_b"], 0), "RelBybitB": num(r["venue"]["bybit"]["med_b"], 0),
         "RelGap": num(r["venue"]["med_gap"], 0), "RelPaired": str(r["venue"]["paired"]),
         "RelKrakenAbove": num(r["venue"]["kraken"]["above100_pct"], 0), "RelBybitAbove": num(r["venue"]["bybit"]["above100_pct"], 0),
         "PreMedB": num(A["07:30-08:48"]["med_b"], 0), "PreRich": num(A["07:30-08:48"]["rich_pct"], 1),
         "PreNormalRich": num(N["07:30-08:48"]["rich_pct"], 2), "FirstRich": pre["first_rich"], "PreRichTrades": str(pre["rich_trades"]),
         "PreRichUsd": num(pre["rich_usd_k"], 1), "PreRichDayShare": num(100 * pre["rich_usd_k"] / A["day_rich_usd_k"], 2),
         "FilMedB": num(f["med_b"], 0), "FilSellRichUsd": num(f["sell_rich_usd"], 1), "FilSellRichFills": num(f["sell_rich_fills"], 1),
         "OpenSellRichUsd": num(o["sell_rich_usd"], 1), "OpenRich": num(o["rich_pct"], 1), "OpenBuyRichUsd": num(o["buy_rich_usd"], 0),
         "OpenKrakenUsd": num(o["venue"]["kraken"]["usd_k"] / 1e6, 2), "OpenBybitUsd": num(o["venue"]["bybit"]["usd_k"] / 1e3, 2),
         "DropOne": num(cl["1"]["sell_rich_usd"], 1), "DropThree": num(cl["3"]["sell_rich_usd"], 1), "DropFive": num(cl["5"]["sell_rich_usd"], 1),
         "SellFills": str(sel["fills"]), "SellClusters": str(sel["clusters"]), "BigClusters": str(sel["big_clusters"]),
         "BigMedB": num(sel["big_med_b"], 0), "ExThreeMedB": num(sel["ex3_med_b"], 0),
         "BuyerShareRich": num(A["buyer_share_of_rich_usd"], 0), "NormalDays": str(N["days"]),
         "ReinFiveRich": num(n23["rich_pct"], 1), "ReinFiveBuyRich": num(n23["buy_rich_usd"], 0), "ReinFivePaired": str(n23["venue"]["paired"]),
         "ReinFiveKrakenB": num(n23["venue"]["kraken"]["med_b"], 0), "ReinFiveBybitB": num(n23["venue"]["bybit"]["med_b"], 0),
         "HRev": num(S3["h3_minus_reverse_dates"]["point"], 2), "HRevLo": num(S3["h3_minus_reverse_dates"]["ci"][0], 2),
         "HRevHi": num(S3["h3_minus_reverse_dates"]["ci"][1], 2), "HRevP": num(S3["h3_minus_reverse_dates"]["p"], 3),
         "HRevWLo": num(S3["h3_minus_reverse_weeks"]["ci"][0], 2), "HRevWHi": num(S3["h3_minus_reverse_weeks"]["ci"][1], 2),
         "HTwoP": num(S3["h3_minus_h2_dates"]["p"], 3),
         "LodoMin": num(S3["leave_one_date_out"]["min"], 2), "LodoMax": num(S3["leave_one_date_out"]["max"], 2),
         "LodoDate": "29 January 2026" if S3["leave_one_date_out"]["most_influential_date"] == "2026-01-29" else S3["leave_one_date_out"]["most_influential_date"],
         "LotoMin": num(S3["leave_one_token_out"]["min"], 2), "LotoMax": num(S3["leave_one_token_out"]["max"], 2),
         "LotoMinTok": S3["leave_one_token_out"]["min_token"], "LotoMaxTok": S3["leave_one_token_out"]["max_token"],
         "IncDown": num(D["seller_rich_down"]["incidence_pct"], 1), "IncNormS": num(D["seller_rich_normal"]["incidence_pct"], 1),
         "IncUp": num(D["buyer_cheap_up"]["incidence_pct"], 1), "IncNormB": num(D["buyer_cheap_normal"]["incidence_pct"], 1),
         "CondDown": num(D["seller_rich_down"]["mean_given_positive"], 0), "CondNormS": num(D["seller_rich_normal"]["mean_given_positive"], 0),
         "CondUp": num(D["buyer_cheap_up"]["mean_given_positive"], 0), "CondNormB": num(D["buyer_cheap_normal"]["mean_given_positive"], 0),
         "TokDown": str(len(D["seller_rich_down"]["tokens"])), "DatesDown": str(D["seller_rich_down"]["dates"]),
         "TokUp": str(len(D["buyer_cheap_up"]["tokens"])), "DatesUp": str(D["buyer_cheap_up"]["dates"]),
         "SellerDownDays": str(D["seller_rich_down"]["days"]), "OverlapDown": str(D["overlap_down_both_sides_rich"]),
         "OverlapUp": str(D["overlap_up_both_sides_cheap"]),
         "MatchEff": num(M["all"]["effect"], 2), "MatchLo": num(M["all"]["ci"][0], 2), "MatchHi": num(M["all"]["ci"][1], 2),
         "MatchP": num(M["all"]["p"], 3), "MatchExN": num(M["ex_nvda"]["effect"], 2), "MatchExNLo": num(M["ex_nvda"]["ci"][0], 2),
         "MatchExNHi": num(M["ex_nvda"]["ci"][1], 2), "MatchExNP": num(M["ex_nvda"]["p"], 3),
         "MatchCompA": num(M["all"]["component_seller_rich_excess_down"], 2), "MatchCompB": num(M["all"]["component_buyer_cheap_excess_up"], 2),
         "MatchCells": str(M["all"]["cells"]), "MatchWeightBase": str(M["all"]["sum_min_counts"]),
         "MatchDown": f"{M['all']['down_in_cells']:,}", "MatchUp": f"{M['all']['up_in_cells']:,}",
         "MatchEligDown": f"{M['all']['eligible_down']:,}", "MatchEligUp": f"{M['all']['eligible_up']:,}",
         "MatchLargeDown": f"{M['design']['large_down']:,}", "MatchLargeUp": f"{M['design']['large_up']:,}",
         "MatchIntervals": f"{M['design']['after_abs_return_cap']:,}", "MatchExcl": str(M["all"]["excluded"]["n"]),
         "MatchExclR": num(M["all"]["excluded"]["absR_mean"], 2), "MatchKeptR": num(M["all"]["excluded"]["absR_mean_kept"], 2),
         "RelKrakenUsd": num(r["venue"]["kraken"]["usd_k"] / 1e6, 2), "RelBybitUsd": num(r["venue"]["bybit"]["usd_k"] / 1e3, 2),
         "RelBuyRichUsdOne": num(r["buy_rich_usd"], 1), "OpenBuyRichUsdOne": num(o["buy_rich_usd"], 1)}
    import numpy as np
    import pandas as pd
    from nvda_revision import PANEL
    tot = nob = 0.0
    for tk in PANEL:
        x = pd.read_parquet(f"output/wide/trades/{tk}.parquet", columns=["usd", "b", "high"])
        x = x[x.b.notna()]
        u, n = x.usd.sum(), x.usd[x.high.isna()].sum()
        tot, nob = tot + u, nob + n
        if tk == "NVDA":
            m["NoBarNvda"] = num(100 * n / u, 2)
    m["NoBarPanel"] = num(100 * nob / tot, 2)
    if Q4:
        m["DropSimple"] = num(100 * (np.exp(Q4["dropped"][0]["R"] / 100) - 1), 0)
        fx = Q4["baseline"]["fixed_calm_all_dates"]["ci"]
        m["CalmFixLo"], m["CalmFixHi"] = num(fx[0], 2), num(fx[1], 2)
    E = json.load(open("output/nvda_episode/results.json"))
    m["PreDaysAll"] = str(E["pre_normal"]["days"] + E["pre_extreme"]["days"])
    dec = decomposition()
    m.update({"DecIncA": num(dec["a"]["inc"], 2), "DecSizeA": num(dec["a"]["size"], 2), "DecIncB": num(dec["b"]["inc"], 2),
              "DecSizeB": num(dec["b"]["size"], 2), "DecInc": num(dec["a"]["inc"] - dec["b"]["inc"], 2),
              "DecSize": num(dec["a"]["size"] - dec["b"]["size"], 2),
              "DecIncShare": num(100 * (dec["a"]["inc"] - dec["b"]["inc"]) / (dec["a"]["tot"] - dec["b"]["tot"]), 0)})
    if Q4:
        b4, o4 = Q4["baseline"], Q4["outlier_reinstated"]
        d0 = Q4["dropped"][0]
        m.update({"NvdaUnits": num(b4["nvda_weight_units"], 0), "NvdaContrib": num(100 * b4["nvda_contribution_share"], 0),
                  "NvdaWeight": num(100 * b4["nvda_weight_units"] / b4["weight_base"], 1),
                  "DropTok": d0["ticker"], "DropR": num(d0["R"], 1),
                  "OutEff": num(o4["fixed_calm_eligible_dates"]["effect"], 2),
                  "OutLo": num(o4["fixed_calm_eligible_dates"]["ci"][0], 2), "OutHi": num(o4["fixed_calm_eligible_dates"]["ci"][1], 2),
                  "CalmLo": num(b4["recomputed_calm_all_dates"]["ci"][0], 2), "CalmHi": num(b4["recomputed_calm_all_dates"]["ci"][1], 2),
                  "CalmP": num(b4["recomputed_calm_all_dates"]["p"], 3), "AllDates": str(b4["all_dates"])})
    p = "paper_nvda/numbers_a.tex"
    s = open(p).read()
    s = s.split("% added by scripts/nvda_tables_rev3.py\n")[0]
    s += "% added by scripts/nvda_tables_rev3.py\n" + "\n".join(f"\\newcommand{{\\nc{k}}}{{{v}}}" for k, v in m.items()) + "\n"
    open(p, "w").write(s)


def main():
    for fn, f in (("table5.tex", table5), ("table5b.tex", table5b), ("table9.tex", table9), ("tableA1.tex", tableA1)):
        open(f"{OUT}/{fn}", "w").write(f())
    table7_patch()
    table8_patch()
    macros()
    print("ok")


if __name__ == "__main__":
    main()
