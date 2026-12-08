"""Approximate local replay of the kit dev dataset against main.py.

Not run by the grader. It groups recorded events into per-slot batches,
feeds them through the vendor BotState, executes the bot's orders two slots
later against the latest recorded reserves (constant-product math, 1.25%
trade fee, 105_000 lamport tx fee per order), and reports net PnL, fills,
distinct round-trip coins and max drawdown. Own-order market impact on later
recorded reserves is ignored (orders are capped at 1% of real reserve), so
treat the numbers as a sanity check, not the server grade.
"""

import gzip
import glob
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))

import main as bot  # noqa: E402
import makefun_bot  # noqa: E402

SOL = 1_000_000_000
FEE_BPS = 125
TX_FEE = 105_000
KIT = os.path.expanduser(
    "~/workspace/makefun/kits/pump/"
    "u-bryanphan-pump-fun-6h-paper-bot-sprint-free-ac241ad8-kit"
)


def hello():
    return {
        "type": "hello", "protocol": makefun_bot.PROTOCOL, "seed": "42",
        "universe": {"program": makefun_bot.PUMP_PROGRAM_ID, "quote": "SOL",
                     "mayhem": "excluded", "exclude_cashback": True,
                     "sample": {"hash": "sha256", "modulus": 16, "residue": 15}},
        "capital": {"lamports": str(10 * SOL)},
        "caps": {"max_open_positions": 5, "max_order_bps_of_real_reserve": 100,
                 "max_orders_per_batch": 16, "shorts": False, "leverage": False},
        "latency_slots": 2,
        "fees": {"protocol_bps_fallback": 95, "creator_bps_fallback": 30,
                 "base_fee_lamports": "5000", "priority_fee_lamports": "100000",
                 "failed_tx_bps": 200},
    }


def run(hours=6.0, offset_hours=0.0):
    state = makefun_bot.BotState(hello())
    cash = 10 * SOL
    holdings = {}      # mint -> [tokens, cost]
    pending = []       # (fill_slot, order)
    fills_next = []
    stats = {"buys": 0, "sells": 0, "rejected": 0, "fees": 0}
    round_trips = {}
    equity_peak = 10.0
    max_dd = 0.0
    seq = 0
    start_time = None
    cur_slot = None
    cur_events = []

    def account():
        return {"cash_lamports": str(cash),
                "positions": [{"mint": m, "token_amount": str(t), "cost_lamports": str(c)}
                              for m, (t, c) in holdings.items() if t > 0]}

    def execute(order, slot):
        nonlocal cash
        mint = order["mint"]
        curve = state.curves.get(mint)
        fill = {"client_id": order["client_id"], "mint": mint, "side": order["side"],
                "status": "filled", "reason": None, "decided_slot": slot - 2,
                "slot": slot, "quote_lamports": "0", "token_amount": "0",
                "fee_lamports": "0", "tx_fee_lamports": str(TX_FEE),
                "fee_fallback": False}
        cash -= TX_FEE
        stats["fees"] += TX_FEE
        if curve is None or curve.complete or curve.virtual_token_reserves <= 0:
            fill["status"] = "rejected"
            fill["reason"] = "token_complete"
            stats["rejected"] += 1
            return fill
        vt, vq = curve.virtual_token_reserves, curve.virtual_quote_reserves
        if order["side"] == "buy":
            q = int(order["quote_lamports"])
            if q + TX_FEE > cash + TX_FEE:
                fill["status"] = "rejected"; fill["reason"] = "insufficient_cash"
                stats["rejected"] += 1
                return fill
            fee = q * FEE_BPS // 10_000
            net = q - fee
            tokens = vt - (vq * vt) // (vq + net)
            cash -= q
            h = holdings.setdefault(mint, [0, 0])
            h[0] += tokens; h[1] += q
            fill["quote_lamports"] = str(q)
            fill["token_amount"] = str(tokens)
            fill["fee_lamports"] = str(fee)
            stats["buys"] += 1
            stats["fees"] += fee
        else:
            h = holdings.get(mint)
            if not h or h[0] <= 0:
                fill["status"] = "rejected"; fill["reason"] = "insufficient_tokens"
                stats["rejected"] += 1
                return fill
            tokens = min(int(order["token_amount"]), h[0])
            gross = vq - (vq * vt) // (vt + tokens)
            fee = gross * FEE_BPS // 10_000
            cash += gross - fee
            if h[1] >= SOL // 100:
                round_trips[mint] = round_trips.get(mint, 0) + 1
            h[0] -= tokens
            if h[0] == 0:
                del holdings[mint]
            fill["quote_lamports"] = str(gross - fee)
            fill["token_amount"] = str(tokens)
            fill["fee_lamports"] = str(fee)
            stats["sells"] += 1
            stats["fees"] += fee
        return fill

    def flush(slot, events):
        nonlocal seq, equity_peak, max_dd, fills_next
        due = [p for p in pending if p[0] <= slot]
        pending[:] = [p for p in pending if p[0] > slot]
        fills = fills_next + [execute(o, slot) for _, o in due]
        fills_next = []
        batch = {"type": "batch", "seq": seq, "slot": slot, "events": events,
                 "marks": [], "fills": fills, "account": account()}
        seq += 1
        state.apply_batch(batch)
        orders = state.to_orders(bot.on_batch(state, batch))
        state.record_orders(orders)
        for o in orders:
            pending.append((slot + 2, o))
        equity = cash / SOL + sum(
            bot.liquidation_value(state, m) for m in holdings)
        equity_peak = max(equity_peak, equity)
        if equity_peak > 0:
            max_dd = max(max_dd, 1.0 - equity / equity_peak)

    for path in sorted(glob.glob(os.path.join(KIT, "dataset/events/*.ndjson.gz"))):
        with gzip.open(path, "rt") as fh:
            for line in fh:
                e = json.loads(line)
                bt = e.get("block_time")
                if start_time is None and bt:
                    start_time = bt
                if bt and start_time and bt - start_time > (offset_hours + hours) * 3600:
                    break
                if bt and start_time and bt - start_time < offset_hours * 3600:
                    continue
                slot = e["slot"]
                if cur_slot is None:
                    cur_slot = slot
                if slot != cur_slot:
                    flush(cur_slot, cur_events)
                    cur_slot, cur_events = slot, []
                # Trim to fields the shim/bot read, keep the tape fields.
                cur_events.append({k: e[k] for k in (
                    "event", "mint", "slot", "block_time", "creator", "user",
                    "is_buy", "sol_amount", "virtual_token_reserves",
                    "virtual_quote_reserves", "real_token_reserves",
                    "real_quote_reserves") if k in e})
            else:
                continue
            break
    if cur_events:
        flush(cur_slot, cur_events)
    # Flatten whatever is left at last known reserves.
    final = cash / SOL + sum(bot.liquidation_value(state, m) for m in list(holdings))
    print(json.dumps({
        "hours": hours, "batches": seq, "net_pnl_sol": round(final - 10.0, 4),
        "final_equity_sol": round(final, 4), "max_drawdown": round(max_dd, 4),
        "round_trip_coins": len(round_trips), "open_positions": len(holdings),
        "fees_sol": round(stats["fees"] / SOL, 4), **stats,
    }, indent=2))


if __name__ == "__main__":
    for kv in sys.argv[2:]:
        k, v = kv.split("=")
        setattr(bot, k, type(getattr(bot, k))(v))
    run(float(sys.argv[1]) if len(sys.argv) > 1 else 6.0,
        float(os.environ.get("OFFSET_HOURS", "0")))
