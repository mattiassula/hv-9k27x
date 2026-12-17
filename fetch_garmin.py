"""Legge i dati Garmin Connect (Personal API) e scrive data.json.

La chiave arriva solo dalla variabile d'ambiente GARMIN_API_KEY
(un Secret di GitHub Actions). Non viene mai scritta su file.
"""
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

BASE = "https://personal.connectapi.garmin.com"
TOKEN_PATH = "/personalapitoken-service/personal-api/personal-api-key/token"
TZ = ZoneInfo("Europe/Rome")
OUT = "data.json"
KEEP_DAYS = 14


def http(method, path, headers, params=None):
    import time
    url = BASE + path
    if params:
        url += "?" + urllib.parse.urlencode(params)
    headers = {"User-Agent": "Mozilla/5.0 (compatible; personal-garmin-summary/1.0)", **headers}
    last = None
    for attempt in range(4):
        req = urllib.request.Request(url, method=method, headers=headers, data=b"" if method == "POST" else None)
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.read().decode("utf-8")
        except urllib.error.HTTPError as e:
            if e.code < 500:
                raise
            last = e
            body = e.read()[:300].decode("utf-8", "replace")
            print(f"Garmin HTTP {e.code} su {path} (tentativo {attempt + 1}/4): {body}", file=sys.stderr)
            time.sleep(3 * (attempt + 1))
    raise last


def get_token(key):
    try:
        body = http("POST", TOKEN_PATH, {"Authorization": f"ApiKey {key}", "Accept": "*/*"}).strip()
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):
            sys.exit("Garmin ha rifiutato la chiave: forse e' scaduta. Creane una nuova e aggiorna il Secret GARMIN_API_KEY.")
        raise
    if body.startswith("{"):
        j = json.loads(body)
        return j.get("access_token") or j.get("accessToken") or j.get("token")
    return body.strip('"')


def get_json(token, path, params=None):
    try:
        txt = http("GET", path, {"Authorization": f"Bearer {token}", "Accept": "application/json"}, params)
        return json.loads(txt) if txt.strip() else {}
    except urllib.error.HTTPError as e:
        if e.code in (204, 404):
            return {}
        print(f"Avviso: {path} -> HTTP {e.code}", file=sys.stderr)
        return {}


def num(v):
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def clamp(x, lo=0, hi=100):
    return max(lo, min(hi, x))


def recovery(hrv_last, hrv_ref, sleep_score, bb_wake):
    """Recupero 0-100: media di sonno, Body Battery al risveglio e HRV rispetto alla tua media."""
    parts = []
    if hrv_last and hrv_ref:
        parts.append(clamp((hrv_last / hrv_ref - 0.8) / 0.3 * 100))
    if sleep_score is not None:
        parts.append(clamp(sleep_score))
    if bb_wake is not None:
        parts.append(clamp(bb_wake))
    return round(sum(parts) / len(parts)) if parts else None


def read_day(token, d):
    ds = d.isoformat()
    summary = get_json(token, "/usersummary-service/usersummary/daily", {"calendarDate": ds}) or {}
    sleep = get_json(token, "/sleep-service/sleep/dailySleep", {"date": ds}) or {}
    sleep = sleep.get("dailySleepDTO", sleep) if isinstance(sleep, dict) else {}
    hrv = get_json(token, f"/hrv-service/hrv/{ds}") or {}
    hrv = hrv.get("hrvSummary", {}) if isinstance(hrv, dict) else {}

    score = num(((sleep.get("sleepScores") or {}).get("overall") or {}).get("value"))
    base = hrv.get("baseline") or {}
    low, high = num(base.get("balancedLow")), num(base.get("balancedUpper"))
    hrv_last, hrv_week = num(hrv.get("lastNightAvg")), num(hrv.get("weeklyAvg"))
    bb_wake = num(summary.get("bodyBatteryAtWakeTime"))
    return {
        "d": ds,
        "steps": num(summary.get("totalSteps")),
        "stepGoal": num(summary.get("dailyStepGoal")),
        "rhr": num(summary.get("restingHeartRate")),
        "stress": num(summary.get("averageStressLevel")),
        "bbWake": bb_wake,
        "bbHigh": num(summary.get("bodyBatteryHighestValue")),
        "bbLow": num(summary.get("bodyBatteryLowestValue")),
        "bbNow": num(summary.get("bodyBatteryMostRecentValue")),
        "kcal": num(summary.get("activeKilocalories")),
        "km": round(summary["totalDistanceMeters"] / 1000, 2) if num(summary.get("totalDistanceMeters")) else None,
        "sleepSec": num(sleep.get("sleepTimeSeconds")),
        "sleepScore": score,
        "deep": num(sleep.get("deepSleepSeconds")),
        "light": num(sleep.get("lightSleepSeconds")),
        "rem": num(sleep.get("remSleepSeconds")),
        "awake": num(sleep.get("awakeSleepSeconds")),
        "sleepStart": num(sleep.get("sleepStartTimestampLocal")),
        "sleepEnd": num(sleep.get("sleepEndTimestampLocal")),
        "hrv": hrv_last,
        "hrvWeek": hrv_week,
        "hrvLow": low,
        "hrvHigh": high,
        "hrvStatus": hrv.get("status"),
        "rec": recovery(hrv_last, hrv_week or ((low + high) / 2 if low and high else None), score, bb_wake),
    }


def main():
    key = os.environ.get("GARMIN_API_KEY", "").strip()
    if not key:
        sys.exit("Manca il Secret GARMIN_API_KEY.")
    token = get_token(key)

    old = {}
    if os.path.exists(OUT):
        with open(OUT, encoding="utf-8") as f:
            old = json.load(f)
    days = {d["d"]: d for d in old.get("days", [])}

    today = datetime.now(TZ).date()
    # Al primo avvio legge 7 giorni, poi solo oggi e ieri.
    span = 2 if len(days) >= 6 else 7
    for i in range(span):
        d = today - timedelta(days=i)
        days[d.isoformat()] = read_day(token, d)

    keep = sorted(days.values(), key=lambda x: x["d"])[-KEEP_DAYS:]
    new = {"v": 1, "tz": "Europe/Rome", "today": today.isoformat(), "days": keep}

    old_cmp = {k: v for k, v in old.items() if k != "updated"}
    if old_cmp == new:
        print("Nessun dato nuovo.")
        return
    new["updated"] = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(new, f, ensure_ascii=False, separators=(",", ":"))
    print("data.json aggiornato.")


if __name__ == "__main__":
    main()
