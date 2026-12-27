#!/usr/bin/env bash
# PieSS Boot Mode Decider
# Starts the ISS tracker when there is a network, or the WiFi setup portal when
# there isn't. The status LEDs in setup mode are handled by wifi_portal.py.

set -e

log() { echo "[boot_decider] $1"; }

if [[ $EUID -ne 0 ]]; then
    log "ERROR: must be run as root"
    exit 1
fi

connectivity() { nmcli -t -f CONNECTIVITY general 2>/dev/null || echo unknown; }

# Give a known WiFi network time to appear. After a power cut a router can take
# longer to start than the Pi does.
MAX_WAIT=20
if nmcli -t -f TYPE connection show 2>/dev/null | grep -q wireless; then
    MAX_WAIT=90
fi

log "Waiting up to ${MAX_WAIT}s for a network..."
while [[ "$(connectivity)" != "full" && $SECONDS -lt $MAX_WAIT ]]; do
    sleep 2
done
STATUS=$(connectivity)
log "Network status: $STATUS"

if [[ "$STATUS" == "full" || "$STATUS" == "limited" ]]; then
    log "Network available - starting ISS tracker"
    systemctl stop wifi_portal hostapd dnsmasq 2>/dev/null || true
    systemctl start iss_tracker.service
else
    log "No network - starting WiFi configuration portal"
    systemctl stop iss_tracker 2>/dev/null || true
    nmcli radio wifi on

    # List nearby networks now, while the radio is free. The portal shows this
    # list straight away, so most users never need to scan.
    sleep 3
    timeout 30 nmcli -t -f IN-USE,SSID,SIGNAL,SECURITY dev wifi list \
        ifname wlan0 --rescan yes > /run/piess-networks || true
    log "Found $(wc -l < /run/piess-networks) access points nearby"

    # wlan0 needs its address before dnsmasq and hostapd start
    ip link set wlan0 down 2>/dev/null || true
    ip addr flush dev wlan0 2>/dev/null || true
    ip addr add 192.168.4.1/24 dev wlan0
    ip link set wlan0 up
    sleep 1

    systemctl start dnsmasq
    sleep 2
    systemctl start hostapd
    sleep 2
    systemctl start wifi_portal
    log "WiFi portal started at http://192.168.4.1:8080"
fi

log "Boot decision complete"
