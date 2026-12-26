# Sudoers rules for the PieSS WiFi portal (this is a sudoers file, not a script).
# Installed to /etc/sudoers.d/piess-sudoers by piess_installer.sh
# These are exactly the commands wifi_portal.py runs.

piess ALL=(root) NOPASSWD: /usr/bin/systemctl start hostapd
piess ALL=(root) NOPASSWD: /usr/bin/systemctl stop hostapd
piess ALL=(root) NOPASSWD: /usr/bin/systemctl start dnsmasq
piess ALL=(root) NOPASSWD: /usr/bin/systemctl stop dnsmasq
piess ALL=(root) NOPASSWD: /usr/bin/systemctl --no-block restart boot_decider.service
piess ALL=(root) NOPASSWD: /usr/bin/nmcli
piess ALL=(root) NOPASSWD: /usr/sbin/ip addr add 192.168.4.1/24 dev wlan0
piess ALL=(root) NOPASSWD: /usr/sbin/ip addr del 192.168.4.1/24 dev wlan0
