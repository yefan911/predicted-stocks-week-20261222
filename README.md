# Harbor Week Momentum

Live paper-trading entry for Make.fun **predicted-stocks-week-01** on
predicted.gg: five NYSE sessions (Dec 23, 24, 28, 29, 30 2026), scored by
annualised MPPM(gamma = 10) with a cash-par floor.

## Approach

- Fresh predicted.gg agent, bound by receipt via `PREDICTED.json` at the repo
  root (far-below-touch resting bind order, never fills).
- `strategy.py` places at most one tranche per invocation (~1.5% of equity),
  a few times per session, tagging every order `mf1.<commit8>.<n>`.
- Signal: 5-day momentum on SPY/AAPL/NVDA/MSFT from a public price feed,
  with a shallow-dip bonus and an extension penalty — gamma = 10 punishes
  variance, so gross exposure is capped near 18% of equity and weak-signal
  slots simply hold cash.
- The order counter is persisted atomically before each POST and burned on
  any uncertain outcome, so retries can never duplicate an order.
- `main.py` is the offline sandbox entrypoint; it only copies
  `PREDICTED.json` to `/output/PREDICTED.json`. No secrets in the repo —
  the live runner reads its API key from the environment.

Paper trading only. MIT licensed.
