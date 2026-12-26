#!/usr/bin/env python3
"""iss_passes.py
Works out when the ISS can actually be seen. Contains no GPIO code, so it can
be run and tested on any computer.

Used by iss_tracker.py (the device) and check_passes.py (the debug tool).

A pass counts as visible while ALL of these are true:
  1. The ISS is above MIN_ELEVATION
  2. The sky is dark (sun below MAX_SUN_ELEVATION at the observer)
  3. The ISS is in sunlight (not inside the Earth's shadow)
"""

import json
import os
import time
from collections import namedtuple
from datetime import timedelta, timezone

import requests
from skyfield.api import EarthSatellite, Loader, wgs84

# ----------------------------
# CONFIGURATION
# ----------------------------

MIN_ELEVATION = 15.0      # Minimum degrees above horizon
MAX_SUN_ELEVATION = -6.0  # Sun must be lower than this (civil twilight)
MIN_VISIBLE_SECONDS = 20  # Ignore glimpses shorter than this

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
TLE_FILE = os.path.join(BASE_DIR, "stations.tle")
LOCATION_FILE = os.path.join(BASE_DIR, "last_location.json")
TLE_URL = "https://celestrak.org/NORAD/elements/gp.php?CATNR=25544&FORMAT=tle"
TLE_REFRESH_HOURS = 12

# Only used if every location provider fails AND no location was ever saved.
DEFAULT_LOCATION = (43.65, -79.38)  # Toronto city centre

HEADERS = {"User-Agent": "PieSS/2.0 (+https://github.com/CPowerMav/PieSS)"}

# start/end are timezone-aware UTC datetimes covering the VISIBLE part only.
VisiblePass = namedtuple("VisiblePass", "start end start_azimuth max_elevation")

load = Loader(BASE_DIR, verbose=False)


# ----------------------------
# DATA SOURCES
# ----------------------------

def load_ephemeris():
    """Sun/Earth positions. Downloads de421.bsp (about 17 MB) the first time."""
    return load("de421.bsp")


def _parse_tle(text, ts):
    """Return the ISS from TLE text. Raises ValueError if it isn't there."""
    lines = [line.rstrip() for line in text.splitlines() if line.strip()]
    for i in range(len(lines) - 1):
        if lines[i].startswith("1 25544") and lines[i + 1].startswith("2 25544"):
            return EarthSatellite(lines[i], lines[i + 1], "ISS (ZARYA)", ts)
    raise ValueError("no ISS data in TLE text")


def _read_cached_tle(ts):
    with open(TLE_FILE, encoding="ascii") as f:
        return _parse_tle(f.read(), ts)


def get_iss(ts):
    """Return the ISS, refreshing the cached orbital data when it is old.

    A download only replaces the cache after it has been checked, so an error
    page from the server can never overwrite good data.
    """
    if os.path.exists(TLE_FILE):
        age_hours = (time.time() - os.path.getmtime(TLE_FILE)) / 3600
        if 0 <= age_hours < TLE_REFRESH_HOURS:
            try:
                return _read_cached_tle(ts)
            except ValueError:
                print("Cached TLE file is damaged, downloading a new one.")

    try:
        resp = requests.get(TLE_URL, headers=HEADERS, timeout=15)
        resp.raise_for_status()
        iss = _parse_tle(resp.text, ts)
        tmp = TLE_FILE + ".tmp"
        with open(tmp, "w", encoding="ascii") as f:
            f.write(resp.text)
        os.replace(tmp, TLE_FILE)
        return iss
    except Exception as exc:
        if not os.path.exists(TLE_FILE):
            raise
        print(f"TLE download failed ({exc}). Using cached TLE file.")
        return _read_cached_tle(ts)


def get_location():
    """Return (latitude, longitude, detected) from IP geolocation.

    Falls back to the last location that worked, then to DEFAULT_LOCATION.
    detected is False for a fallback, so the caller knows to try again later.
    """
    providers = [
        ("ipapi", "https://ipapi.co/json/",
         lambda d: (d["latitude"], d["longitude"])),
        ("ipinfo", "https://ipinfo.io/json",
         lambda d: d["loc"].split(",")),
        ("ifconfig", "https://ifconfig.co/json",
         lambda d: (d["latitude"], d["longitude"])),
    ]

    for name, url, extract in providers:
        try:
            resp = requests.get(url, headers=HEADERS, timeout=5)
            resp.raise_for_status()
            lat, lon = (float(value) for value in extract(resp.json()))
        except Exception as exc:
            print(f"Location provider {name} failed ({exc})")
            continue

        print(f"Detected location via {name}: {lat:.4f}, {lon:.4f}")
        try:
            with open(LOCATION_FILE, "w", encoding="ascii") as f:
                json.dump([lat, lon], f)
        except OSError as exc:
            print(f"Could not save location ({exc})")
        return lat, lon, True

    try:
        with open(LOCATION_FILE, encoding="ascii") as f:
            lat, lon = (float(value) for value in json.load(f))
        print(f"Using last known location: {lat:.4f}, {lon:.4f}")
        return lat, lon, False
    except (OSError, ValueError, TypeError):
        print("No location available, using the default location.")
        return (*DEFAULT_LOCATION, False)


# ----------------------------
# PASS CALCULATION
# ----------------------------

def find_passes(iss, observer, ts, eph, start, hours=24):
    """Yield (rise, set, visible) for each pass above MIN_ELEVATION.

    rise/set are Skyfield times. visible is a VisiblePass, or None when the
    pass can't be seen (daylight, or the ISS is in the Earth's shadow).
    """
    # Look slightly past the end so the last pass isn't cut in half.
    t0 = ts.from_datetime(start)
    t1 = ts.from_datetime(start + timedelta(hours=hours, minutes=20))
    times, events = iss.find_events(
        observer, t0, t1, altitude_degrees=MIN_ELEVATION)

    rise = None
    for t, event in zip(times, events):
        if event == 0:                          # rises above MIN_ELEVATION
            rise = t
        elif event == 2 and rise is not None:   # drops below it again
            yield rise, t, _visible_part(iss, observer, ts, eph, rise, t)
            rise = None


def _visible_part(iss, observer, ts, eph, rise, set_):
    """Return the longest stretch of a pass that can be seen, or None."""
    seconds = (set_ - rise) * 86400.0
    t = ts.linspace(rise, set_, max(2, int(seconds / 2) + 1))  # every ~2 s

    sun_alt = (eph["earth"] + observer).at(t).observe(eph["sun"]) \
        .apparent().altaz()[0].degrees
    visible = (sun_alt < MAX_SUN_ELEVATION) & iss.at(t).is_sunlit(eph)

    best = None
    first = None
    for i, seen in enumerate(list(visible) + [False]):
        if seen and first is None:
            first = i
        elif not seen and first is not None:
            if best is None or (i - 1 - first) > (best[1] - best[0]):
                best = (first, i - 1)
            first = None
    if best is None:
        return None

    first, last = best
    start = t[first].utc_datetime()
    end = t[last].utc_datetime()
    if (end - start).total_seconds() < MIN_VISIBLE_SECONDS:
        return None

    alt, az, _ = (iss - observer).at(t).altaz()
    return VisiblePass(start, end, float(az.degrees[first]),
                       float(alt.degrees[first:last + 1].max()))


def next_visible_pass(iss, observer, ts, eph, now, hours=24):
    """Return the next VisiblePass after now, or None."""
    for _, _, visible in find_passes(iss, observer, ts, eph, now, hours):
        if visible is not None:
            return visible
    return None


def make_observer(latitude, longitude):
    return wgs84.latlon(latitude, longitude)


def azimuth_to_direction(azimuth):
    """Convert degrees to a compass name, e.g. 205 -> 'SSW (205 deg)'."""
    names = ["N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE",
             "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW"]
    return f"{names[int((azimuth % 360) / 22.5 + 0.5) % 16]} ({azimuth:.0f} deg)"


def describe(visible):
    """One-line summary in UTC and the Pi's own time zone."""
    fmt = "%Y-%m-%d %H:%M:%S"
    local = visible.start.astimezone()
    return (
        f"{visible.start.astimezone(timezone.utc).strftime(fmt)} UTC / "
        f"{local.strftime(fmt)} {local.tzname()}, "
        f"visible for {(visible.end - visible.start).total_seconds():.0f}s, "
        f"look {azimuth_to_direction(visible.start_azimuth)}, "
        f"max elevation {visible.max_elevation:.0f} deg"
    )
