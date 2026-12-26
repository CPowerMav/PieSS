#!/usr/bin/env python3
"""iss_tracker.py
Main program for tracking the ISS and raising a flag with LEDs and a servo.

Features:
- Automatic IP-based location detection
- Only alerts for passes that can actually be seen (see iss_passes.py)
- Direction LEDs
- Progressive LED alerts with accelerating blink patterns
- Servo movement with torque hold
- Automatic TLE caching

Visibility settings such as MIN_ELEVATION are in iss_passes.py.
"""

import os
import signal
import sys
import time
from datetime import datetime, timedelta, timezone

# Drive the LEDs through pigpiod, like the servo. Must be set before gpiozero
# is imported.
os.environ.setdefault("GPIOZERO_PIN_FACTORY", "pigpio")

import pigpio
from gpiozero import LED

import iss_passes as ip

# ----------------------------
# CONFIGURATION
# ----------------------------

# Servo GPIO configuration
SERVO_PIN = 16
SERVO_UP = 530
SERVO_DOWN = 1530

# LED GPIO pins
LED_30M_PIN = 22  # Red: 30-minute alert
LED_10M_PIN = 27  # Yellow: 10-minute alert
LED_5M_PIN = 17   # Green: 5-minute alert

LED_N_PIN = 5     # Green: North direction
LED_E_PIN = 6     # Red: East direction
LED_S_PIN = 13    # Yellow: South direction
LED_W_PIN = 12    # Red: West direction

COUNTDOWN_SECONDS = 1800   # Start the LED countdown 30 minutes ahead
RAISE_FLAG_SECONDS = 60    # Raise the flag this long before the pass
RECALCULATE_SECONDS = 3600 # Refresh the prediction this often while waiting

# Countdown steps: (seconds remaining at the END of the step, LED, blink cycle
# in seconds, log message). Must run from the longest time to the shortest.
COUNTDOWN = [
    (1500, "30m", 4.0, "30-minute alert (very slow blink)"),
    (1200, "30m", 3.0, "25-minute alert (slow blink)"),
    (900,  "30m", 2.0, "20-minute alert (medium blink)"),
    (600,  "30m", 1.0, "15-minute alert (fast blink)"),
    (480,  "10m", 3.0, "10-minute alert (slow blink)"),
    (360,  "10m", 2.0, "8-minute alert (medium blink)"),
    (300,  "10m", 1.0, "6-minute alert (fast blink)"),
    (180,  "5m",  2.0, "5-minute alert (medium blink)"),
    (60,   "5m",  1.0, "3-minute alert (fast blink)"),
    (0,    "5m",  0.5, "1-minute alert (rapid blink)"),
]

# ----------------------------
# HARDWARE SETUP
# ----------------------------

pi = pigpio.pi()
if not pi.connected:
    raise RuntimeError(
        "Could not connect to pigpiod. Run 'sudo systemctl start pigpiod'.")

alert_leds = {
    "30m": LED(LED_30M_PIN),
    "10m": LED(LED_10M_PIN),
    "5m": LED(LED_5M_PIN),
}
direction_leds = {
    "North": LED(LED_N_PIN),
    "West": LED(LED_W_PIN),
    "South": LED(LED_S_PIN),
    "East": LED(LED_E_PIN),
}


# ----------------------------
# HELPER FUNCTIONS
# ----------------------------

def utc_now():
    return datetime.now(timezone.utc)


def seconds_until(moment):
    return (moment - utc_now()).total_seconds()


def sleep_until(moment):
    """Sleep in short steps so a clock correction can't make us oversleep.

    The Pi has no battery-backed clock, so its time can jump when it syncs.
    """
    while (remaining := seconds_until(moment)) > 0:
        time.sleep(min(remaining, 30))


def set_servo(position, hold_torque=True):
    """Move servo to a given pulse-width position.

    If hold_torque is False, the pulse is released after 1s so the servo
    is not powered continuously (less heat / noise).
    """
    pi.set_servo_pulsewidth(SERVO_PIN, position)
    if not hold_torque:
        time.sleep(1)
        pi.set_servo_pulsewidth(SERVO_PIN, 0)


def reset_leds():
    """Turn off all LEDs."""
    for led in (*alert_leds.values(), *direction_leds.values()):
        led.off()


def reset_hardware():
    """LEDs off, flag down."""
    reset_leds()
    set_servo(SERVO_DOWN, hold_torque=False)


def azimuth_to_led(azimuth):
    """Pick the direction LED: North is 315-45 degrees, East 45-135, etc."""
    return ["North", "East", "South", "West"][int((azimuth % 360 + 45) // 90) % 4]


def update_direction_leds(azimuth):
    """Light only the LED facing the ISS."""
    wanted = azimuth_to_led(azimuth)
    for name, led in direction_leds.items():
        if name == wanted:
            led.on()
        else:
            led.off()


def test_hardware():
    """Run a quick hardware test on startup to verify all components."""
    print("Running hardware self-test...")
    names = {"30m": "30-min", "10m": "10-min", "5m": "5-min"}
    items = list(direction_leds.items())
    items += [(names[key], led) for key, led in alert_leds.items()]
    for name, led in items:
        print(f"  Testing {name} LED...")
        led.on()
        time.sleep(0.5)
        led.off()
        time.sleep(0.2)
    print("  Testing servo UP and DOWN...")
    set_servo(SERVO_UP, hold_torque=False)
    time.sleep(1)
    set_servo(SERVO_DOWN, hold_torque=False)
    time.sleep(1)
    print("Hardware self-test finished. Check by eye that everything moved.")


# ----------------------------
# PASS SEQUENCE
# ----------------------------

def countdown(start):
    """Blink the alert LEDs until the pass starts, raising the flag near the end."""
    flag_up = False
    for step_end, led_name, cycle, message in COUNTDOWN:
        if seconds_until(start) <= step_end:
            continue  # Already past this step (e.g. started late)
        print(message)
        led = alert_leds[led_name]
        while (remaining := seconds_until(start)) > step_end:
            if remaining <= RAISE_FLAG_SECONDS and not flag_up:
                print("Raising flag")
                set_servo(SERVO_UP)
                flag_up = True
            # On for the first half of each cycle, off for the second half
            if remaining % cycle >= cycle / 2:
                led.on()
            else:
                led.off()
            time.sleep(0.05)
        led.off()
    set_servo(SERVO_UP)  # Also covers starting after the countdown was over


def show_pass(iss, observer, ts, end):
    """Point the direction LEDs at the ISS until it can't be seen any more."""
    print("Pass in progress - showing direction")
    while seconds_until(end) > 0:
        _, azimuth, _ = (iss - observer).at(ts.now()).altaz()
        update_direction_leds(azimuth.degrees)
        time.sleep(0.5)


# ----------------------------
# MAIN LOOP
# ----------------------------

def track(observer, ts, eph):
    """Wait for one visible pass and signal it, or return early to recalculate."""
    iss = ip.get_iss(ts)
    upcoming = ip.next_visible_pass(iss, observer, ts, eph, utc_now())

    if upcoming is None:
        print("No visible pass in next 24h, checking again in 1 hour.")
        sleep_until(utc_now() + timedelta(seconds=RECALCULATE_SECONDS))
        return

    wait = max(0, int(seconds_until(upcoming.start)))
    print(f"Next visible pass: {ip.describe(upcoming)}, starts in "
          f"{wait // 3600}h {wait % 3600 // 60}m {wait % 60}s")

    if wait > COUNTDOWN_SECONDS + RECALCULATE_SECONDS:
        sleep_until(utc_now() + timedelta(seconds=RECALCULATE_SECONDS))
        return

    sleep_until(upcoming.start - timedelta(seconds=COUNTDOWN_SECONDS))
    countdown(upcoming.start)
    show_pass(iss, observer, ts, upcoming.end)
    print("Pass complete, lowering flag.")
    reset_hardware()


def main():
    print("--- Starting ISS Tracker ---")
    reset_hardware()
    test_hardware()

    ts = ip.load.timescale()
    eph = None
    detected = False
    while True:
        try:
            if eph is None:
                eph = ip.load_ephemeris()
            if not detected:
                latitude, longitude, detected = ip.get_location()
                observer = ip.make_observer(latitude, longitude)
            track(observer, ts, eph)
        except Exception as exc:
            print(f"Error: {exc}. Trying again in 1 minute.")
            reset_hardware()
            time.sleep(60)


if __name__ == "__main__":
    # systemd stops services with SIGTERM. Turn it into a normal exit so the
    # flag is lowered and the LEDs are switched off.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    try:
        main()
    except KeyboardInterrupt:
        pass
    finally:
        reset_hardware()
        pi.stop()
        print("Stopped, hardware reset.")
