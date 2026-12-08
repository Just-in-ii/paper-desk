# Data quality

Generated 08 Dec 2026 17:40 UTC by `python -m data.validate`. Do not edit by hand.

## Summary

| Series | Kind | Quoted in | From | To | Fixed | Warnings | Errors |
|---|---|---|---|---|---|---|---|
| BoE IUDBEDR | rate |  | 1975-01-02 | 2026-12-07 | 0 | 0 | 0 |
| BoE XUDLUSS | rate |  | 1975-01-02 | 2026-12-07 | 0 | 0 | 0 |
| BoE XUDLERS | rate |  | 1999-01-04 | 2026-12-07 | 0 | 0 | 0 |
| BoE XUDLJYS | rate |  | 1975-01-02 | 2026-12-07 | 0 | 0 | 0 |
| BoE IUDMNZC | rate |  | 1982-01-04 | 2026-12-04 | 0 | 0 | 0 |
| ^IRX | rate | USD | 1960-01-04 | 2026-12-08 | 0 | 0 | 0 |
| VWRP.L | etf | GBP | 2019-07-25 | 2026-12-08 | 0 | 0 | 0 |
| VTSMX | fund | USD | 1992-04-27 | 2026-12-07 | 0 | 1 | 0 |
| VGTSX | fund | USD | 1996-04-29 | 2026-12-07 | 0 | 1 | 0 |
| ACWI | etf | USD | 2008-03-28 | 2026-12-08 | 0 | 0 | 0 |
| VUAG.L | etf | GBP | 2019-07-05 | 2026-12-08 | 0 | 0 | 0 |
| VFINX | fund | USD | 1980-01-02 | 2026-12-07 | 0 | 1 | 0 |
| EMIM.L | etf | GBp | 2014-06-09 | 2026-12-08 | 0 | 0 | 0 |
| VEIEX | fund | USD | 1994-05-04 | 2026-12-07 | 0 | 2 | 0 |
| CUKX.L | etf | GBp | 2011-06-01 | 2026-12-08 | 0 | 1 | 0 |
| EWU | etf | USD | 1996-03-18 | 2026-12-08 | 0 | 4 | 0 |
| VGVA.L | etf | GBP | 2019-02-19 | 2026-12-08 | 0 | 0 | 0 |
| IGLT.L | etf | GBP | 2008-01-02 | 2026-12-08 | 0 | 0 | 0 |
| VAGS.L | etf | GBP | 2019-06-18 | 2026-12-08 | 0 | 0 | 0 |
| VBMFX | fund | USD | 1986-12-11 | 2026-12-07 | 0 | 12 | 0 |
| SGLN.L | etf | GBp | 2011-11-01 | 2026-12-08 | 0 | 0 | 0 |
| GLD | etf | USD | 2004-11-18 | 2026-12-08 | 0 | 0 | 0 |
| CSH2.L | etf | GBp | 2015-05-29 | 2026-12-08 | 0 | 0 | 0 |
| BTC-USD | crypto | USD | 2014-09-17 | 2026-12-08 | 0 | 0 | 0 |
| ETH-USD | crypto | USD | 2017-11-09 | 2026-12-08 | 0 | 0 | 0 |

## Proxy vs tradeable line (research period overlap, monthly returns in GBP)

| Compared | Overlap | Months | Correlation | Return gap a year | Tracking error |
|---|---|---|---|---|---|
| global_equity | Aug 2019 to Nov 2023 | 52 | 0.965 | +0.34% | 3.45% |
| us_equity | Aug 2019 to Nov 2023 | 52 | 0.959 | +0.64% | 4.12% |
| em_equity | Jul 2014 to Nov 2023 | 113 | 0.972 | -0.10% | 3.40% |
| uk_equity | Jul 2011 to Nov 2023 | 149 | 0.979 | -0.52% | 2.58% |
| uk_gilts | Mar 2019 to Nov 2023 | 57 | 0.998 | +0.72% | 1.44% |
| global_bonds_gbp_hedged | Jul 2019 to Nov 2023 | 53 | 0.950 | +0.43% | 1.96% |
| gold | Dec 2011 to Nov 2023 | 144 | 0.988 | -0.22% | 2.43% |
| cash | Jun 2015 to Nov 2023 | 102 | 0.996 | -0.19% | 0.04% |

Return gap = proxy minus tradeable line, a year. Correlation near 1 and a small tracking error mean the proxy is a fair stand-in.

## Proxy segments vs each other (research period overlap)

| Compared | Overlap | Months | Correlation | Return gap a year | Tracking error |
|---|---|---|---|---|---|
| global_equity: VTSMX+VGTSX vs ACWI | Apr 2008 to Nov 2023 | 188 | 0.993 | +0.03% | 1.64% |
| uk_gilts: gilt_10y_zero vs IGLT.L | Feb 2008 to Nov 2023 | 190 | 0.945 | +1.34% | 2.97% |

Checks the older part of each spliced proxy against the newer part where both exist.

## Detail

**VTSMX**
- WARN gap: 2001-09-10: 4 weekdays missing before 2001-09-17

**VGTSX**
- WARN gap: 2001-09-10: 4 weekdays missing before 2001-09-17

**VFINX**
- WARN gap: 2001-09-10: 4 weekdays missing before 2001-09-17

**VEIEX**
- WARN stale: 1995-09-01: price unchanged for 5 trading days to 1995-09-08
- WARN gap: 2001-09-10: 4 weekdays missing before 2001-09-17

**CUKX.L**
- WARN stale: 2013-03-14: price unchanged for 5 trading days to 2013-03-20

**EWU**
- WARN stale: 1996-03-18: price unchanged for 7 trading days to 1996-03-26
- WARN stale: 1996-08-02: price unchanged for 6 trading days to 1996-08-09
- WARN stale: 1996-12-05: price unchanged for 6 trading days to 1996-12-12
- WARN gap: 2001-09-10: 4 weekdays missing before 2001-09-17

**VBMFX**
- WARN stale: 1987-02-24: price unchanged for 7 trading days to 1987-03-04
- WARN stale: 1987-10-15: price unchanged for 5 trading days to 1987-10-21
- WARN stale: 1991-02-11: price unchanged for 5 trading days to 1991-02-15
- WARN stale: 1993-10-01: price unchanged for 5 trading days to 1993-10-07
- WARN stale: 1994-12-14: price unchanged for 5 trading days to 1994-12-20
- WARN stale: 1995-04-20: price unchanged for 5 trading days to 1995-04-26
- WARN stale: 1996-11-21: price unchanged for 5 trading days to 1996-11-27
- WARN stale: 1996-12-19: price unchanged for 5 trading days to 1996-12-26
- WARN stale: 2004-06-17: price unchanged for 5 trading days to 2004-06-23
- WARN stale: 2006-12-14: price unchanged for 5 trading days to 2006-12-20
- WARN stale: 1 more stale runs
- WARN gap: 2001-09-10: 4 weekdays missing before 2001-09-17
