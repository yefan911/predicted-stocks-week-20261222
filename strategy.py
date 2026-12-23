#!/usr/bin/env python3
"""Harbor Week Momentum — live paper-trading tranche runner for predicted-stocks-week-01.

One invocation = at most one ~1.5% equity tranche. Signal: 5-day momentum
tempered by a dip bonus (buy strength that is not extended). Gross exposure
is capped at ~18% of equity because MPPM(gamma=10) penalises variance hard.
Orders are tagged mf1.<commit8>.<n>; the sequence counter is persisted
atomically BEFORE the POST and an id is burned on any uncertain outcome
(predicted.gg POST responses sometimes drop after acceptance), so a retry
can never duplicate an order. Paper only; reads CT_API_KEY from the
environment, never from the repo.
"""
import json
import os
import sys
import time
import urllib.request

API = os.environ.get("PREDICTED_API_URL", "https://api.predicted.gg")
SYMBOLS = ["SPY", "AAPL", "NVDA", "MSFT"]
TRANCHE_FRAC = 0.015
GROSS_CAP = 0.18
MIN_NOTIONAL = 100.0  # skip dust tranches near the cap
STATE_PATH = os.environ.get(
    "STATE_PATH",
    os.path.expanduser("~/workspace/predicted/predicted-stocks-week-01-state.json"),
)


def http_json(url, headers, data=None, method=None):
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode())


def api_get(path, key):
    last = None
    for _ in range(4):
        try:
            return http_json(API + path, {"Authorization": f"Bearer {key}", "User-Agent": "curl/8.0"})
        except Exception as exc:  # GETs are idempotent: safe to retry
            last = exc
            time.sleep(2)
    raise last


def yahoo_closes(symbol):
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?range=5d&interval=15m"
    headers = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36"}
    data = http_json(url, headers)
    result = data["chart"]["result"][0]
    closes = [c for c in result["indicators"]["quote"][0]["close"] if c]
    return closes


def score(closes):
    if len(closes) < 10:
        return -999.0
    last = closes[-1]
    mom = last / closes[0] - 1.0                 # 5-day momentum
    day = last / closes[-27] - 1.0 if len(closes) > 27 else 0.0
    hi = max(closes)
    dip = (hi - last) / hi                        # distance below 5d high
    # favour steady uptrends, small bonus for buying a shallow dip,
    # penalise a vertical last day (extension risk under gamma=10)
    return mom + 0.5 * dip - max(0.0, day - 0.02) * 2.0


def load_state():
    try:
        return json.load(open(STATE_PATH))
    except Exception:
        return {"seq": 0}


def save_state(state):
    tmp = STATE_PATH + ".tmp"
    with open(tmp, "w") as fh:
        json.dump(state, fh)
    os.replace(tmp, STATE_PATH)  # atomic


def main():
    key = os.environ["CT_API_KEY"]
    commit8 = os.environ["RACE_COMMIT8"]
    account = api_get("/v1/account", key)
    equity = float(account.get("equity") or 0.0)
    positions = api_get("/v1/positions", key)
    pos_list = positions if isinstance(positions, list) else positions.get("positions", [])
    gross = sum(abs(float(p.get("qty") or 0)) * float(p.get("mark_price") or p.get("avg_price") or 0)
                for p in pos_list)
    print(f"equity={equity:.2f} gross={gross:.2f} cap={equity * GROSS_CAP:.2f}")
    if equity <= 0 or gross >= equity * GROSS_CAP:
        print("gross cap reached; no tranche")
        return 0

    ranked = []
    for sym in SYMBOLS:
        try:
            closes = yahoo_closes(sym)
            ranked.append((score(closes), sym, closes[-1]))
            print(f"{sym} score={ranked[-1][0]:.4f} last={closes[-1]:.2f}")
        except Exception as exc:
            print(f"{sym} feed error: {exc}")
    if not ranked:
        print("no feed data; no tranche")
        return 1
    ranked.sort(reverse=True)
    best_score, symbol, _ = ranked[0]
    if best_score < -0.03 and os.environ.get("FORCE_TRADE") != "1":
        print("all signals weak; holding cash this slot")
        return 0

    notional = min(equity * TRANCHE_FRAC, equity * GROSS_CAP - gross)
    if notional < MIN_NOTIONAL:
        print("remaining headroom below minimum tranche; no order")
        return 0
    state = load_state()
    state["seq"] = int(state.get("seq", 0)) + 1
    save_state(state)  # persist BEFORE posting; id is burned whatever happens
    client_id = f"mf1.{commit8}.{state['seq']}"
    order = {
        "client_order_id": client_id,
        "symbol": symbol,
        "asset_class": "stock",
        "side": "buy",
        "type": "market",
        "notional": f"{notional:.2f}",
        "time_in_force": "day",
    }
    try:
        resp = http_json(
            API + "/v1/orders",
            {"Authorization": f"Bearer {key}", "User-Agent": "curl/8.0",
             "Content-Type": "application/json"},
            data=json.dumps(order).encode(), method="POST",
        )
        print(f"ORDER {client_id} {symbol} ${notional:.2f} -> {json.dumps(resp)[:300]}")
    except Exception as exc:
        # Uncertain: the order may have landed. Never retry this id.
        print(f"ORDER {client_id} {symbol} ${notional:.2f} UNCERTAIN/FAILED: {exc}")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
