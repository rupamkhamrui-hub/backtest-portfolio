import csv, json, os, urllib.request
from datetime import datetime, timezone, timedelta

IST = timezone(timedelta(hours=5, minutes=30))

def build_pattern_json(symbol, csv_path, out_path, label):
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?interval=15m&range=60d"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        raw = json.loads(resp.read().decode())

    res = raw["chart"]["result"][0]
    ts = res["timestamp"]
    q = res["indicators"]["quote"][0]

    candles = []
    seen = set()
    for i in range(len(ts)):
        o, h, l, c = q["open"][i], q["high"][i], q["low"][i], q["close"][i]
        if None in (o, h, l, c):
            continue
        t = int(ts[i])
        if t in seen:
            continue
        seen.add(t)
        candles.append({
            "time": t,
            "open": round(float(o), 2),
            "high": round(float(h), 2),
            "low": round(float(l), 2),
            "close": round(float(c), 2)
        })
    candles.sort(key=lambda x: x["time"])
    candle_times = [c["time"] for c in candles]
    ct_set = set(candle_times)

    markers = []
    matched = 0
    if os.path.exists(csv_path):
        with open(csv_path, newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                try:
                    dt = datetime.strptime(r["time"], "%Y-%m-%d %H:%M").replace(tzinfo=IST)
                except ValueError:
                    continue
                t = int(dt.timestamp())
                if t not in ct_set and candle_times:
                    nearest = min(candle_times, key=lambda ct: abs(ct - t))
                    if abs(nearest - t) > 1800:  # 30 min window
                        continue
                    t = nearest
                side = r["side"].upper()
                pat = r["pattern"].replace("_", " ")
                res_tag = r.get("reason", "")
                markers.append({
                    "time": t,
                    "position": "belowBar" if side == "BUY" else "aboveBar",
                    "color": "#00E676" if side == "BUY" else "#FF5252",
                    "shape": "arrowUp" if side == "BUY" else "arrowDown",
                    "text": f"{side} {pat} ({res_tag})"
                })
                matched += 1

    markers.sort(key=lambda x: x["time"])
    with open(out_path, "w") as f:
        json.dump({"candles": candles, "markers": markers}, f)
    print(f"Done! {label}: {len(candles)} candles | {matched} pattern signals plotted -> {out_path}")

build_pattern_json(
    "%5ENSEI",
    os.path.expanduser("~/pattern_bot/nifty_trades.csv"),
    "data/pattern_nifty_full.json",
    "NIFTY Pattern"
)
build_pattern_json(
    "GC=F",
    os.path.expanduser("~/pattern_bot/gold_trades.csv"),
    "data/pattern_gold_full.json",
    "Gold Pattern"
)
