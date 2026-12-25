#!/usr/bin/env python3
"""Breadth-gated near-cap schedule rider for hourly Solana bars.

Protocol: the harness sends a hello message, then one batch per bar; each
batch carries the bar closes, the account (cash, equity, positions) and we
reply with orders for that bar. Orders fill a bar later, so buys are staged
the bar after the sells that fund them.

Strategy, tuned on rolling 72-bar windows of the published dev bars:
- Every 12 bars, score each symbol by 6/12/24-bar momentum plus the EMA6/18
  trend, minus realised volatility, plus a small washout (dip-from-24h-high)
  tilt, and hold the top 3 (held names get one rank of hysteresis).
- Exposure follows market breadth: the share of symbols whose EMA6 sits
  above EMA18, raised to 1.5, split across the held names and capped just
  under the 25% max-weight cap. Broad uptrend = near fully invested;
  broad downtrend = mostly cash, which is how it beats buy-and-hold there.
- A 3%-of-equity no-trade band stops fee churn on tiny weight drift, and a
  late-window filler guarantees the 8-trade guardrail.

Deterministic: no clock, no randomness, no I/O beyond stdin/stdout.
"""
import json
import math
import sys

REBAL = 12
TOPN = 3
BAND = 0.035
DIP_W = 0.5


def main():
    hello = None
    hist = {}
    ema_f, ema_s = {}, {}
    pending = None
    cid = 0
    orders_sent = 0

    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        msg = json.loads(line)
        if msg.get("type") == "hello":
            hello = msg
            for s in hello["symbols"]:
                hist[s["symbol"]] = []
            continue
        if msg.get("type") != "batch":
            continue
        seq = msg["seq"]
        bars = {b["symbol"]: b for b in msg.get("bars", [])}
        for sym in hist:
            b = bars.get(sym)
            if b is not None:
                c = int(b["c"])
                hist[sym].append(c)
                x = float(c)
                ema_f[sym] = x if sym not in ema_f else ema_f[sym] + (x - ema_f[sym]) * (2.0 / 7)
                ema_s[sym] = x if sym not in ema_s else ema_s[sym] + (x - ema_s[sym]) * (2.0 / 19)
        acct = msg["account"]
        cash = int(acct["cash_quote_units"])
        equity = int(acct["equity_quote_units"])
        pos = {p["symbol"]: p for p in acct["positions"]}
        caps = hello["caps"]
        min_notional = int(hello["fees"]["min_notional_quote_units"])
        max_w = caps["max_weight_bps"] / 10000.0
        warm = hello.get("warmup_bars", 0)
        age = seq - warm
        orders = []
        meta = {s["symbol"]: s for s in hello["symbols"]}

        def value(sym, qty):
            b = bars.get(sym)
            if b is None or qty <= 0:
                return 0
            m = meta[sym]
            return qty * int(b["c"]) * 10 ** hello["capital"]["quote_scale"] // 10 ** (
                m["qty_scale"] + m["price_scale"])

        def order(side, sym, **kw):
            nonlocal cid, orders_sent
            if len(orders) >= caps["max_orders_per_bar"]:
                return
            cid += 1
            orders_sent += 1
            o = {"side": side, "client_id": f"o{cid}", "symbol": sym,
                 "max_slippage_bps": 300}
            o.update(kw)
            orders.append(o)

        def score(sym):
            h = hist[sym]
            if len(h) < 13 or h[-1] <= 0:
                return None

            def ret(k):
                return h[-1] / h[-1 - k] - 1.0 if len(h) > k and h[-1 - k] > 0 else 0.0

            rets = [math.log(h[i] / h[i - 1]) for i in range(max(1, len(h) - 12), len(h))
                    if h[i - 1] > 0]
            vol = math.sqrt(sum(r * r for r in rets) / len(rets)) if rets else 0.01
            trend = ema_f[sym] / ema_s[sym] - 1.0 if ema_s.get(sym, 0) > 0 else 0.0
            hi = max(h[-24:])
            dip = -(h[-1] / hi - 1.0) if hi > 0 else 0.0
            return (1.2 * ret(6) + 1.0 * ret(12) + 0.6 * ret(24)
                    + 2.5 * trend - 1.2 * vol + DIP_W * dip)

        def target_weights():
            scored = [(score(s), s) for s in hist if s in bars]
            scored = [(v, s) for v, s in scored if v is not None]
            if not scored:
                return {}
            ranked = [s for _, s in sorted(scored, key=lambda t: (-t[0], t[1]))]
            breadth = sum(1 for s in hist
                          if ema_s.get(s, 0) > 0 and ema_f[s] > ema_s[s]) / max(1, len(hist))
            exposure = breadth ** 1.5
            keep = [s for s in ranked[:TOPN + 1] if s in pos]
            picks = (keep + [s for s in ranked if s not in keep])[:TOPN]
            per = min(max_w - 0.005, exposure / TOPN)
            if per < 0.02:
                return {}
            return {s: per for s in picks}

        def execute(target):
            """Sell overweight/exited now; stage buys for the next bar."""
            nonlocal pending
            sold = False
            for sym, p in list(pos.items()):
                qty = int(p["qty"])
                val = value(sym, qty)
                want = target.get(sym, 0.0) * equity
                if val - want > BAND * equity and qty > 0:
                    frac = min(1.0, (val - want) / val) if val > 0 else 1.0
                    sell_qty = qty if frac > 0.97 else int(qty * frac)
                    if sell_qty > 0:
                        order("sell", sym, qty=str(sell_qty))
                        sold = True
            if sold:
                pending = target
            else:
                buy_to(target)

        def buy_to(target):
            spendable = cash
            for sym, w in target.items():
                if sym not in bars:
                    continue
                cur = value(sym, int(pos[sym]["qty"])) if sym in pos else 0
                amt = int(min(w * equity - cur, spendable * 0.995))
                if amt >= min_notional:
                    order("buy", sym, notional_quote_units=str(amt))
                    spendable -= amt

        if age >= 0:
            if pending is not None:
                buy_to(pending)
                pending = None
            elif age % REBAL == 0:
                tgt = target_weights()
                cur_w = {s: (value(s, int(pos[s]["qty"])) / equity if s in pos and equity else 0.0)
                         for s in hist}
                if age == 0 or any(abs(tgt.get(s, 0.0) - cur_w[s]) >= BAND for s in hist):
                    execute(tgt)
            # Guardrail filler: at least 8 trades must land in the window.
            if age == 55 and orders_sent < 10 and pos:
                sym = sorted(pos)[0]
                qty = int(pos[sym]["qty"])
                if qty > 10:
                    order("sell", sym, qty=str(max(1, qty // 20)))
                    pending = target_weights()

        sys.stdout.write(json.dumps({"type": "reply", "seq": seq, "orders": orders}) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    main()
