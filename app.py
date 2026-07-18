"""
GPS tracker for Raspberry Pi + USB GPS dongle.

Background thread polls gpsd for position fixes, keeps the latest fix in
memory, and logs every fix to a local SQLite database. Flask serves a
single-page live map (Leaflet) plus a small JSON API.

Run directly for testing:
    python3 app.py

In production this is started via the gps-tracker.service systemd unit
(see SETUP.md).
"""
import sqlite3
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

from flask import Flask, jsonify, render_template

try:
    from gps import gps, WATCH_ENABLE, WATCH_NEWSTYLE
except ImportError:
    gps = None  # allows the module to be imported/tested off-Pi

DB_PATH = Path(__file__).parent / "tracker.db"
POLL_INTERVAL_S = 1.0          # how often we check gpsd for a new fix
LOG_MIN_INTERVAL_S = 2.0       # minimum time between rows written to the DB
TRACK_HISTORY_LIMIT = 2000     # points returned to the map for the trail

# Smoothing: GPS jitter (a few meters) is most noticeable standing still or
# crawling, and smoothing it out would just add lag when actually moving
# fast. So smooth harder at low speed, and ease off as speed increases.
SMOOTH_SPEED_LOW_MS = 0.5      # below this: heaviest smoothing
SMOOTH_SPEED_HIGH_MS = 3.0     # above this: smoothing off, raw fix
SMOOTH_ALPHA_MIN = 0.15        # weight given to new fix when nearly stationary

app = Flask(__name__)

# Latest known fix, shared between the poller thread and Flask request threads.
latest_fix = {
    "lat": None,
    "lon": None,
    "alt": None,
    "speed": None,
    "track": None,
    "mode": 0,       # gpsd fix mode: 0/1 = no fix, 2 = 2D, 3 = 3D
    "sats": None,
    "eph": None,     # estimated horizontal position error (meters)
    "timestamp": None,
}
latest_fix_lock = threading.Lock()


def init_db():
    con = sqlite3.connect(DB_PATH)
    con.execute(
        """
        CREATE TABLE IF NOT EXISTS fixes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ts TEXT NOT NULL,
            lat REAL NOT NULL,
            lon REAL NOT NULL,
            alt REAL,
            speed REAL,
            track REAL,
            sats INTEGER,
            eph REAL,
            mode INTEGER
        )
        """
    )
    con.commit()
    con.close()


def log_fix(fix):
    con = sqlite3.connect(DB_PATH)
    con.execute(
        "INSERT INTO fixes (ts, lat, lon, alt, speed, track, sats, eph, mode) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            fix["timestamp"],
            fix["lat"],
            fix["lon"],
            fix["alt"],
            fix["speed"],
            fix["track"],
            fix["sats"],
            fix["eph"],
            fix["mode"],
        ),
    )
    con.commit()
    con.close()


def smoothing_alpha(speed):
    """EMA weight for a new fix: small (heavy smoothing) when slow, 1.0 (raw) when fast."""
    if speed is None:
        return SMOOTH_ALPHA_MIN
    if speed <= SMOOTH_SPEED_LOW_MS:
        return SMOOTH_ALPHA_MIN
    if speed >= SMOOTH_SPEED_HIGH_MS:
        return 1.0
    span = SMOOTH_SPEED_HIGH_MS - SMOOTH_SPEED_LOW_MS
    return SMOOTH_ALPHA_MIN + (1.0 - SMOOTH_ALPHA_MIN) * (speed - SMOOTH_SPEED_LOW_MS) / span


def gps_poll_loop():
    """Connect to gpsd and continuously update latest_fix / the DB."""
    session = gps(mode=WATCH_ENABLE | WATCH_NEWSTYLE)
    last_logged = 0.0
    smoothed_lat = None
    smoothed_lon = None

    while True:
        try:
            report = session.next()
        except StopIteration:
            # gpsd restarted or dropped the connection; back off and retry.
            time.sleep(POLL_INTERVAL_S)
            session = gps(mode=WATCH_ENABLE | WATCH_NEWSTYLE)
            continue
        except Exception:
            time.sleep(POLL_INTERVAL_S)
            continue

        if report["class"] == "TPV":
            mode = getattr(report, "mode", 0)
            if mode >= 2 and hasattr(report, "lat") and hasattr(report, "lon"):
                now = time.time()
                speed = getattr(report, "speed", None)

                if smoothed_lat is None:
                    smoothed_lat, smoothed_lon = report.lat, report.lon
                else:
                    alpha = smoothing_alpha(speed)
                    smoothed_lat += alpha * (report.lat - smoothed_lat)
                    smoothed_lon += alpha * (report.lon - smoothed_lon)

                fix = {
                    "lat": smoothed_lat,
                    "lon": smoothed_lon,
                    "alt": getattr(report, "alt", None),
                    "speed": speed,
                    "track": getattr(report, "track", None),
                    "mode": mode,
                    "sats": latest_fix.get("sats"),
                    "eph": getattr(report, "eph", None),
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                }
                with latest_fix_lock:
                    latest_fix.update(fix)

                if now - last_logged >= LOG_MIN_INTERVAL_S:
                    log_fix(fix)
                    last_logged = now

        elif report["class"] == "SKY":
            sats_used = sum(1 for s in getattr(report, "satellites", []) if getattr(s, "used", False))
            with latest_fix_lock:
                latest_fix["sats"] = sats_used


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/position")
def api_position():
    with latest_fix_lock:
        return jsonify(latest_fix)


@app.route("/api/track")
def api_track():
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    rows = con.execute(
        "SELECT ts, lat, lon FROM fixes ORDER BY id DESC LIMIT ?",
        (TRACK_HISTORY_LIMIT,),
    ).fetchall()
    con.close()
    points = [{"ts": r["ts"], "lat": r["lat"], "lon": r["lon"]} for r in reversed(rows)]
    return jsonify(points)


def main():
    init_db()
    if gps is None:
        raise RuntimeError(
            "python3-gps saknas. Installera med: sudo apt install python3-gps gpsd gpsd-clients"
        )
    poller = threading.Thread(target=gps_poll_loop, daemon=True)
    poller.start()
    app.run(host="0.0.0.0", port=5000)


if __name__ == "__main__":
    main()
