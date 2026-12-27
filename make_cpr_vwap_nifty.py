import json, os, urllib.request
from datetime import datetime, timezone

SYMBOL = "%5ENSEI"

def fetch_yahoo(interval="5m", range_period="5d"):
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{SYMBOL}?interval={interval}&range={range_period}"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=15) as resp:
        raw = json.loads(resp.read().decode())
    res = raw["chart"]["result"][0]
    ts_list = res["timestamp"]
    q = res["indicators"]["quote"][0]
    rows = []
    seen = set()
    for i, ts in enumerate(ts_list):
        o, h, l, c = q["open"][i], q["high"][i], q["low"][i], q["close"][i]
        v = q["volume"][i] if q.get("volume") and q["volume"][i] is not None else 0
        if None in (o, h, l, c):
            continue
        t = int(ts)
        if t in seen:
            continue
        seen.add(t)
        rows.append({
            "time": t,
            "open": round(float(o), 2),
            "high": round(float(h), 2),
            "low": round(float(l), 2),
            "close": round(float(c), 2),
            "volume": float(v)
        })
    rows.sort(key=lambda x: x["time"])
    return rows

daily = fetch_yahoo(interval="1d", range_period="10d")
cpr_by_day = {}
for i in range(1, len(daily)):
    prev = daily[i - 1]
    h, l, c = prev["high"], prev["low"], prev["close"]
    pivot = (h + l + c) / 3
    bc = (h + l) / 2
    tc = (pivot - bc) + pivot
    day_key = datetime.fromtimestamp(daily[i]["time"], tz=timezone.utc).strftime("%Y-%m-%d")
    cpr_by_day[day_key] = (pivot, max(tc, bc), min(tc, bc))

rows = fetch_yahoo(interval="5m", range_period="5d")
total_vol = sum(r["volume"] for r in rows)

# VWAP (if volume == 0, fallback to 14-period Typical Price SMA)
vwap = []
tp_list = [(r["high"] + r["low"] + r["close"]) / 3 for r in rows]
if total_vol == 0:
    for i in range(len(rows)):
        start = max(0, i - 13)
        vwap.append(sum(tp_list[start:i + 1]) / (i - start + 1))
else:
    cum_pv = 0.0
    cum_v = 0.0
    prev_day = None
    for i, r in enumerate(rows):
        dk = datetime.fromtimestamp(r["time"], tz=timezone.utc).strftime("%Y-%m-%d")
        if dk != prev_day:
            cum_pv = 0.0
            cum_v = 0.0
            prev_day = dk
        cum_pv += tp_list[i] * r["volume"]
        cum_v += r["volume"]
        vwap.append(cum_pv / cum_v if cum_v > 0 else tp_list[i])

# Default CPR from last available day if a day key misses
last_cpr = list(cpr_by_day.values())[-1] if cpr_by_day else (0, 0, 0)

markers = []
last_sig = None
line1 = []  # VWAP
line2 = []  # CPR Top (or Pivot)

for i in range(len(rows)):
    dk = datetime.fromtimestamp(rows[i]["time"], tz=timezone.utc).strftime("%Y-%m-%d")
    pivot, cpr_top, cpr_bottom = cpr_by_day.get(dk, last_cpr)
    line1.append({"time": rows[i]["time"], "value": round(vwap[i], 2)})
    line2.append({"time": rows[i]["time"], "value": round(cpr_top, 2)})

    if i >= 1:
        prev_c, prev_v = rows[i - 1]["close"], vwap[i - 1]
        curr_c, curr_v = rows[i]["close"], vwap[i]
        if prev_c <= prev_v and curr_c > curr_v and curr_c >= cpr_top:
            if last_sig != "BULLISH":
                last_sig = "BULLISH"
                markers.append({
                    "time": rows[i]["time"],
                    "position": "belowBar",
                    "color": "#00E676",
                    "shape": "arrowUp",
                    "text": "BUY"
                })
        elif prev_c >= prev_v and curr_c < curr_v and curr_c <= cpr_bottom:
            if last_sig != "BEARISH":
                last_sig = "BEARISH"
                markers.append({
                    "time": rows[i]["time"],
                    "position": "aboveBar",
                    "color": "#FF5252",
                    "shape": "arrowDown",
                    "text": "SELL"
                })

out_candles = [{k: r[k] for k in ("time", "open", "high", "low", "close")} for r in rows]
out_path = os.path.expanduser("~/backtest-portfolio/data/cpr_vwap_nifty.json")
with open(out_path, "w") as f:
    json.dump({
        "candles": out_candles,
        "line1": line1,
        "line2": line2,
        "markers": markers
    }, f)

print(f"Done! CPR+VWAP NIFTY Candles: {len(rows)} | Signals: {len(markers)}")
