#!/usr/bin/env python3
"""
Tables 3-5, Figure 2 and number macros of paper A (Nvidia under stress), in paper_nvda/.

  Table 3  the episode day by day (output/nvda_episode/days.csv, pre-scandal averages from results.json)
  Table 4  the resignation morning: who traded at rich prices, and Kraken against Bybit (output/venues/nvda_bybit.json)
  Table 5  how long deviations lasted and the money left on the table
  Figure 2 rich and cheap token volume and the share's return, day by day
Macros: paper_nvda/numbers_a.tex (prefix \\na).

Usage: python3 -I scripts/nvda_tables.py
"""
import json
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

OUT = "paper_nvda"
E = json.load(open("output/nvda_episode/results.json"))
V = json.load(open("output/venues/nvda_bybit.json"))
DAYS = pd.read_csv("output/nvda_episode/days.csv")
EVENTS = {"2026-10-29": "NYT report", "2026-11-09": "Investigation", "2026-11-12": "Resignation",
          "2026-11-17": "Results", "2026-11-23": "Reinstatement"}


def num(x, d=1):
    if x is None or (isinstance(x, float) and np.isnan(x)):
        return ""
    s = f"{abs(x):,.{d}f}"
    return ("$-$" if x < 0 else "") + s


def wrap(label, caption, colspec, body, notes, size="\\footnotesize"):
    return (f"\\begin{{table}}[!t]\n\\centering\n\\caption{{{caption}}}\n\\label{{{label}}}\n{size}\n"
            f"\\setlength{{\\tabcolsep}}{{3.5pt}}\n\\begin{{tabular}}{{{colspec}}}\n\\toprule\n{body}\n\\bottomrule\n"
            f"\\end{{tabular}}\n\\begin{{minipage}}{{\\textwidth}}\\footnotesize\\smallskip\n\\textit{{Notes:}} {notes}\n"
            f"\\end{{minipage}}\n\\end{{table}}\n")


def table3():
    head = ("& Event & Share & Range & Trades & USD & Median & Mean & Rich & Cheap & Buyer & Money \\\\\n"
            "& & ret.\\ (\\%) & (\\%) & & (th.) & $b$ (bp) & $|b|$ (bp) & (\\%) & (\\%) & (\\%) & (USD th.) \\\\\n\\midrule")
    rows = []
    for lab, k in (("Before 29 Oct., normal days", "pre_normal"), ("Before 29 Oct., extreme days", "pre_extreme")):
        z = E[k]
        rows.append(f"\\multicolumn{{2}}{{l}}{{{lab} ({z['days']})}} & {num(z['ret_abs_pct'])}$^a$ & {num(z['range_pct'])} & "
                    f"{num(z['trades'], 0)} & {num(z['usd_k'], 0)} & {num(z['med_b'])} & {num(z['mean_abs_b'])} & {num(z['rich_pct'], 2)} & "
                    f"{num(z['cheap_pct'], 2)} & {num(z['buy_pct'], 0)} & {num(z['money_k'], 2)} \\\\")
    rows.append("\\midrule")
    for r in DAYS.itertuples():
        d = pd.Timestamp(r.date)
        ev = EVENTS.get(r.date, "")
        lab = f"{d.day} {d.strftime('%b')}."
        line = (f"{lab} & {ev} & {num(r.ret_pct)} & {num(r.range_pct)} & {num(r.trades, 0)} & {num(r.usd_k, 0)} & {num(r.med_b)} & "
                f"{num(r.mean_abs_b)} & {num(r.rich_pct)} & {num(r.cheap_pct)} & {num(r.buy_pct, 0)} & {num(r.money_k)} \\\\")
        rows.append(("\\textbf{" + lab + "}" + line[len(lab):]) if ev else line)
    notes = ("NVDAx token trades on Kraken in the pre-market, regular and post-market sessions (04:00--20:00 ET) matched "
             "to NVDA 1-minute bars. Share return: close to close, range: log high--low range from 04:00 to 20:00 ET. $b$: "
             "dividend-adjusted basis (Eq.~\\ref{eq:basis}). Rich (cheap): token dollar volume more than 100~bp above the "
             "share's high (below its low) in the same minute, in percent of the day's token volume. Buyer: buyer-initiated "
             "share of token volume. Money: profit left on the table after a 10~bp fee, "
             "$\\sum_j \\mathrm{USD}_j(\\mathrm{ORD}_j-10~\\mathrm{bp})^{+}$ (Section~\\ref{sec:method}). The first two rows "
             "average NVDA's normal and extreme days (top 5\\% of its intraday range) from August 2025 to 28 October 2026, "
             "number of days in parentheses. $^a$ Mean absolute return. Bold: event days.")
    return wrap("tab:days", "The Nvidia episode day by day.", "llrrrrrrrrrr", head + "\n" + "\n".join(rows), notes, "\\scriptsize")


def table4():
    w = E["nov12_window"]
    body = ["\\multicolumn{6}{l}{\\textit{Panel A: Kraken trades by aggressor and size, 12 November, 08:30--11:00 ET}} \\\\",
            "Aggressor & Size (USD) & Trades & Volume (\\%) & Median $b$ (bp) & Above high (\\%) \\\\", "\\midrule"]
    for r in E["nov12_who"]:
        body.append(f"{'Buyer' if r['side'] == 'buy' else 'Seller'} & {r['size'].replace('<', '$<$').replace('>', '$>$')} & {r['trades']} & "
                    f"{num(100 * r['usd_share'])} & {num(r['med_b'], 0)} & {num(100 * r['above_high_share'], 0)} \\\\")
    body += [f"All & & {w['trades']:,} & 100.0 & & \\\\", "\\midrule",
             "\\multicolumn{6}{l}{\\textit{Panel B: Kraken and Bybit, last token price in each minute against the share}} \\\\",
             "Window (ET) & Venue & Minutes & USD (th.) & Median $b$ (bp) & Above high (\\% min.) \\\\", "\\midrule"]
    for key, lab in (("2026-11-11 16:00-20:00", "11 Nov., 16:00--20:00"), ("2026-11-12 08:30-11:00", "12 Nov., 08:30--11:00"),
                     ("2026-11-12 09:30-16:00", "12 Nov., 09:30--16:00"), ("2026-11-23 08:30-11:00", "23 Nov., 08:30--11:00"),
                     ("2026-11-23 09:30-16:00", "23 Nov., 09:30--16:00")):
        if key not in V:
            continue
        for venue in ("kraken", "bybit"):
            z = V[key][venue]
            body.append(f"{lab if venue == 'kraken' else ''} & {venue.capitalize()} & {z['minutes']} & {num(z['usd'] / 1e3, 0)} & "
                        f"{num(z['med_basis'], 0)} & {num(z['pct_min_above_high'], 0)} \\\\")
    notes = ("Panel A: matched NVDAx trades on Kraken, $b$ against the close of the last share bar ending at most 60 seconds "
             "before the trade, \\textit{above the share's high}: token price per share above the high of the share's bar "
             "for the same minute. Panel B: the token's last price in each minute with a trade (Kraken) or 1-minute close "
             "(Bybit, USDT converted to USD at Bybit's USDC/USDT close) against the share's close, high and low in the same "
             "minute, so both venues are measured alike. Bybit volume is the quote volume of its 1-minute klines.")
    return wrap("tab:who", "The resignation morning: who traded, and where.", "llrrrr", "\n".join(body), notes, "\\scriptsize")


def table5():
    P = E["persist"]
    body = ["\\multicolumn{6}{l}{\\textit{Panel A: Out-of-range episodes ($>$50~bp): share ended within (\\%)}} \\\\",
            "& Episodes & 1 min & 5 min & 15 min & 60 min \\\\", "\\midrule"]
    for k, lab in (("before_rich", "Before 29 Oct., rich"), ("before_cheap", "Before 29 Oct., cheap"),
                   ("stress_rich", "5--27 Nov., rich"), ("stress_cheap", "5--27 Nov., cheap")):
        if k in P:
            z = P[k]
            body.append(f"{lab} & {z['n']} & " + " & ".join(num(100 * z['ended_by'][h], 0) for h in ("1", "5", "15", "60")) + " \\\\")
    body += ["\\midrule", "\\multicolumn{6}{l}{\\textit{Panel B: Money left on the table, 29 October to 27 November}} \\\\",
             "Cost (bp) & Vol.\\ $>c$ (USD th.) & Money (USD th.) & Rich (\\%) & 12 Nov.\\ (\\%) & \\\\", "\\midrule"]
    for c in ("10", "20", "50", "100"):
        z = E["episode_costs"][c]
        body.append(f"{c} & {num(z['usd_profitable_k'], 0)} & {num(z['money_k'])} & {num(100 * z['rich_share'], 0)} & {num(100 * z['nov12_share'], 0)} & \\\\")
    notes = ("Panel A: an episode starts with a token trade more than 50~bp above the share's same-minute high (rich) or "
             "below its low (cheap) and ends at the next token trade inside the share's range, censored at 60 minutes or "
             "at 20:00 ET (Kaplan--Meier estimates). Because the end is observed at the next token trade, durations are upper "
             "bounds. Panel B: $\\sum_j \\mathrm{USD}_j(\\mathrm{ORD}_j-c)^{+}$ over matched NVDAx trades, with $c$ = 10~bp "
             "for one Kraken taker fee \\citep{KrakenPro2025}, 20~bp for a round trip, and higher costs for traders without "
             "inventory or access to creation.")
    return wrap("tab:persist", "How long the deviations lasted, and what they were worth.", "lrrrrr", "\n".join(body), notes, "\\scriptsize")


def table6():
    I = E["intervals"]

    def c(z, k):
        st = "^{***}" if z[k]["p"] < 0.01 else "^{**}" if z[k]["p"] < 0.05 else "^{*}" if z[k]["p"] < 0.1 else ""
        return f"${'-' if z[k]['b'] < 0 else ''}{abs(z[k]['b']):.2f}{st}$", f"$({z[k]['se']:.2f})$"
    cols = [(I["pre"]["vwb"], "pre"), (I["stress"]["vwb"], "stress"), (I["nov12"]["vwb"], "nov12"),
            (I["pre"]["net"], "pre"), (I["stress"]["net"], "stress"), (I["nov12"]["net"], "nov12")]
    body = ["& \\multicolumn{3}{c}{Basis $b$ (bp)} & \\multicolumn{3}{c}{Net rich volume (\\%)} \\\\",
            "\\cmidrule(lr){2-4}\\cmidrule(lr){5-7}",
            "& Before 29 Oct. & 5--27 Nov. & 12 Nov. & Before 29 Oct. & 5--27 Nov. & 12 Nov. \\\\", "\\midrule"]
    for k, nm in (("ofi", "Order flow imbalance (\\%)"), ("Rm", "Share's fall, $R^{-}$ (\\%)"), ("Rp", "Share's rise, $R^{+}$ (\\%)"),
                  ("rng", "Share's high--low range (\\%)")):
        body.append(nm + " & " + " & ".join(c(z, k)[0] for z, _ in cols) + " \\\\")
        body.append(" & " + " & ".join(c(z, k)[1] for z, _ in cols) + " \\\\")
    body.append("$R^2$ & " + " & ".join(f"{z['r2']:.2f}" for z, _ in cols) + " \\\\")
    body.append("Intervals & " + " & ".join(f"{I[w]['n']:,}" for _, w in cols) + " \\\\")
    body.append("Day fixed effects & Yes & Yes & No & Yes & Yes & No \\\\")
    body.append("Corr.\\ of $b$ with order flow & " + " & ".join(f"{I[w]['corr_vwb_ofi']:.2f}" for _, w in cols[:3]) + " & & & \\\\")
    notes = ("One observation per 5-minute interval with at least one matched NVDAx trade, 04:00--20:00 ET. Basis: "
             "dollar-weighted mean $b$ of the interval's token trades. Net rich volume: token volume more than 100~bp above "
             "the share's same-minute high minus volume more than 100~bp below its low, in percent of the interval's token "
             "volume. Order flow imbalance: buyer- minus seller-initiated token volume in percent of token volume. $R^{-}$ "
             "and $R^{+}$: the share's fall and rise over the interval (close to close), both positive. All regressions also "
             "include the log of token dollar volume. Heteroskedasticity-robust standard errors in parentheses. $^{*}$, "
             "$^{**}$, $^{***}$: significance at 10\\%, 5\\% and 1\\%.")
    return wrap("tab:drivers", "What drove the premium? Five-minute intervals.", "lcccccc", "\n".join(body), notes, "\\scriptsize")


def figure2():
    BLUE, ORANGE, INK2, GRID, AXIS = "#2a78d6", "#eb6834", "#52514e", "#e1e0d9", "#c3c2b7"
    plt.rcParams.update({"font.family": ["Helvetica Neue", "Arial", "DejaVu Sans"], "font.size": 9, "axes.edgecolor": AXIS,
                         "axes.labelcolor": INK2, "xtick.color": INK2, "ytick.color": INK2, "axes.grid": True,
                         "grid.color": GRID, "grid.linewidth": 0.6, "axes.spines.top": False, "axes.spines.right": False,
                         "legend.frameon": False, "pdf.fonttype": 42})
    d = DAYS.copy()
    x = np.arange(len(d))
    fig, (a1, a2) = plt.subplots(2, 1, figsize=(6.8, 4.6), sharex=True, gridspec_kw={"height_ratios": [1, 1.3]})
    a1.bar(x, d.ret_pct, color=[ORANGE if v < 0 else BLUE for v in d.ret_pct], width=0.7)
    a1.axhline(0, color=AXIS, lw=0.8)
    a1.set_ylabel("NVDA return (%)")
    a2.bar(x, d.rich_pct, color=ORANGE, width=0.7, label="Token volume above the share's high")
    a2.bar(x, -d.cheap_pct, color=BLUE, width=0.7, label="Token volume below the share's low")
    a2.axhline(0, color=AXIS, lw=0.8)
    a2.set_ylabel("Share of token volume (%)\nmore than 100 bp outside")
    a2.legend(loc="upper right", fontsize=8)
    for i, dt in enumerate(d.date):
        if dt in EVENTS:
            for a in (a1, a2):
                a.axvline(i, color="#898781", lw=0.7, ls=(0, (3, 3)), zorder=0)
            a1.text(i, a1.get_ylim()[1], EVENTS[dt], fontsize=7, color=INK2, ha="center", va="bottom")
    a2.set_xticks(x)
    a2.set_xticklabels([pd.Timestamp(v).strftime("%d %b") for v in d.date], rotation=90, fontsize=7)
    fig.tight_layout()
    os.makedirs(f"{OUT}/figures", exist_ok=True)
    fig.savefig(f"{OUT}/figures/Figure_2.pdf", bbox_inches="tight")
    fig.savefig(f"{OUT}/figures/Figure_2.png", dpi=300, bbox_inches="tight")


def macros():
    m = {}
    n12 = DAYS.set_index("date").loc["2026-11-12"]
    m["RichNovTwelve"] = num(n12.rich_pct)
    m["MeanAbsNovTwelve"] = num(n12.mean_abs_b, 0)
    m["UsdNovTwelve"] = num(n12.usd_k / 1e3, 1)
    m["PreRich"] = num(E["pre_normal"]["rich_pct"], 1)
    m["PreCheap"] = num(E["pre_normal"]["cheap_pct"], 1)
    m["PreMeanAbs"] = num(E["pre_normal"]["mean_abs_b"], 0)
    m["PreUsd"] = num(E["pre_normal"]["usd_k"], 0)
    m["PreDays"] = str(E["pre_normal"]["days"])
    m["PreBuy"] = num(E["pre_normal"]["buy_pct"], 0)
    m["PreExtMeanAbs"] = num(E["pre_extreme"]["mean_abs_b"], 0)
    ep = DAYS[DAYS.date >= "2026-10-29"]
    m["EpCheapMax"] = num(ep.cheap_pct.max(), 1)
    m["EpRichDays"] = str(int((ep.rich_pct > 1).sum()))
    m["EpMoney"] = num(E["episode_costs"]["10"]["money_k"], 0)
    m["EpRichShare"] = num(100 * E["episode_costs"]["10"]["rich_share"], 0)
    m["EpRichShareHundred"] = num(100 * E["episode_costs"]["100"]["rich_share"], 0)
    m["EpNovTwelveShare"] = num(100 * E["episode_costs"]["10"]["nov12_share"], 0)
    m["EpMoneyHundred"] = num(E["episode_costs"]["100"]["money_k"], 0)
    m["AllMoney"] = num(E["all_sample_money_k"], 0)
    m["SellerProfitShare"] = num(100 * E["nov12_profit_seller_initiated_share"], 0)
    w = E["nov12_window"]
    m["WinBuyShare"] = num(100 * w["buy_share"], 0)
    m["WinMedianTrade"] = num(w["median_trade_usd"], 0)
    who = {(r["side"], r["size"]): r for r in E["nov12_who"]}
    m["BigSellN"] = str(who[("sell", ">10k")]["trades"])
    m["BigSellShare"] = num(100 * who[("sell", ">10k")]["usd_share"], 0)
    m["BigSellB"] = num(who[("sell", ">10k")]["med_b"], 0)
    m["SmallBuyB"] = num(who[("buy", "<1k")]["med_b"], 0)
    P = E["persist"]
    m["PersBeforeRichFive"] = num(100 * P["before_rich"]["ended_by"]["5"], 0)
    m["PersStressRichFive"] = num(100 * P["stress_rich"]["ended_by"]["5"], 0)
    m["RankUsdOrd"] = str(E["rank_nov12"]["rank_usd_ord100"])
    m["RankShareOrd"] = str(E["rank_nov12"]["rank_ord_share"])
    m["PanelStockDays"] = f"{E['rank_nov12']['stock_days']:,}"
    m["NovTwelveShareOfPanelOrd"] = num(100 * E["rank_nov12"]["share_of_panel_ord100_usd"], 1)
    I = E["intervals"]
    m["CorrPre"] = num(I["pre"]["corr_vwb_ofi"], 2)
    m["CorrNovTwelve"] = num(I["nov12"]["corr_vwb_ofi"], 2)
    m["OfiNovTwelve"] = num(I["nov12"]["vwb"]["ofi"]["b"], 2)
    m["OfiNovTwelveSE"] = num(I["nov12"]["vwb"]["ofi"]["se"], 2)
    m["OfiPre"] = num(I["pre"]["vwb"]["ofi"]["b"], 2)
    m["NetRmNovTwelve"] = num(I["nov12"]["net"]["Rm"]["b"], 0)
    m["NetRpNovTwelve"] = num(I["nov12"]["net"]["Rp"]["b"], 0)
    m["NetRmNovTwelveSE"] = num(I["nov12"]["net"]["Rm"]["se"], 0)
    m["NetRpNovTwelveSE"] = num(I["nov12"]["net"]["Rp"]["se"], 0)
    m["BRmNovTwelve"] = num(I["nov12"]["vwb"]["Rm"]["b"], 0)
    m["BRpNovTwelve"] = num(I["nov12"]["vwb"]["Rp"]["b"], 0)
    m["IntNovTwelve"] = str(I["nov12"]["n"])
    k12 = V["2026-11-12 08:30-11:00"]
    m["VenueKrakenAbove"] = num(k12["kraken"]["pct_min_above_high"], 0)
    m["VenueBybitAbove"] = num(k12["bybit"]["pct_min_above_high"], 0)
    m["VenueBybitUsd"] = num(k12["bybit"]["usd"] / 1e6, 1)
    m["VenueKrakenUsd"] = num(k12["kraken"]["usd"] / 1e6, 1)
    lines = ["% generated by scripts/nvda_tables.py -- do not edit by hand"] + [f"\\newcommand{{\\na{k}}}{{{v}}}" for k, v in m.items()]
    open(f"{OUT}/numbers_a.tex", "w").write("\n".join(lines) + "\n")


def main():
    os.makedirs(f"{OUT}/tables_a", exist_ok=True)
    for i, fn in ((3, table3), (4, table4), (5, table5), (6, table6)):
        open(f"{OUT}/tables_a/table{i}.tex", "w").write(fn())
    figure2()
    macros()
    print("wrote", OUT)


if __name__ == "__main__":
    main()
