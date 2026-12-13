#!/usr/bin/env python3
"""
Panel analysis: Kraken xStocks (token trades) vs. underlying shares (FirstRate 1-min bars).

For each of the 15 panel stocks:
  * dividend multiplier m(t) (xStocks reinvest dividends), validated on ex-date jumps
  * trade-level basis  b   = ln P_token - ln(m * S_close of last 1-min bar ended <= 60 s before)
  * out-of-range dev.  ORD = distance of P_token/m outside the stock's same-minute [low, high]
  * closed periods (weeknights, weekends split at Sunday 18:00 ET, holidays): stock gap vs token move
  * stock-days: extreme (top 5% of the stock's intraday high-low range; |close-to-close| >= 5% as an alternative) vs normal
  * AR(1) half-life of the 1-minute basis in regular hours

Outputs: output/panel/*.csv, output/panel/results.json, output/panel/tables/*.tex
Usage:   python3 -I scripts/panel_analysis.py [--withholding 0.15] [--tickers NVDA,AAPL]
"""
import argparse
import json
import os
import zipfile

import numpy as np
import pandas as pd
import statsmodels.api as sm

ET = "America/New_York"
PANEL = ["MSTR", "NVDA", "CRCL", "SPCX", "HOOD", "COIN", "TSLA", "SNDK", "GOOGL", "SKHY",
         "AAPL", "INTC", "AMD", "META", "AMZN"]
SESSIONS = ["pre", "regular", "post"]
OUT = "output/panel"
BP = 1e4


# ----------------------------------------------------------------------------- helpers
def classify(ts):
    dow = ts.dt.dayofweek
    mins = ts.dt.hour * 60 + ts.dt.minute
    return pd.Series(np.select(
        [dow == 5, (dow == 6) & (mins < 1200), (dow == 4) & (mins >= 1200),
         (dow <= 4) & (mins >= 570) & (mins < 960),
         (dow <= 4) & (mins >= 240) & (mins < 570),
         (dow <= 4) & (mins >= 960) & (mins < 1200)],
        ["weekend", "weekend", "weekend", "regular", "pre", "post"], default="overnight"), index=ts.index)


def at(day, hh, mm=0):
    return pd.Timestamp(year=day.year, month=day.month, day=day.day, hour=hh, minute=mm).tz_localize(ET)


def load_stock(t):
    s = pd.read_parquet(f"data/firstrate/panel_1min/{t}_1min_UNADJUSTED_since2025-06-01.parquet",
                        columns=["datetime_et", "open", "high", "low", "close", "volume"])
    s = s.rename(columns={"datetime_et": "start"}).sort_values("start").reset_index(drop=True)
    s["end"] = s.start + pd.Timedelta(minutes=1)
    s["date"] = s.start.dt.date
    s["mins"] = s.start.dt.hour * 60 + s.start.dt.minute
    s["session"] = classify(s.start)
    return s


def load_token(t):
    k = pd.read_parquet(f"data/kraken/trades/{t}xUSD.parquet",
                        columns=["trade_id", "datetime_utc", "price", "volume", "side"])
    k["t"] = k.datetime_utc.dt.tz_convert(ET)
    k = k.drop(columns="datetime_utc").sort_values(["t", "trade_id"]).reset_index(drop=True)
    k["usd"] = k.price * k.volume
    return k


def _meta_zip(kind, t):
    """FirstRate dividend or split records of ticker t: stock file first, then the ETF file (if downloaded)."""
    for typ in ("stock", "etf"):
        path = f"data/firstrate/meta/{typ}_{kind}.zip"
        if not os.path.exists(path):
            continue
        with zipfile.ZipFile(path) as z:
            names = {os.path.basename(n).split("_")[0].replace(".txt", "").upper(): n for n in z.namelist()}
            if t in names:
                return z.read(names[t]).decode().replace("\r", "").strip().splitlines()
    return []


def load_divs(t):
    out = []
    for ln in _meta_zip("dividends", t):
        d, a = ln.split(",")[:2]
        out.append((pd.Timestamp(d).date(), float(a)))
    return sorted(out)


def load_splits(t):
    out = []
    for ln in _meta_zip("splits", t):
        d, ratio = ln.split(",")[:2]
        out.append((pd.Timestamp(d).date(), float(ratio)))
    return sorted(out)


class Step:
    """Right-continuous step function of time: value cum[i] after the i-th change time."""

    def __init__(self, times, factors):
        self.times = pd.DatetimeIndex(times) if times else pd.DatetimeIndex([], tz=ET)
        self.cum = np.cumprod(np.r_[1.0, factors])

    def __call__(self, ts):
        idx = np.searchsorted(self.times.asi8, pd.DatetimeIndex(ts).asi8, side="right")
        return self.cum[idx]


class Multiplier:
    """Shares per token = dividend multiplier (reinvested dividends) x split factor (token not split).

    Both step at 04:00 ET on the ex-/split date after the token launch."""

    def __init__(self, divs, splits, stock, launch, end, w):
        self.events, dt, df, st, sf = [], [], [], [], []
        reg = stock[stock.session == "regular"]
        for d, amt in divs:
            if not (launch < d <= end):
                continue
            prev = reg[reg.date < d]
            if prev.empty:
                continue
            p = float(prev.close.iloc[-1])
            dt.append(at(d, 4)); df.append(1 + (1 - w) * amt / p)
            self.events.append({"ex_date": d, "div": amt, "price": p, "gross_bp": BP * amt / p})
        self.splits = [(d, r) for d, r in splits if launch < d <= end]
        for d, r in self.splits:
            st.append(at(d, 4)); sf.append(r)
        self.div, self.q = Step(dt, df), Step(st, sf)
        self.cum = self.div.cum  # dividend part, for reporting

    def __call__(self, ts):
        return self.div(ts) * self.q(ts)


def load_issuer(t):
    """Issuer-published multiplier history (xStocks API, data/xstocks/multipliers/<T>x.json)."""
    p = f"data/xstocks/multipliers/{t}x.json"
    if not os.path.exists(p):
        return None
    nodes = json.load(open(p))["nodes"]
    return sorted(nodes, key=lambda n: n["activationDateTime"])


class IssuerMultiplier(Multiplier):
    """Shares per token from the issuer's multiplier history.

    Step sizes are the issuer's (multiplier / previousMultiplier). timing='ex' places each dividend step on the
    matching ex-date (04:00 ET), when holders become entitled to the reinvested dividend; timing='activation'
    uses the issuer's on-chain activation time (in 2025 often the payment date, weeks after the ex-date)."""

    def __init__(self, nodes, divs, splits, stock, timing="ex"):
        self.events, dt, df, st, sf = [], [], [], [], []
        reg = stock[stock.session == "regular"]
        for n in nodes:
            act = pd.Timestamp(n["activationDateTime"]).tz_convert(ET)
            factor = n["multiplier"] / n["previousMultiplier"]
            if n["reason"] != "Dividend":   # Split, ReverseSplit, Administrative (e.g. spin-off): not a dividend
                sd = [d for d, _ in splits if abs((pd.Timestamp(d) - pd.Timestamp(act.date())).days) <= 3]
                st.append(at(sd[0], 4) if (sd and timing == "ex") else act); sf.append(factor)
                continue
            cand = [(d, a) for d, a in divs if pd.Timestamp(act.date()) - pd.Timedelta(days=45) <= pd.Timestamp(d)
                    <= pd.Timestamp(act.date()) + pd.Timedelta(days=4)]
            if cand:
                d, amt = max(cand)
                prev = reg[reg.date < d]
                p = float(prev.close.iloc[-1]) if len(prev) else np.nan
                dt.append(min(at(d, 4), act) if timing == "ex" else act); df.append(factor)
                self.events.append({"ex_date": d, "div": amt, "price": p, "gross_bp": BP * amt / p,
                                    "issuer_step_bp": BP * (factor - 1), "activation": str(act),
                                    "implied_net_ratio": (factor - 1) / (amt / p)})
            else:
                dt.append(act); df.append(factor)
        self.splits = [(str(s_), f_) for s_, f_ in zip(st, sf)]
        order = np.argsort(pd.DatetimeIndex(dt).asi8) if dt else []
        self.div = Step([dt[i] for i in order], [df[i] for i in order])
        self.q = Step(st, sf)
        self.cum = self.div.cum


def token_price_before(times_i8, prices, cutoff, k=5):
    """Median of the last k token trades strictly before cutoff (robust to single off prints)."""
    i = np.searchsorted(times_i8, cutoff.value, side="left")
    if i == 0:
        return np.nan, -1
    return float(np.median(prices[max(0, i - k):i])), i


def ols_cluster(y, X, groups, names):
    X = sm.add_constant(np.column_stack(X))
    res = sm.OLS(np.asarray(y), X).fit(cov_type="cluster", cov_kwds={"groups": pd.factorize(groups)[0]})
    out = {"n": int(res.nobs), "r2": float(res.rsquared), "clusters": int(len(set(groups)))}
    for nm, b, se, p in zip(["const"] + names, res.params, res.bse, res.pvalues):
        out[nm] = {"b": float(b), "se": float(se), "p": float(p)}
    return out


def wpc(contrib, gap):
    """Weighted price contribution: sum |g| * (c/g) / sum |g| = sum sign(g) c / sum |g|."""
    return float(np.sum(np.sign(gap) * contrib) / np.sum(np.abs(gap)))


# ------------------------------------------------------------------------ per stock
def analyse(t, w, source="issuer", timing="ex"):
    s, k = load_stock(t), load_token(t)
    launch = k.t.iloc[0].date()
    end_day = s.date.max()
    nodes = load_issuer(t) if source == "issuer" else None
    if nodes is not None:
        mult = IssuerMultiplier(nodes, load_divs(t), load_splits(t), s, timing)
    else:
        mult = Multiplier(load_divs(t), load_splits(t), s, launch, end_day, w)
    k["m"] = mult(k.t)
    k["q"] = mult.q(k.t)
    k["session"] = classify(k.t)
    if mult.splits:
        print(f"  {t}: split(s) after token launch {mult.splits} -> applied to the token's share entitlement", flush=True)

    # --- (1) trade-level basis vs. last completed bar (<= 60 s) and same-minute range
    bars_end = s[["end", "close"]].rename(columns={"end": "bar_end", "close": "S"})
    m = pd.merge_asof(k, bars_end, left_on="t", right_on="bar_end", direction="backward",
                      tolerance=pd.Timedelta("60s"))
    bars_start = s[["start", "high", "low"]].rename(columns={"start": "bar_start"})
    m = pd.merge_asof(m, bars_start, left_on="t", right_on="bar_start", direction="backward",
                      tolerance=pd.Timedelta("59.999s"))
    m = m[m.session.isin(SESSIONS)].dropna(subset=["S"]).copy()
    m["b_raw"] = BP * np.log(m.price / (m.q * m.S))      # without the dividend multiplier, split-consistent
    m["b"] = BP * np.log(m.price / (m.m * m.S))
    adj = m.price / m.m
    m["ord"] = np.where(m.high.isna(), np.nan,
                        BP * np.where(adj > m.high, np.log(adj / m.high),
                                      np.where(adj < m.low, np.log(m.low / adj), 0.0)))
    m["date"] = m.t.dt.date

    # 1-minute stock return benchmark (consecutive minutes only)
    s["r1"] = BP * np.log(s.close).diff()
    s.loc[s.start.diff() != pd.Timedelta("1min"), "r1"] = np.nan

    rows = []
    for sess in SESSIONS:
        x = m[m.session == sess]
        if x.empty:
            continue
        ab, o = x.b.abs(), x.ord
        rows.append({"ticker": t, "session": sess, "n_trades": len(x), "usd_vol": x.usd.sum(),
                     "med_b_raw": x.b_raw.median(), "med_b": x.b.median(), "mean_abs_b": ab.mean(),
                     "p95_abs_b": ab.quantile(.95), "mean_abs_r1_stock": s.loc[s.session == sess, "r1"].abs().mean(),
                     "share_trades_ord_gt0": (o > 0).mean(), "vol_share_ord50": x.usd[o > 50].sum() / x.usd.sum(),
                     "vol_share_ord100": x.usd[o > 100].sum() / x.usd.sum(),
                     "vol_share_ord200": x.usd[o > 200].sum() / x.usd.sum(),
                     "usd_ord100": x.usd[o > 100].sum(), "usd_ord200": x.usd[o > 200].sum()})
    basis = pd.DataFrame(rows)

    # --- (2) ex-dividend jumps of the unadjusted basis (regular hours, 5 trading days each side)
    jumps = []
    reg = m[m.session == "regular"]
    days = sorted(reg.date.unique())
    for ev in mult.events:
        before = [d for d in days if d < ev["ex_date"]][-5:]
        after = [d for d in days if d >= ev["ex_date"]][:5]
        if len(before) < 3 or len(after) < 3:
            continue
        b0 = reg[reg.date.isin(before)].b_raw.median()
        b1 = reg[reg.date.isin(after)].b_raw.median()
        a0 = reg[reg.date.isin(before)].b.median()
        a1 = reg[reg.date.isin(after)].b.median()
        jumps.append({"ticker": t, **ev, "jump_raw_bp": b1 - b0, "jump_adj_bp": a1 - a0})

    # --- (3) stock-days: close-to-close return and intraday high-low range (04:00-20:00)
    regbars = s[s.session == "regular"]
    close = regbars.groupby("date").close.last()
    qclose = pd.Series(mult.q([at(d, 16) for d in close.index]), index=close.index)
    ret = np.log(close * qclose).diff() * BP          # split-adjusted close-to-close return
    ext_day = s[(s.mins >= 240) & (s.mins < 1200)].groupby("date")
    rng = BP * np.log(ext_day.high.max() / ext_day.low.min())
    g = m.groupby("date")
    daily = pd.DataFrame({
        "ticker": t, "ret_bp": ret, "range_bp": rng, "n": g.size(), "usd": g.usd.sum(),
        "mean_abs_b": g.b.apply(lambda v: v.abs().mean()),
        "usd_ord100": m[m.ord > 100].groupby("date").usd.sum(),
        "usd_ord200": m[m.ord > 200].groupby("date").usd.sum(),
        # ORD > 100 bp split by direction and aggressor
        "usd_rich100": m[(m.ord > 100) & (m.price / m.m > m.high)].groupby("date").usd.sum(),           # token above the share's high
        "usd_buy100": m[(m.ord > 100) & (m.side == "b")].groupby("date").usd.sum(),                      # buyer-initiated
        "usd_sell_rich100": m[(m.ord > 100) & (m.price / m.m > m.high) & (m.side == "s")].groupby("date").usd.sum(),  # bid rich
        "mean_abs_r1_stock": s.groupby("date").r1.apply(lambda v: v.abs().mean()),
    }).dropna(subset=["ret_bp", "n"])
    cols0 = ["usd_ord100", "usd_ord200", "usd_rich100", "usd_buy100", "usd_sell_rich100"]
    daily[cols0] = daily[cols0].fillna(0)
    daily = daily[daily.index >= launch]
    # extreme = top 5% of the stock's own intraday range distribution over the token sample
    daily["extreme"] = daily.range_bp >= daily.range_bp.quantile(0.95)
    daily["extreme_cc"] = daily.ret_bp.abs() >= 500

    # --- (4) closed periods
    ti8, tp = k.t.values.astype("datetime64[ns]").astype("int64"), k.price.values
    ext = s[(s.mins >= 240) & (s.mins < 1200)]
    last_bar = ext.groupby("date").tail(1).set_index("date")
    first_bar = ext.groupby("date").head(1).set_index("date")
    trade_days = sorted(set(regbars.date.unique()))
    cps = []
    for d, d2 in zip(trade_days[:-1], trade_days[1:]):
        if d < launch:
            continue
        lb, fb = last_bar.loc[d], first_bar.loc[d2]
        t0, t1 = lb.end, fb.start
        T0, i0 = token_price_before(ti8, tp, t0)
        T1, i1 = token_price_before(ti8, tp, t1)
        if not (T0 == T0 and T1 == T1):
            continue
        dm = float(np.log(mult.div([t1])[0] / mult.div([t0])[0]))     # dividend-multiplier change
        dq = float(np.log(mult.q([t1])[0] / mult.q([t0])[0]))         # split (token keeps its entitlement)
        gap = float(np.log(fb.open / lb.close)) + dq
        span = (d2 - d).days
        kind = "weeknight" if span == 1 else ("weekend" if (pd.Timestamp(d).dayofweek == 4 and span == 3) else "holiday")
        row = {"ticker": t, "from": d, "to": d2, "kind": kind, "gap": gap,
               "r_tok": float(np.log(T1 / T0)) - dm, "n_tok": int(i1 - i0), "basis_close_bp": BP * (np.log(T0 / lb.close) - np.log(mult([t0])[0]))}
        if kind == "weekend":
            s18 = at(d2 - pd.Timedelta(days=1), 18)
            Ts, isun = token_price_before(ti8, tp, s18)
            # independent Sunday price: first five trades at/after 18:00 (before the Monday cut-off)
            j = np.searchsorted(ti8, s18.value, side="left")
            Ta = float(np.median(tp[j:j + 5])) if (j + 5 <= len(tp) and ti8[j + 4] < t1.value) else np.nan
            # placebo split: Saturday 12:00 ET, when no market reopens
            sat12 = at(d + pd.Timedelta(days=1), 12)
            Tp, isat = token_price_before(ti8, tp, sat12)
            row.update({"r_w": float(np.log(Ts / T0)), "r_s": float(np.log(T1 / Ts)) - dm,
                        "r_s_indep": (float(np.log(T1 / Ta)) - dm) if Ta == Ta else np.nan,
                        "r_a": float(np.log(Tp / T0)), "r_b": float(np.log(Ts / Tp)),
                        "n_w": int(isun - i0), "n_s": int(i1 - isun), "n_a": int(isat - i0), "n_b": int(isun - isat)})
        cps.append(row)
    cp = pd.DataFrame(cps)

    # --- (5) AR(1) half-life of 1-minute basis, regular hours (token last trade in minute vs same-minute close)
    reg_k = k[k.session == "regular"].copy()
    reg_k["minute"] = reg_k.t.dt.floor("1min")
    last_in_min = reg_k.groupby("minute").agg(P=("price", "last"), mm=("m", "last"))
    sc = s.set_index("start").close
    jj = last_in_min.join(sc, how="inner")
    jj["b"] = BP * np.log(jj.P / (jj.mm * jj.close))
    jj = jj[jj.b.abs() < 2000]
    lag = jj.b.shift(1)
    ok = (jj.index.to_series().diff() == pd.Timedelta("1min")).values
    y, x = jj.b.values[ok], lag.values[ok]
    phi1 = float(np.polyfit(x, y, 1)[0]) if len(y) > 50 else np.nan        # 1-min OLS: biased down by noise
    # noise-robust persistence: AR(1) of the day-demeaned basis averaged over 5-minute intervals
    bd = jj.b - jj.groupby(jj.index.date).b.transform("mean")
    b5 = bd.resample("5min").mean().dropna()
    ok5 = (b5.index.to_series().diff() == pd.Timedelta("5min")).values
    y5, x5 = b5.values[ok5], b5.shift(1).values[ok5]
    phi = float(np.sum(y5 * x5) / np.sum(x5 ** 2)) if len(y5) > 50 else np.nan
    hl = float(-np.log(2) / np.log(phi) * 5) if 0 < phi < 1 else np.nan     # in minutes
    # lead-lag of 1-minute returns in regular hours (minutes in which both token and share traded)
    rt = np.log(jj.P).diff().where(ok)
    rs = np.log(jj.close).diff().where(ok)
    okk = ok & np.r_[False, ok[:-1]]
    ll = pd.DataFrame({"rt": rt, "rs": rs, "rt1": rt.shift(1), "rs1": rs.shift(1)})[okk].dropna()
    leadlag = {"corr0": float(ll.rt.corr(ll.rs)), "stock_leads": float(ll.rt.corr(ll.rs1)),
               "token_leads": float(ll.rs.corr(ll.rt1)), "n": int(len(ll))}

    # --- session shares of token volume (all trades, incl. overnight/weekend)
    shares = k.groupby("session").usd.sum() / k.usd.sum()

    # --- multiplier check: unadjusted regular-hours basis after the last ex-date vs. predicted m - 1
    last_ex = mult.events[-1]["ex_date"] if mult.events else None
    late = reg[reg.date >= last_ex] if last_ex else reg[reg.date >= (end_day - pd.Timedelta(days=60))]
    info_late = {"late_from": str(last_ex) if last_ex else str(end_day - pd.Timedelta(days=60)),
                 "late_med_b_raw": float(late.b_raw.median()) if len(late) else np.nan,
                 "late_n": int(len(late))}

    info = {"ticker": t, "launch": str(launch), "n_trades": len(k), "usd_vol": float(k.usd.sum()),
            **info_late,
            "multiplier_end_bp": float(BP * (mult.cum[-1] - 1)), "n_exdiv": len(mult.events),
            "multiplier_source": "issuer" if isinstance(mult, IssuerMultiplier) else f"constructed_w{w}",
            "implied_net_ratio": float(np.nanmean([e["implied_net_ratio"] for e in mult.events]))
            if mult.events and "implied_net_ratio" in mult.events[0] else np.nan,
            "phi": phi, "half_life_min": hl, "phi_1min_ols": phi1, "n_minutes_ar": int(len(y5)),
            "ll_corr0": leadlag["corr0"], "ll_stock_leads": leadlag["stock_leads"], "ll_token_leads": leadlag["token_leads"],
            "ll_n": leadlag["n"],
            **{f"share_{sname}": float(shares.get(sname, 0.0)) for sname in ["regular", "pre", "post", "overnight", "weekend"]}}
    return info, basis, pd.DataFrame(jumps), daily.reset_index(names="date"), cp, m


# ----------------------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--withholding", type=float, default=0.30)
    ap.add_argument("--tickers", default=",".join(PANEL))
    ap.add_argument("--out", default=OUT)
    ap.add_argument("--multiplier", choices=["issuer", "constructed"], default="issuer")
    ap.add_argument("--timing", choices=["ex", "activation"], default="ex")
    ap.add_argument("--save-trades", action="store_true",
                    help="also write the matched token trades of each stock to <out>/trades/<T>.parquet")
    a = ap.parse_args()
    os.makedirs(os.path.join(a.out, "tables"), exist_ok=True)
    infos, basis, jumps, daily, cps, nvda_trades = [], [], [], [], [], None
    for t in a.tickers.split(","):
        info, b, j, d, c, m = analyse(t, a.withholding, a.multiplier, a.timing)
        print(f"{t}: {info['n_trades']:,} token trades, {len(m):,} matched, mult {info['multiplier_end_bp']:.1f} bp, "
              f"closed periods {len(c)}, half-life {info['half_life_min']:.2f} min", flush=True)
        infos.append(info); basis.append(b); jumps.append(j); daily.append(d); cps.append(c)
        if a.save_trades:
            os.makedirs(os.path.join(a.out, "trades"), exist_ok=True)
            m[["t", "price", "volume", "usd", "side", "session", "date", "m", "S", "high", "low", "b", "ord"]].assign(
                date=lambda x: x.date.astype(str)).to_parquet(os.path.join(a.out, "trades", f"{t}.parquet"), index=False)
        if t == "NVDA":
            nvda_trades = m
    info = pd.DataFrame(infos)
    basis = pd.concat(basis, ignore_index=True)
    jumps = pd.concat(jumps, ignore_index=True)
    daily = pd.concat(daily, ignore_index=True)
    cp = pd.concat(cps, ignore_index=True)
    for name, df in [("stock_info", info), ("basis_by_stock_session", basis), ("exdiv_jumps", jumps),
                     ("daily", daily), ("closed_periods", cp)]:
        df.to_csv(os.path.join(a.out, f"{name}.csv"), index=False)

    R = {"withholding": a.withholding}
    # ex-dividend validation: jump_raw = slope * gross (no constant)
    if len(jumps) >= 3:
        res = sm.OLS(jumps.jump_raw_bp.values, jumps.gross_bp.values).fit()
        R["exdiv"] = {"n": len(jumps), "slope": float(res.params[0]), "se": float(res.bse[0]),
                      "mean_jump_raw": float(jumps.jump_raw_bp.mean()), "mean_jump_adj": float(jumps.jump_adj_bp.mean()),
                      "mean_gross": float(jumps.gross_bp.mean())}

    # closed-period regressions (log returns in %)
    cp_ = cp.copy()
    for c in ["gap", "r_tok", "r_w", "r_s", "r_s_indep", "r_a", "r_b"]:
        if c in cp_:
            cp_[c] = 100 * cp_[c]
    cp_ = cp_[(cp_.gap.abs() < 50) & (cp_.r_tok.abs() < 50)]
    wn = cp_[cp_.kind == "weeknight"]
    # weekends: only stock-weekends in which the token traded at all (others are in post-only mode)
    wk = cp_[(cp_.kind == "weekend") & (cp_.n_w >= 1)].dropna(subset=["r_w", "r_s"])
    R["weeknight"] = ols_cluster(wn.gap, [wn.r_tok], wn["to"].astype(str), ["r_tok"])
    R["weekend_total"] = ols_cluster(wk.gap, [wk.r_tok], wk["to"].astype(str), ["r_tok"])
    R["weekend_split"] = ols_cluster(wk.gap, [wk.r_w, wk.r_s], wk["to"].astype(str), ["r_w", "r_s"])
    R["reversal"] = ols_cluster(wk.r_s, [wk.r_w], wk["to"].astype(str), ["r_w"])
    act = wk[wk.n_w >= 5]
    R["weekend_split_active"] = ols_cluster(act.gap, [act.r_w, act.r_s], act["to"].astype(str), ["r_w", "r_s"])
    R["reversal_active"] = ols_cluster(act.r_s, [act.r_w], act["to"].astype(str), ["r_w"])
    big = act[act.gap.abs() >= 2]
    wna = wn[wn.n_tok >= 5]
    R["weeknight_active"] = ols_cluster(wna.gap, [wna.r_tok], wna["to"].astype(str), ["r_tok"])
    R["weekend_total_active"] = ols_cluster(act.gap, [act.r_tok], act["to"].astype(str), ["r_tok"])
    R["wpc"] = {"weeknight_token": wpc(wn.r_tok, wn.gap), "weeknight_token_active": wpc(wna.r_tok, wna.gap),
                "n_weeknight_active": len(wna), "weekend_token_total": wpc(wk.r_tok, wk.gap),
                "weekend_pure": wpc(wk.r_w, wk.gap), "weekend_pure_active": wpc(act.r_w, act.gap),
                "weekend_pure_bigGap": wpc(big.r_w, big.gap) if len(big) else None,
                "n_weeknight": len(wn), "n_weekend": len(wk), "n_weekend_active": len(act), "n_bigGap": len(big)}
    R["closed_counts"] = cp.kind.value_counts().to_dict()
    # reversal tests robust to the shared Sunday-18:00 price (bid-ask bounce creates a mechanical negative slope)
    ind = act.dropna(subset=["r_s_indep"])
    R["reversal_indep_active"] = ols_cluster(ind.r_s_indep, [ind.r_w], ind["to"].astype(str), ["r_w"])
    pl = wk[(wk.n_a >= 5) & (wk.n_b >= 5)]
    R["reversal_placebo"] = ols_cluster(pl.r_b, [pl.r_a], pl["to"].astype(str), ["r_w"])

    # cluster-bootstrap (by date) 95% intervals for the weighted price contributions
    def boot(df, xcol, B=2000, seed=7):
        rng_ = np.random.default_rng(seed)
        groups = {k: v for k, v in df.groupby(df["to"].astype(str))}
        keys = list(groups)
        draws = []
        for _ in range(B):
            smp = pd.concat([groups[k] for k in rng_.choice(keys, len(keys), replace=True)])
            draws.append(wpc(smp[xcol], smp.gap))
        return [float(np.percentile(draws, 2.5)), float(np.percentile(draws, 97.5))]
    R["wpc_ci"] = {"weeknight_token_active": boot(wna, "r_tok"), "weekend_pure_active": boot(act, "r_w"),
                   "weekend_token_total_active": boot(act, "r_tok")}
    R["wpc"]["weekend_token_total_active"] = wpc(act.r_tok, act.gap)

    # extreme vs normal stock-days
    dd = daily.copy()
    dd["share_ord100"] = dd.usd_ord100 / dd.usd
    R["extreme"] = {}
    for col in ["extreme", "extreme_cc"]:
        for flag, x in dd.groupby(col):
            R["extreme"][f"{col}_{'yes' if flag else 'no'}"] = {
                "stock_days": len(x), "mean_abs_b": float(np.average(x.mean_abs_b, weights=x.n)),
                "mean_abs_r1_stock": float(x.mean_abs_r1_stock.mean()), "mean_range_bp": float(x.range_bp.mean()),
                "usd_ord100_share": float(x.usd_ord100.sum() / x.usd.sum()),
                "usd_ord200_share": float(x.usd_ord200.sum() / x.usd.sum()),
                "rich_share_of_ord100": float(x.usd_rich100.sum() / max(x.usd_ord100.sum(), 1e-9)),
                "buyer_share_of_ord100": float(x.usd_buy100.sum() / max(x.usd_ord100.sum(), 1e-9)),
                "sell_rich_share_of_ord100": float(x.usd_sell_rich100.sum() / max(x.usd_ord100.sum(), 1e-9)),
                "usd_total": float(x.usd.sum()), "usd_ord100": float(x.usd_ord100.sum())}
    dd["q"] = dd.groupby("ticker").range_bp.transform(lambda v: pd.qcut(v, 5, labels=False, duplicates="drop") + 1)
    R["by_range_quintile"] = {int(q): {
        "range_mean_bp": float(x.range_bp.mean()), "mean_abs_b": float(np.average(x.mean_abs_b, weights=x.n)),
        "usd_ord100_share": float(x.usd_ord100.sum() / x.usd.sum()),
        "usd_ord200_share": float(x.usd_ord200.sum() / x.usd.sum()), "stock_days": len(x)}
        for q, x in dd.groupby("q")}
    # stock-day regressions, clustered by date
    dd2 = dd[dd.usd > 0].copy()
    dd2["lrange"] = np.log(dd2.range_bp)
    R["extreme_reg"] = ols_cluster(100 * dd2.share_ord100, [dd2.extreme.astype(float)], dd2.date.astype(str), ["extreme"])
    dd3 = dd2.dropna(subset=["mean_abs_r1_stock"])     # thinly traded shares: days without consecutive minutes
    R["extreme_reg_b"] = ols_cluster(dd3.mean_abs_b, [dd3.extreme.astype(float), dd3.mean_abs_r1_stock],
                                     dd3.date.astype(str), ["extreme", "abs_r1"])
    R["range_reg"] = ols_cluster(100 * dd2.share_ord100, [dd2.lrange], dd2.date.astype(str), ["log_range"])
    # direction of ORD > 100 bp volume: token above the share's high ("rich") vs. below its low ("cheap"),
    # on extreme days split by the sign of the share's close-to-close return
    dd2["rich100_pct"] = 100 * dd2.usd_rich100 / dd2.usd
    dd2["cheap100_pct"] = 100 * (dd2.usd_ord100 - dd2.usd_rich100) / dd2.usd
    dd2["ext_dn"] = (dd2.extreme & (dd2.ret_bp < 0)).astype(float)
    dd2["ext_up"] = (dd2.extreme & (dd2.ret_bp >= 0)).astype(float)
    R["extreme_dir_reg"] = {y: ols_cluster(dd2[y], [dd2.ext_dn, dd2.ext_up], dd2.date.astype(str), ["ext_dn", "ext_up"])
                            for y in ["rich100_pct", "cheap100_pct"]}
    R["extreme_dir"] = {}
    for nm, sel in [("normal", (dd2.ext_dn == 0) & (dd2.ext_up == 0)), ("ext_dn", dd2.ext_dn == 1), ("ext_up", dd2.ext_up == 1)]:
        z = dd2[sel]
        R["extreme_dir"][nm] = {"stock_days": int(len(z)), "rich_pct": float(100 * z.usd_rich100.sum() / z.usd.sum()),
                                "cheap_pct": float(100 * (z.usd_ord100.sum() - z.usd_rich100.sum()) / z.usd.sum())}
    # stacked rich/cheap regression, date clusters: H0 rise of rich volume on down days = rise of cheap volume on up days
    stk = pd.concat([dd2.assign(y=dd2.rich100_pct, rich=1.0), dd2.assign(y=dd2.cheap100_pct, rich=0.0)], ignore_index=True)
    Xs = np.column_stack([np.ones(len(stk)), stk.rich, stk.ext_dn, stk.ext_up, stk.ext_dn * stk.rich, stk.ext_up * stk.rich])
    rs = sm.OLS(stk.y.values, Xs).fit(cov_type="cluster", cov_kwds={"groups": pd.factorize(stk.date.astype(str))[0]})
    tt = rs.t_test(np.array([[0, 0, 1, -1, 1, 0]]))
    R["extreme_dir_test"] = {"diff": float(np.squeeze(tt.effect)), "se": float(np.squeeze(tt.sd)), "p": float(np.squeeze(tt.pvalue))}
    # concentration of arbitrage-sized volume
    tot100 = dd.usd_ord100.sum()
    top = dd.sort_values("usd_ord100", ascending=False).head(10)
    R["ord100_concentration"] = {"total_usd": float(tot100), "top10_share": float(top.usd_ord100.sum() / tot100),
                                 "top10": [{"ticker": r.ticker, "date": str(r.date), "usd": float(r.usd_ord100),
                                            "ret_bp": float(r.ret_bp)} for r in top.itertuples()]}
    # NVDA windows (resignation 12 Nov, reinstatement 23 Nov): basis, out-of-range volume and buyers' overpayment
    if nvda_trades is not None:
        n = nvda_trades

        def win_stats(a, b):
            w = n[(n.t >= pd.Timestamp(a, tz=ET)) & (n.t < pd.Timestamp(b, tz=ET))]
            o = w.dropna(subset=["high"])
            adj_o = o.price / o.m
            rich = adj_o > o.high
            return {"trades": len(w), "usd": float(w.usd.sum()), "med_b": float(w.b.median()),
                    "vw_b": float(np.average(w.b, weights=w.usd)) if len(w) else None,
                    "med_b_buys": float(w[w.side == "b"].b.median()), "med_b_sells": float(w[w.side == "s"].b.median()),
                    "share_below_low": float((adj_o < o.low).mean()), "share_above_high": float(rich.mean()),
                    "vol_share_ord100": float(o.usd[o.ord > 100].sum() / o.usd.sum()),
                    "vol_share_rich100": float(o.usd[(o.ord > 100) & rich].sum() / o.usd.sum()),
                    "vol_share_cheap100": float(o.usd[(o.ord > 100) & ~rich].sum() / o.usd.sum()),
                    # what token buyers paid above fair value m*S (all trades: the buyer pays P - m*S per token)
                    "overpay_fair_usd": float((w.usd * (1 - np.exp(-w.b / BP))).sum()),
                    # conservative: only the part above the share's highest price in the same minute
                    "overpay_high_usd": float((o.usd[rich] * (1 - o.high[rich] / adj_o[rich])).sum())}

    # NVDA Nov 12 morning
    if nvda_trades is not None:
        n = nvda_trades
        win = n[(n.t >= pd.Timestamp("2026-11-12 08:30", tz=ET)) & (n.t < pd.Timestamp("2026-11-12 11:00", tz=ET))]
        R["nvda_nov12"] = {"trades": len(win), "usd": float(win.usd.sum()), "med_b": float(win.b.median()),
                           "vw_b": float(np.average(win.b, weights=win.usd)), "max15_b": None,
                           "usd_ord100": float(win.usd[win.ord > 100].sum()),
                           "share_of_nvda_ord100_all": float(win.usd[win.ord > 100].sum() / n.usd[n.ord > 100].sum()),
                           "buyer_share": float((win.side == "b").mean())}
        sells, buys = win[win.side == "s"], win[win.side == "b"]
        R["nvda_nov12"].update({
            "med_b_buys": float(buys.b.median()), "med_b_sells": float(sells.b.median()),
            "usd_sells": float(sells.usd.sum()), "sells_above_high_share": float((sells.price / sells.m > sells.high).mean()),
            # an arbitrageur selling the token at its bid and buying the share: gross margin of seller-initiated trades
            "usd_sells_b100": float(sells.usd[sells.b > 100].sum())})
        R["nvda_nov12"]["window"] = win_stats("2026-11-12 08:30", "2026-11-12 11:00")
        R["nvda_nov12"]["regular"] = win_stats("2026-11-12 09:30", "2026-11-12 16:00")
    # NVDA reinstatement: announced Mon 23 Nov 2026 before the open; the share jumps in the 08:55 ET minute
    if nvda_trades is not None:
        R["nvda_nov23"] = {"morning": win_stats("2026-11-23 08:30", "2026-11-23 11:00"),   # same window as 12 Nov
                           "regular": win_stats("2026-11-23 09:30", "2026-11-23 16:00"),
                           "pre_after_jump": win_stats("2026-11-23 08:55", "2026-11-23 09:30"),
                           "post": win_stats("2026-11-23 16:00", "2026-11-23 20:00"),
                           "nov24_regular": win_stats("2026-11-24 09:30", "2026-11-24 16:00")}
        # the jump minute: share 08:54 close -> 08:55 close; token last trade before 08:55 -> last trade in 08:55
        sN, kN = load_stock("NVDA"), load_token("NVDA")
        j0, j1 = pd.Timestamp("2026-11-23 08:54", tz=ET), pd.Timestamp("2026-11-23 08:55", tz=ET)
        s0, s1 = sN.loc[sN.start == j0, "close"], sN.loc[sN.start == j1, "close"]
        k0 = kN[kN.t < j1].price.iloc[-1]
        k1 = kN[(kN.t >= j1) & (kN.t < j1 + pd.Timedelta("1min"))].price
        if len(s0) and len(s1) and len(k1):
            R["nvda_nov23"]["jump"] = {"share_ret": float(s1.iloc[0] / s0.iloc[0] - 1), "token_ret": float(k1.iloc[-1] / k0 - 1),
                                       "token_trades_in_minute": int(len(k1))}
        wk23 = cp[(cp.ticker == "NVDA") & (cp.kind == "weekend") & (cp["to"].astype(str) == "2026-11-23")]
        if len(wk23):
            r = wk23.iloc[0]
            R["nvda_nov23"]["weekend"] = {"gap": float(r.gap), "r_w": float(r.r_w), "r_tok": float(r.r_tok),
                                          "share_pure": float(r.r_w / r.gap), "n_w": int(r.n_w)}
    # panel-wide composition of out-of-range volume
    R["ord100_composition"] = {"rich_share": float(dd.usd_rich100.sum() / dd.usd_ord100.sum()),
                               "buyer_share": float(dd.usd_buy100.sum() / dd.usd_ord100.sum()),
                               "sell_rich_share": float(dd.usd_sell_rich100.sum() / dd.usd_ord100.sum())}
    pooled = basis.groupby("session").apply(lambda x: pd.Series({
        "n_trades": x.n_trades.sum(), "usd_vol": x.usd_vol.sum(),
        "mean_abs_b": np.average(x.mean_abs_b, weights=x.n_trades),
        "med_b": np.average(x.med_b, weights=x.n_trades),
        "vol_share_ord100": x.usd_ord100.sum() / x.usd_vol.sum(),
        "vol_share_ord200": x.usd_ord200.sum() / x.usd_vol.sum()}))
    R["pooled_by_session"] = pooled.to_dict(orient="index")
    with open(os.path.join(a.out, "results.json"), "w") as f:
        json.dump(R, f, indent=1, default=str)
    print(json.dumps(R, indent=1, default=str)[:6000])


if __name__ == "__main__":
    main()
