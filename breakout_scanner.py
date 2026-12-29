#!/usr/bin/env python3
"""Find Binance USDT spot pairs near a 15m breakout from a 4-12 hour range.
Python 3.8+, no extra packages, no API key.  Run:  python breakout_scanner.py
"""
import json, time, urllib.request
from concurrent.futures import ThreadPoolExecutor

BASE = "https://data-api.binance.vision/api/v3"
TOP_N = 200            # most traded pairs to check
MIN_BARS, MAX_BARS = 16, 48   # 4h to 12h of 15m candles
MAX_WIDTH = 0.05       # range height at most 5% of price
NEAR = 0.15            # within 15% of range height from an edge
PAST = 0.20            # or up to 20% of range height beyond it
MAX_DRIFT = 0.50       # net move inside range, as a share of its height
SKIP = {"USDC", "FDUSD", "TUSD", "USDP", "DAI", "EUR", "USD1", "USDE",
        "XUSD", "RLUSD", "BFUSD", "PAXG", "XAUT"}

def get(path):
    with urllib.request.urlopen(BASE + path, timeout=15) as r:
        return json.load(r)

def touches(flags):
    """Count separate visits to an edge."""
    return sum(1 for i, f in enumerate(flags) if f and (i == 0 or not flags[i - 1]))

def analyse(closed, price):
    """closed: list of (high, low, close, volume). Returns the longest valid range."""
    for n in range(min(MAX_BARS, len(closed)), MIN_BARS - 1, -1):
        w = closed[-n:]
        top = max(c[0] for c in w)
        bot = min(c[1] for c in w)
        h = top - bot
        if h <= 0 or h / bot > MAX_WIDTH:
            continue
        if abs(w[-1][2] - w[0][2]) / h > MAX_DRIFT:
            continue  # trending, not ranging
        t_top = touches([c[0] >= top - 0.2 * h for c in w])
        t_bot = touches([c[1] <= bot + 0.2 * h for c in w])
        if t_top < 2 or t_bot < 2:
            continue
        up, down = (top - price) / h, (price - bot) / h
        if -PAST <= up <= NEAR:
            side, level, gap = "UP", top, up
        elif -PAST <= down <= NEAR:
            side, level, gap = "DOWN", bot, down
        else:
            continue
        avg = sum(c[3] for c in w) / n
        recent = sum(c[3] for c in closed[-3:]) / 3
        return {"side": side, "level": level, "hours": n / 4,
                "width": h / bot * 100, "gap": (level - price) / price * 100,
                "broke": gap < 0, "vol": recent / avg if avg else 0}
    return None

def scan(symbol):
    try:
        k = get(f"/klines?symbol={symbol}&interval=15m&limit={MAX_BARS + 2}")
        now = time.time() * 1000
        closed = [(float(c[2]), float(c[3]), float(c[4]), float(c[5]))
                  for c in k if c[6] < now]
        price = float(k[-1][4])
        r = analyse(closed, price)
        if r:
            r.update(symbol=symbol, price=price)
        return r
    except Exception:
        return None

def main():
    tickers = [t for t in get("/ticker/24hr")
               if t["symbol"].endswith("USDT") and t["symbol"][:-4] not in SKIP
               and int(t["count"]) > 0]
    tickers.sort(key=lambda t: float(t["quoteVolume"]), reverse=True)
    with ThreadPoolExecutor(8) as pool:
        hits = [r for r in pool.map(scan, [t["symbol"] for t in tickers[:TOP_N]]) if r]
    hits.sort(key=lambda r: (-r["vol"], abs(r["gap"])))
    print(time.strftime("Scanned %Y-%m-%d %H:%M"), f"- {len(hits)} setups\n")
    print(f"{'PAIR':<14}{'SIDE':<6}{'STATE':<8}{'PRICE':>12}{'LEVEL':>12}"
          f"{'TO LVL%':>9}{'RANGE h':>9}{'WIDTH%':>8}{'VOL x':>7}")
    for r in hits:
        print(f"{r['symbol']:<14}{r['side']:<6}{'broke' if r['broke'] else 'near':<8}"
              f"{r['price']:>12.6g}{r['level']:>12.6g}{r['gap']:>9.2f}"
              f"{r['hours']:>9.2f}{r['width']:>8.2f}{r['vol']:>7.1f}")

if __name__ == "__main__":
    main()
