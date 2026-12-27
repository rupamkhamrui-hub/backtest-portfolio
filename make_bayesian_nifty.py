import json, os, urllib.request
from datetime import datetime, timezone, timedelta

SYMBOL = "%5ENSEI"
IST = timezone(timedelta(hours=5, minutes=30))

url = f"https://query1.finance.yahoo.com/v8/finance/chart/{SYMBOL}?interval=5m&range=5d"
req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
with urllib.request.urlopen(req, timeout=15) as resp:
    raw = json.loads(resp.read().decode())

res = raw["chart"]["result"][0]
ts = res["timestamp"]
q = res["indicators"]["quote"][0]

candles = []
seen = set()
for i in range(len(ts)):
    o, h, l, c = q["open"][i], q["high"][i], q["low"][i], q["close"][i]
    v = q["volume"][i] if q.get("volume") and q["volume"][i] is not None else 0
    if None in (o, h, l, c):
        continue
    t = int(ts[i])
    if t in seen:
        continue
    seen.add(t)
    candles.append({
        "time": t,
        "o": round(float(o), 2),
        "h": round(float(h), 2),
        "l": round(float(l), 2),
        "c": round(float(c), 2),
        "v": float(v),
        "hlc3": (float(h) + float(l) + float(c)) / 3.0
    })

candles.sort(key=lambda x: x["time"])
N = len(candles)
has_volume = sum(b["v"] for b in candles) > 0

def calc_ema(vals, length):
    out = [vals[0]]
    k = 2 / (length + 1)
    for v in vals[1:]:
        out.append(v * k + out[-1] * (1 - k))
    return out

def calc_sma(vals, length):
    out = []
    for i in range(len(vals)):
        s = max(0, i - length + 1)
        out.append(sum(vals[s:i + 1]) / (i - s + 1))
    return out

def calc_dema(vals, length):
    e1 = calc_ema(vals, length)
    e2 = calc_ema(e1, length)
    return [2 * e1[i] - e2[i] for i in range(len(vals))]

def calc_vwma(hlc3_vals, vol_vals, length):
    out = []
    for i in range(len(hlc3_vals)):
        s = max(0, i - length + 1)
        vv = sum(vol_vals[s:i + 1])
        if vv > 0:
            pv = sum(hlc3_vals[j] * vol_vals[j] for j in range(s, i + 1))
            out.append(pv / vv)
        else:
            out.append(sum(hlc3_vals[s:i + 1]) / (i - s + 1))
    return out

# 1. CVD Histogram (when volume exists)
deltas = []
for bar in candles:
    rng = bar["h"] - bar["l"]
    if rng > 0 and has_volume:
        buying = bar["v"] * ((bar["c"] - bar["l"]) / rng)
        selling = bar["v"] * ((bar["h"] - bar["c"]) / rng)
        deltas.append(buying - selling)
    else:
        deltas.append(0.0)

for i in range(N):
    s_idx = max(0, i - 20)
    candles[i]["cvd_hist"] = sum(deltas[s_idx:i + 1])

# 2. Bayesian Trend (length=60, gap_length=20, gap=10)
src_vals = [b["hlc3"] for b in candles]
vol_vals = [b["v"] for b in candles]
ema50 = calc_ema([b["c"] for b in candles], 50)

ema_s, sma_s, dema_s, vwma_s = calc_ema(src_vals, 60), calc_sma(src_vals, 60), calc_dema(src_vals, 60), calc_vwma(src_vals, vol_vals, 60)
ema_f, sma_f, dema_f, vwma_f = calc_ema(src_vals, 40), calc_sma(src_vals, 40), calc_dema(src_vals, 40), calc_vwma(src_vals, vol_vals, 40)

def calc_sig_series(ma_series, gap=10):
    raw = []
    for i in range(len(src_vals)):
        score = 0.0
        for g in range(gap):
            idx = i - (gap - g)
            if idx >= 0 and src_vals[i] >= ma_series[idx]:
                score = 1.0 - (g * 0.1)
                break
        raw.append(score)
    return calc_ema(raw, 4)

s_ema, s_sma, s_dema, s_vwma = calc_sig_series(ema_s), calc_sig_series(sma_s), calc_sig_series(dema_s), calc_sig_series(vwma_s)
f_ema, f_sma, f_dema, f_vwma = calc_sig_series(ema_f), calc_sig_series(sma_f), calc_sig_series(dema_f), calc_sig_series(vwma_f)

markers = []
last_sig = None
for i in range(N):
    prior_up = (s_ema[i] + s_sma[i] + s_dema[i] + s_vwma[i]) / 4.0
    prior_dn = 1.0 - prior_up
    like_up = (f_ema[i] + f_sma[i] + f_dema[i] + f_vwma[i]) / 4.0
    like_dn = 1.0 - like_up
    denom = (prior_up * like_up) + (prior_dn * like_dn)
    post_up = (prior_up * like_up / denom) if denom > 0 else 0.5
    candles[i]["post_up"] = post_up

    if i >= 65:
        prev = candles[i - 1]
        bayes_bull = prev["post_up"] > 0.52
        bayes_bear = prev["post_up"] < 0.48
        cvd_bull = (prev["cvd_hist"] > 0) if has_volume else True
        cvd_bear = (prev["cvd_hist"] < 0) if has_volume else True

        if bayes_bull and cvd_bull and last_sig != "BUY":
            last_sig = "BUY"
            markers.append({
                "time": candles[i]["time"],
                "position": "belowBar",
                "color": "#00E676",
                "shape": "arrowUp",
                "text": "BUY"
            })
        elif bayes_bear and cvd_bear and last_sig != "SELL":
            last_sig = "SELL"
            markers.append({
                "time": candles[i]["time"],
                "position": "aboveBar",
                "color": "#FF5252",
                "shape": "arrowDown",
                "text": "SELL"
            })

out_candles = [{"time": b["time"], "open": b["o"], "high": b["h"], "low": b["l"], "close": b["c"]} for b in candles]
line1 = [{"time": candles[i]["time"], "value": round(ema50[i], 2)} for i in range(N)]
line2 = [{"time": candles[i]["time"], "value": round(sma_s[i], 2)} for i in range(N)]

out_path = os.path.expanduser("~/backtest-portfolio/data/bayesian_nifty.json")
with open(out_path, "w") as f:
    json.dump({
        "candles": out_candles,
        "line1": line1,
        "line2": line2,
        "markers": markers
    }, f)

print(f"Done! Bayesian NIFTY Candles: {N} | Signals: {len(markers)} | Volume Mode: {has_volume}")
