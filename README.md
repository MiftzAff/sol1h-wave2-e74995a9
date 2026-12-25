# sol1h-wave2-e74995a9

[![make.fun](https://make.fun/badge/u-bryanphan-solana-1h-bar-paper-e74995a9.svg)](https://make.fun/bounty/u-bryanphan-solana-1h-bar-paper-e74995a9?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-solana-1h-bar-paper-e74995a9)
[![rank](https://make.fun/badge/u-bryanphan-solana-1h-bar-paper-e74995a9/MiftzAff/sol1h-wave2-e74995a9/rank.svg)](https://make.fun/bounty/u-bryanphan-solana-1h-bar-paper-e74995a9/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-solana-1h-bar-paper-e74995a9)
[![reward](https://make.fun/badge/u-bryanphan-solana-1h-bar-paper-e74995a9/MiftzAff/sol1h-wave2-e74995a9/reward.svg)](https://make.fun/bounty/u-bryanphan-solana-1h-bar-paper-e74995a9?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-solana-1h-bar-paper-e74995a9)

Entered in the make.fun bounty [Solana 1H Bar Paper Sprint (Dec 25 Wave 2)](https://make.fun/bounty/u-bryanphan-solana-1h-bar-paper-e74995a9).

Breadth-gated near-cap schedule rider: every 12 bars it scores the seven hourly symbols by momentum, EMA trend, volatility and a washout tilt, holds the top 3 near the 25% weight cap, and scales total exposure by market breadth (share of symbols in an EMA uptrend, to the 1.5 power) so it is near fully invested in broad uptrends and mostly cash in broad downtrends. A 3% no-trade band limits fee churn; a late filler guarantees the 8-trade guardrail. Tuned on rolling 72-bar windows of the published dev bars. Deterministic, paper money only.

Run: `python3 main.py` (hello/batch/orders protocol on stdin/stdout).

## License

MIT — see `LICENSE`.
