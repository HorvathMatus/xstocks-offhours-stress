# Tokenized stocks under stress: code

Python code for

> Horváth, M. (2026). Tokenized stock premiums under stress: Evidence from Nvidia and a cross-venue comparison.
> Working paper.

for its short version,

> Horváth, M. (2026). Do tokenized stock premiums reach the bid? Evidence from Nvidia. Working paper.

and for the earlier letter version,

> Horváth, M. (2026). Tokenized stocks off-hours and under stress: Evidence from the Nvidia CEO resignation
> and reinstatement. Manuscript submitted to *Finance Research Letters*.

Both papers compare the trades of xStocks (tokenized US stocks issued by Backed Assets (JE) Ltd.) on Kraken with
1-minute prices of the underlying shares, E-mini futures and Bitcoin, from August 2025 to November 2026.

This repository holds the code only. The scripts download the public data again, and the licensed data have to be
bought from the vendor (see below).

## Scripts

| Script | What it does |
|---|---|
| `kraken_xstocks.py` | Kraken public REST API (no key): pair list, daily OHLC and 90-day volume ranking (`rank`), complete trade histories (`trades`), completeness check (`check`) |
| `xstocks_multipliers.py` | issuer multiplier histories (shares per token after reinvested dividends) from the public xStocks API |
| `firstrate_api.py` | download and extraction of the licensed FirstRate Data files with your own user ID |
| `bybit_klines.py` | 1-minute Bybit spot klines (public API) |
| `yahoo_futures_hourly.py` | hourly futures bars from Yahoo Finance, used only as a cross-check |
| `panel_analysis.py` | basis, out-of-range trades, closed periods and extreme days for the 15 panel stocks |
| `robustness.py` | multiplier variants, weekend thresholds, extreme-day definitions |
| `robust_open.py` | share gap measured to the 09:30 open instead of the first bar after 04:00 |
| `offhours_controls.py` | E-mini futures and Bitcoin controls for the closed periods (Table 3, Panel C) |
| `compare_token_vs_stock.py` | Nvidia case study, token against share minute by minute |
| `venue_check.py`, `venue_panel.py` | Nvidia and the ten tokens Bybit lists, on Bybit and on Kraken (Table 5, Panel D) |
| `make_tables.py` | Tables 1 to 4 and the number macros used in the text |
| `fig_paper.py` | Figures 1 and 2 of the letter |
| `stress_persistence.py` | out-of-range episodes and their duration, for the wide panel |
| `nvda_episode.py` | Nvidia episode: day-by-day statistics, sides of the rich trades, persistence, dollar deviations |
| `nvda_revision.py` to `nvda_revision4.py` | event windows, venue comparison, side-specific tests with bootstrap intervals, matched 15-minute comparison and its sensitivity checks |
| `nvda_tables.py`, `nvda_tables_rev.py` to `nvda_tables_rev3.py` | tables, Figure 2 and number macros of the full paper |
| `nvda_figure1.py` | Figure 1 of the full paper, with the press releases and SEC filings marked |
| `el_checks.py` | checks of the short version: same-minute comparisons, the matched 15-minute design with both kinds of trade, the price gap between buyer- and seller-initiated trades, exact zeros, the side flag, the trades at USD 163.28 and the influence checks |
| `el_tables.py`, `el_figure.py` | Tables 1 and 2, the online appendix tables A.3 to A.5, Figure 1 and the number macros of the short version |

Each script describes its options in its header.

## Data

None of the data are in this repository. The scripts expect them in these folders, relative to the repository
root:

| Folder | Source | How to get it |
|---|---|---|
| `data/kraken/` | Kraken public REST API | `kraken_xstocks.py` (commands below) |
| `data/xstocks/multipliers/` | public xStocks API | `xstocks_multipliers.py` |
| `data/firstrate/` | FirstRate Data, licensed | buy at https://firstratedata.com, then `firstrate_api.py` |
| `data/bybit/klines/` | Bybit public API | `bybit_klines.py` |
| `data/futures/` | Yahoo Finance | `yahoo_futures_hourly.py` (cross-check only) |

The FirstRate licence does not allow redistribution. `firstrate_api.py` reads your user ID from
`$FIRSTRATE_USERID` or `~/.config/firstrate/userid` and never writes it to the project folder. The analysis scripts
expect

* `data/firstrate/panel_1min/<TICKER>_1min_UNADJUSTED_since2025-06-01.parquet` for the 15 panel stocks
  (MSTR, NVDA, CRCL, SPCX, HOOD, COIN, TSLA, SNDK, GOOGL, SKHY, AAPL, INTC, AMD, META, AMZN),
* `data/firstrate/meta/stock_dividends.zip` and `data/firstrate/meta/stock_splits.zip`,
* `data/firstrate/futures_1min/{ES,NQ}_1min_contin_adj_ratio_since2025-06-01.parquet`,
* a 1-minute NVDA text file for `compare_token_vs_stock.py` (see the command below).

### Downloading the public data

```bash
python3 -I scripts/kraken_xstocks.py rank   --out data/kraken
python3 -c "import pandas as pd; a = pd.read_csv('data/kraken/liquidity_ranking.csv').altname.tolist(); a.remove('NVDAxUSD'); open('data/kraken/download_order.txt', 'w').write('\\n'.join(['NVDAxUSD'] + a) + '\\n')"
python3 -I scripts/kraken_xstocks.py trades --out data/kraken --pairs-file data/kraken/download_order.txt --until 2026-11-28T01:00:00Z
python3 -I scripts/kraken_xstocks.py check  --out data/kraken
python3 -I scripts/xstocks_multipliers.py --until 2026-11-27 --out data/xstocks/multipliers
python3 -I scripts/bybit_klines.py --symbol NVDAXUSDT --days --start 2025-08-12 --end 2026-11-27
```

`download_order.txt` lists one Kraken pair per line, Nvidia first and then the other pairs by 90-day volume, as the
second command writes it. In the paper it holds the 178 xStocks quoted in USD. Pairs listed after the sample have
no trades before the cut-off. The trade download is resumable and stops at the cut-off given by `--until`, so as
long as Kraken serves the full history it returns the 2,020,851 trades of the paper. The ranking, by contrast, uses the 90 days
before the day `rank` is run. The paper's ranking covers the 90 days to 20 November 2026, so a later run gives
different volumes in Table 1. The 15 panel stocks are fixed in `panel_analysis.py`.

Without `--until`, the multiplier download also returns steps after the end of the sample, which change the
multipliers in Table 1. `venue_panel.py` needs the Bybit klines of the ten panel tokens that Bybit lists and of
USDC/USDT (`--symbol USDCUSDT`), each downloaded with `--days` as above.

## Reproducing the results

Python 3.12 or 3.13 with the packages in `requirements.txt` (`python3 -m pip install -r requirements.txt`).
Run from the repository root, in this order:

```bash
mkdir -p output paper
python3 -I scripts/panel_analysis.py           # basis, out-of-range trades, closures, extreme days -> output/panel/
python3 -I scripts/robustness.py               # multiplier variants, weekend thresholds, extreme-day variants
python3 -I scripts/robust_open.py              # share gap measured to the 09:30 open
python3 -I scripts/compare_token_vs_stock.py --token data/kraken/trades/NVDAxUSD.parquet \
  --stock data/firstrate/stock_1min_unadj_combined/NVDA_20261021_20261127_1min_UNADJUSTED.txt --out output/nvda_compare \
  --start 2026-10-22 --end 2026-11-28 --issuer-json data/xstocks/multipliers/NVDAx.json --ticker NVDA \
  --event "2026-11-12 07:30,2026-11-12 11:00" --event "2026-11-17 15:45,2026-11-17 18:00" \
  --event "2026-11-23 08:30,2026-11-23 11:00"
python3 -I scripts/venue_check.py              # Nvidia on Bybit and Kraken
python3 -I scripts/venue_panel.py              # ten tokens on Bybit and Kraken (Table 5, Panel D)
python3 -I scripts/offhours_controls.py        # E-mini Nasdaq-100 futures and Bitcoin controls (Table 3, Panel C)
python3 -I scripts/offhours_controls.py --futures ES    # S&P 500 futures instead -> output/offhours_controls_ES/
python3 -I scripts/make_tables.py              # paper/tables/table1-4.tex and paper/numbers.tex
python3 -I scripts/fig_paper.py                # Figures 1 and 2
```

## Reproducing the full paper

The full paper reuses the letter's outputs above (run them first) and adds a wider panel of 45 tokens, which needs
FirstRate 1-minute bars for each of them in `data/firstrate/panel_1min/`, and the Bybit klines of NVDAx and USDC/USDT.
The scripts write its tables, figures and number macros to `paper_nvda/`. Run in this order:

```bash
python3 -I scripts/panel_analysis.py --out output/wide --save-trades --tickers AAPL,ABBV,ABT,ACN,AMBR,AMD,AMZN,APP,ASML,ASTS,AVGO,AZN,CMCSA,COIN,CRCL,CRM,CRWD,CSCO,CVX,GME,GOOGL,GS,HOOD,IBM,INTC,IREN,MCD,META,MRK,MRNA,MRVL,MSFT,MSTR,MU,NBIS,NFLX,NVDA,NVO,SKHY,SNDK,SPCX,STRC,TONX,TSLA,TSM
python3 -I scripts/stress_persistence.py --panel output/wide
python3 -I scripts/nvda_episode.py             # -> output/nvda_episode/
python3 -I scripts/nvda_revision.py            # event windows, order flow -> output/nvda_revision/
python3 -I scripts/nvda_revision2.py           # side-specific tests, matched intervals -> output/nvda_revision2/
python3 -I scripts/nvda_revision3.py           # release-anchored windows, decomposition -> output/nvda_revision3/
python3 -I scripts/nvda_revision3.py clusters  # seller clusters and pre-release trades (same file)
python3 -I scripts/nvda_revision4.py           # matched design: influence and sensitivity -> output/nvda_revision4/
mkdir -p paper_nvda && cp paper/numbers.tex paper/numbers_rob.tex paper_nvda/
python3 -I scripts/nvda_tables.py              # writes paper_nvda/numbers_a.tex anew, then the three scripts below add to it
python3 -I scripts/nvda_tables_rev.py
python3 -I scripts/nvda_tables_rev2.py
python3 -I scripts/nvda_tables_rev3.py
python3 -I scripts/nvda_figure1.py
```

## Reproducing the short version

The short version reuses the outputs of the full paper above (run them first). `paper_el/checks_plan.md` records the
specification of its checks, written before each was estimated, with dated addenda. Run from the repository root:

```bash
python3 -I scripts/el_checks.py                # -> output/el_checks/results.json
python3 -I scripts/el_tables.py                # -> paper_el/numbers_el.tex and paper_el/tables/
python3 -I scripts/el_figure.py                # -> paper_el/figures/Figure_1.pdf and paper_el/figure_el.tex
```

The bootstrap draws use the seed 20261212, so the intervals repeat exactly. The robustness table of the full paper
is a static LaTeX table that reads its numbers from `numbers.tex` and `numbers_rob.tex`.

## Notes

* Times in the paper are US Eastern (ET). The trade files are in UTC.
* The scripts were written with the help of Claude Opus 5.5 (Anthropic) and checked by the author against the data.
