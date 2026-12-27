#!/usr/bin/env python3
"""check_passes.py
Lists every ISS pass in the next 48 hours and says whether it can be seen.
Uses exactly the same calculation as iss_tracker.py. Needs no hardware.

Usage:
  python3 check_passes.py                    # detect location automatically
  python3 check_passes.py 43.26 -79.87       # use this latitude and longitude
"""

import sys
from datetime import datetime, timezone

import iss_passes as ip

HOURS = 48


def main():
    if len(sys.argv) == 3:
        latitude, longitude = float(sys.argv[1]), float(sys.argv[2])
    elif len(sys.argv) == 1:
        latitude, longitude, _ = ip.get_location()
    else:
        sys.exit(__doc__)

    ts = ip.load.timescale()
    eph = ip.load_ephemeris()
    iss = ip.get_iss(ts)
    observer = ip.make_observer(latitude, longitude)
    now = datetime.now(timezone.utc)

    print(f"\nISS passes in the next {HOURS} hours "
          f"(above {ip.MIN_ELEVATION:.0f} degrees):\n")
    total = seen = 0
    for rise, _, visible in ip.find_passes(iss, observer, ts, eph, now, HOURS):
        total += 1
        if visible:
            seen += 1
            print(f"  VISIBLE      {ip.describe(visible)}")
        else:
            local = rise.utc_datetime().astimezone()
            print(f"  not visible  {local.strftime('%Y-%m-%d %H:%M:%S %Z')} "
                  "(daylight, or ISS in Earth's shadow)")
    print(f"\n{seen} of {total} passes can be seen.")


if __name__ == "__main__":
    main()
