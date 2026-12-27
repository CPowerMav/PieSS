# PieSS - Complete Technical Documentation

**Platform:** Raspberry Pi 3 Model B with Raspberry Pi OS Lite (Trixie)

**Location:** All file paths in this document assume PieSS is installed in `/home/piess/PieSS/`.

---

## Table of Contents

1. [Project Overview](#project-overview)
2. [System Architecture](#system-architecture)
3. [Hardware Setup](#hardware-setup)
4. [Software Installation](#software-installation)
5. [System Services](#system-services)
6. [Configuration Files](#configuration-files)
7. [Application Details](#application-details)
8. [Network Configuration](#network-configuration)
9. [Troubleshooting](#troubleshooting)
10. [Maintenance](#maintenance)
11. [Technical Reference](#technical-reference)
12. [Appendix](#appendix)

---

## Project Overview

### Purpose
PieSS (Portable ISS) is an autonomous device that tracks the International Space Station and provides visual alerts when it's visible overhead at night. The device features a portable WiFi configuration system allowing it to be used anywhere.

### Key Features
- Automatic location detection via IP geolocation
- ISS orbital calculations using Two-Line Element (TLE) data
- Alerts only for passes that can really be seen: dark sky, with the ISS in sunlight
- Progressive LED countdown alerts (30, 10, 5 minutes)
- Servo-controlled flag raising mechanism
- Real-time directional LEDs showing where to look
- Portable WiFi configuration portal
- Hardware self-test on startup
- Keeps working from saved data if a download fails

### Operating Modes

#### Mode 1: ISS Tracker (Normal Operation)
When internet connectivity is available:
- Detects geographic location automatically
- Downloads ISS orbital data from CelesTrak
- Calculates which passes can be seen
- Provides visual alerts and raises flag during passes

#### Mode 2: WiFi Configuration Portal
When no internet connectivity is available:
- Creates WiFi access point "PieSS-Setup"
- Hosts web configuration interface at 192.168.4.1:8080
- Allows user to scan and connect to WiFi networks
- Starts ISS Tracker mode automatically once connected

### LED Status Indicators

PieSS uses LEDs to indicate system status in addition to ISS tracking:

#### Access Point Mode Indicator
When PieSS cannot connect to WiFi and enters AP configuration mode:
- **Red 30-minute alert LED blinks** (GPIO 22)
- Pattern: 0.5 seconds on, 0.5 seconds off
- Indicates: System needs WiFi configuration
- Automatically stops when successfully connected to WiFi

#### Network Scanning Animation
While the portal is scanning for networks or connecting to one:
- **Circular LED animation**: North -> East -> South -> West
- Each LED illuminates for 0.125 seconds
- Pattern repeats until the scan or connection attempt is finished
- Creates a "radar scanning" visual effect
- Indicates: PieSS is busy and the PieSS-Setup network is temporarily off

---

## System Architecture

### Boot Sequence

```
Power On
    |
Raspberry Pi Boot
    |
NetworkManager and pigpiod start
    |
boot_decider.service starts
    |
[Wait for a network: up to 90 s if a WiFi network is saved, otherwise 20 s]
    |
    +---> [Network found] -> Start iss_tracker.service
    |                        +-> ISS Tracker Mode
    |
    +---> [No network] -> List nearby WiFi networks
                       -> Configure wlan0 (192.168.4.1)
                       -> Start dnsmasq.service
                       -> Start hostapd.service
                       -> Start wifi_portal.service
                       +-> WiFi Configuration Mode
                              |
                              +-> [User connects PieSS to WiFi]
                                  -> boot_decider.service runs again
                                  +-> ISS Tracker Mode
```

The wait ends as soon as a network is found. The longer wait gives a router time to start after a power cut.

### Service Dependencies

```
boot_decider.service (enabled, runs at every boot)
    +- Uses: NetworkManager.service
    +- Starts one of:
        +- iss_tracker.service
        |   +- Requires: pigpiod.service
        |
        +- WiFi Portal Stack
            +- dnsmasq.service
            +- hostapd.service
            +- wifi_portal.service
                +- Wants: pigpiod.service (status LEDs)
```

### File Structure

```
/home/piess/PieSS/
+-- iss_tracker.py              # Main application: LEDs, servo and timing
+-- iss_passes.py               # Pass and visibility calculations
+-- wifi_portal.py              # WiFi configuration web server
+-- boot_decider.sh             # Boot mode decision script
+-- hardware_test.py            # Hardware testing utility
+-- check_passes.py             # Debug utility for pass calculation
+-- piess_installer.sh          # Automated installation script
+-- requirements.txt            # Python dependencies
+-- venv/                       # Python virtual environment
+-- conf/
|   +-- hostapd.conf            # WiFi AP configuration
|   +-- dnsmasq.conf            # DHCP server configuration
|   +-- sudoers_config.sh       # Sudo permission rules
+-- services/
|   +-- boot_decider.service    # Boot orchestrator
|   +-- iss_tracker.service     # ISS tracker daemon
|   +-- wifi_portal.service     # WiFi portal daemon
|   +-- pigpiod.service         # GPIO daemon
+-- templates/
|   +-- wifi_portal.html        # Main configuration page
|   +-- wifi_result.html        # Connection result page
|   +-- logo.png                # PieSS logo
+-- assets/                     # Logo source file
|   +-- stl/                    # 3D models and sliced files for the flag
|   +-- orca/                   # Orca Slicer project for the flag
+-- documentation/
|   +-- PieSS_Full_Documentation.md
|   +-- PieSS_Full_Documentation.pdf
|   +-- PieSS_PinBlockLayout.pdf
|   +-- PieSS_Quick_Start_Guide.pdf  # Printable WiFi setup guide
+-- stations.tle                # Cached ISS orbital data (auto-generated)
+-- last_location.json          # Last detected location (auto-generated)
+-- de421.bsp                   # Sun ephemeris data (auto-downloaded)

/etc/systemd/system/
+-- boot_decider.service        # Boot orchestrator
+-- iss_tracker.service         # ISS tracker daemon
+-- wifi_portal.service         # WiFi portal daemon
+-- pigpiod.service             # GPIO daemon

/etc/
+-- hostapd/hostapd.conf        # WiFi AP configuration
+-- dnsmasq.conf                # DHCP server configuration
+-- sudoers.d/piess-sudoers     # Sudo permissions for piess user

/var/log/
+-- piess-portal.log            # WiFi portal logs
+-- piess-install.log           # Installation log
```

---

## Hardware Setup

### Bill of Materials

| Component | Quantity | Specifications | Purpose |
|-----------|----------|----------------|---------|
| Raspberry Pi 3 Model B | 1 | BCM2837, 1GB RAM | Main controller |
| MicroSD Card | 1 | 8GB minimum, Class 10 | Operating system |
| Power Supply | 1 | 5V 2.5A USB | Power |
| Servo Motor | 1 | 5V, 180 degrees rotation | Flag mechanism |
| Red LED | 1 | 5mm, 20mA | 30-minute alert |
| Yellow LED | 1 | 5mm, 20mA | 10-minute alert |
| Green LED | 1 | 5mm, 20mA | 5-minute alert |
| Green LED | 1 | 5mm, 20mA | North direction |
| Red LEDs | 2 | 5mm, 20mA | East and West directions |
| Yellow LED | 1 | 5mm, 20mA | South direction |
| Resistors | 7 | 220 Ohm | LED current limiting |
| Breadboard | 1 | Half-size | Prototyping |
| Jumper Wires | 20+ | Male-to-female | Connections |

### GPIO Pin Assignments

| GPIO Pin | BCM Number | Component | Color | Function |
|----------|------------|-----------|-------|----------|
| GPIO 5 | BCM 5 | North LED | Green | Direction indicator |
| GPIO 6 | BCM 6 | East LED | Red | Direction indicator |
| GPIO 12 | BCM 12 | West LED | Red | Direction indicator |
| GPIO 13 | BCM 13 | South LED | Yellow | Direction indicator |
| GPIO 16 | BCM 16 | Servo PWM | N/A | Flag control |
| GPIO 17 | BCM 17 | 5-min LED | Green | Alert |
| GPIO 22 | BCM 22 | 30-min LED | Red | Alert |
| GPIO 27 | BCM 27 | 10-min LED | Yellow | Alert |

### Wiring Diagram

```
Raspberry Pi 3B
+-----------------------+
|  5V    (Pin 2)        |---+-> Servo VCC (Red)
|  GPIO5 (Pin 29)       |---+-> North LED (Green) -> 220 Ohm -> GND
|  GPIO6 (Pin 31)       |---+-> East LED (Red) -> 220 Ohm -> GND
|  GPIO12(Pin 32)       |---+-> West LED (Red) -> 220 Ohm -> GND
|  GPIO13(Pin 33)       |---+-> South LED (Yellow) -> 220 Ohm -> GND
|  GPIO16(Pin 36)       |---+-> Servo Signal (Orange/Yellow)
|  GPIO17(Pin 11)       |---+-> 5-min LED (Green) -> 220 Ohm -> GND
|  GPIO22(Pin 15)       |---+-> 30-min LED (Red) -> 220 Ohm -> GND
|  GPIO27(Pin 13)       |---+-> 10-min LED (Yellow) -> 220 Ohm -> GND
|  GND   (Pin 6)        |---+-> All GND connections + Servo GND (Brown/Black)
+-----------------------+
```

### Servo Configuration

**Servo Control:**
- PWM Frequency: 50 Hz (20ms period)
- Pulse Width Range: 530-1530 microseconds
- Position UP: 530 microseconds (flag raised)
- Position DOWN: 1530 microseconds (flag lowered)

**Servo Connection:**
- Brown/Black wire: GND
- Red wire: 5V
- Orange/Yellow wire: GPIO 16 (PWM signal)

### LED Configuration

All LEDs use 220 Ohm current-limiting resistors:
- Forward voltage: ~2.0V (red), ~2.1V (yellow), ~3.0V (green)
- Actual current: about 1.4mA to 5.9mA, depending on color
- GPIO output: 3.3V

**Connection Pattern:**
```
GPIO Pin -> LED Anode (+) -> LED Cathode (-) -> 220 Ohm Resistor -> GND
```

---

## Software Installation

### Automated Installation (Recommended)

PieSS includes an automated installation script that handles the entire setup process.

#### Prerequisites

1. **Raspberry Pi OS Installation**
   - Download: Raspberry Pi OS Lite (64-bit recommended)
   - Use Raspberry Pi Imager to flash microSD card
   - **Important settings in Imager:**
     - Enable SSH
     - Set username: `piess`
     - Set password (your choice)
     - Configure WiFi (optional, for initial setup)
     - Set hostname: `piess`

2. **Boot and Connect**
   ```bash
   # Option 1: SSH using hostname (if mDNS/Bonjour is working)
   ssh piess@piess.local
   
   # Option 2: SSH using IP address
   # Find the IP address in your router's DHCP client list or connected devices
   # Then connect using:
   ssh piess@192.168.1.XXX
   # Replace XXX with the actual last octet of the IP address
   
   # On Windows, you may need to enable mDNS or use the IP address method
   # On macOS/Linux, .local hostnames typically work by default
   ```

#### Installation Steps

```bash
# 1. Clone the repository
cd ~
git clone https://github.com/CPowerMav/PieSS.git

# 2. Navigate to the PieSS folder
cd PieSS

# 3. Run the installer
sudo bash piess_installer.sh

# 4. Reboot when it asks
```

#### What the Installer Does

The `piess_installer.sh` script performs these steps and stops if one fails:

1. Checks that the `piess` user and all project files are present
2. Updates system packages
3. Installs dependencies (Python, build tools, NetworkManager, hostapd, dnsmasq)
4. Installs pigpiod, building it from source when the OS has no pigpio package
5. Creates the Python virtual environment and installs `requirements.txt`
6. Installs and starts the pigpiod service
7. Configures the WiFi access point (hostapd)
8. Configures the DHCP server (dnsmasq)
9. Checks and installs the sudo permission rules
10. Installs the boot_decider, iss_tracker and wifi_portal services
11. Creates the portal log file
12. Sets file ownership
13. Enables boot_decider, which starts the other services when needed
14. Sets the Pi to boot to the command line
15. Checks that pigpiod and the Python packages work

A summary is saved to `/var/log/piess-install.log`.

To use a different setup network name or password, edit `AP_SSID` and `AP_PASSWORD` at the top of the script before running it. The password must be 8 to 63 characters long.

### Updating an Existing PieSS

Use this to update a working PieSS to the latest code from GitHub. The PieSS must be connected to the internet.

```bash
# 1. Back up the current version
cp -r ~/PieSS ~/PieSS_backup

# 2. Stop the tracker
sudo systemctl stop iss_tracker

# 3. Get the latest code (replaces local changes to project files)
cd ~/PieSS
git fetch origin
git reset --hard origin/master

# 4. Install the updated services and sudo rules
sudo cp services/boot_decider.service services/iss_tracker.service services/wifi_portal.service /etc/systemd/system/
sudo visudo -cf conf/sudoers_config.sh && sudo install -m 0440 -o root -g root conf/sudoers_config.sh /etc/sudoers.d/piess-sudoers
sudo systemctl daemon-reload
sudo systemctl disable iss_tracker

# 5. Restart
sudo reboot
```

The existing pigpiod service, hostapd settings and saved WiFi networks are left as they are.

### Manual Installation

If you prefer to install manually or need to troubleshoot:

#### 1. Install System Packages

```bash
# Update package lists
sudo apt update
sudo apt upgrade -y

# Install required packages
sudo apt install -y \
    python3-pip \
    python3-venv \
    python3-dev \
    build-essential \
    network-manager \
    hostapd \
    dnsmasq \
    git
```

Install pigpiod. On Raspberry Pi OS Bookworm:

```bash
sudo apt install -y pigpio
```

Raspberry Pi OS Trixie has no pigpio package, so build it from source:

```bash
cd ~
git clone --depth 1 --branch v79 https://github.com/joan2937/pigpio.git pigpio-src
cd pigpio-src
make pigpiod pigs
sudo install -m 0755 libpigpio.so.1 /usr/local/lib/
sudo install -m 0755 pigpiod pigs /usr/local/bin/
sudo ldconfig
```

#### 2. Clone Repository

```bash
cd ~
git clone https://github.com/CPowerMav/PieSS.git
cd PieSS
```

#### 3. Create Virtual Environment

```bash
# Create venv
python3 -m venv venv

# Activate venv
source venv/bin/activate

# Install Python packages
pip install -r requirements.txt
```

#### 4. Configure Services

```bash
# Copy service files
sudo cp services/boot_decider.service /etc/systemd/system/
sudo cp services/iss_tracker.service /etc/systemd/system/
sudo cp services/wifi_portal.service /etc/systemd/system/

# Copy the pigpiod service, using the path where pigpiod is installed
sed "s|^ExecStart=.*|ExecStart=$(command -v pigpiod) -l|" services/pigpiod.service | sudo tee /etc/systemd/system/pigpiod.service

# Copy configuration files
sudo cp conf/hostapd.conf /etc/hostapd/hostapd.conf
sudo chmod 600 /etc/hostapd/hostapd.conf
sudo cp conf/dnsmasq.conf /etc/dnsmasq.conf

# Check and install the sudo permission rules
sudo visudo -cf conf/sudoers_config.sh
sudo install -m 0440 -o root -g root conf/sudoers_config.sh /etc/sudoers.d/piess-sudoers

# Create the portal log file
sudo touch /var/log/piess-portal.log
sudo chown piess:piess /var/log/piess-portal.log

# Reload systemd
sudo systemctl daemon-reload
```

#### 5. Enable Services

```bash
# Enable the boot orchestrator and GPIO daemon
sudo systemctl enable boot_decider.service
sudo systemctl enable --now pigpiod.service

# boot_decider starts these when they are needed
sudo systemctl unmask hostapd
sudo systemctl disable --now hostapd dnsmasq
sudo systemctl disable iss_tracker wifi_portal
```

#### 6. Verify Installation

```bash
# Check service files
systemctl list-unit-files boot_decider.service iss_tracker.service wifi_portal.service pigpiod.service

# Check sudo permissions
sudo -l -U piess

# Test the Python environment
cd ~/PieSS
venv/bin/python3 -c "import flask, pigpio, gpiozero, iss_passes; print('OK')"
```

#### 7. Reboot

```bash
sudo reboot
```

### Python Dependencies

`requirements.txt` lists the packages installed in the virtual environment:

```
flask==3.0.0        # Web server for the WiFi portal
skyfield==1.48      # Satellite and sun positions
requests==2.31.0    # Downloads orbital data and location
pigpio==1.78        # Servo control
gpiozero==2.0.1     # LED control
```

### Post-Installation Verification

After reboot, verify the installation:

```bash
# Check boot_decider status
systemctl status boot_decider

# Check if ISS tracker or WiFi portal started
systemctl status iss_tracker
# OR
systemctl status wifi_portal

# View logs
sudo journalctl -u boot_decider -f
sudo journalctl -u iss_tracker -f
```

---

## System Services

### boot_decider.service

**Purpose:** Boot orchestrator that determines which mode to start based on network connectivity.

**Location:** `/etc/systemd/system/boot_decider.service`

**Service File:**
```ini
[Unit]
Description=PieSS Boot Mode Decider
After=network.target NetworkManager.service pigpiod.service
Wants=NetworkManager.service

[Service]
Type=oneshot
ExecStart=/bin/bash /home/piess/PieSS/boot_decider.sh
RemainAfterExit=yes

[Install]
WantedBy=multi-user.target
```

**Script (boot_decider.sh):**

```bash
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
```

**Behavior:**
- Runs at every boot, and again after the portal connects PieSS to WiFi
- Starts the tracker when NetworkManager reports `full` connectivity
- Also starts the tracker for `limited` connectivity (WiFi works but the internet is down) once the wait is over. The tracker keeps retrying until the internet returns.

**Commands:**
```bash
# View status
systemctl status boot_decider

# View logs
sudo journalctl -u boot_decider -b

# Run the decision again
sudo systemctl restart boot_decider
```

### iss_tracker.service

**Purpose:** Main ISS tracking application daemon. Started by boot_decider.

**Location:** `/etc/systemd/system/iss_tracker.service`

**Service File:**
```ini
# Started by boot_decider.service - do not enable this one directly
[Unit]
Description=ISS Tracker
After=pigpiod.service
Requires=pigpiod.service

[Service]
Type=simple
User=piess
WorkingDirectory=/home/piess/PieSS
ExecStart=/home/piess/PieSS/venv/bin/python3 -u /home/piess/PieSS/iss_tracker.py
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
```

When the service is stopped, the flag is lowered and all LEDs are switched off.

**Commands:**
```bash
# Start, stop or restart
sudo systemctl start iss_tracker
sudo systemctl stop iss_tracker
sudo systemctl restart iss_tracker

# View status
systemctl status iss_tracker

# View logs
sudo journalctl -u iss_tracker -f
```

### wifi_portal.service

**Purpose:** WiFi configuration web portal daemon. Started by boot_decider.

**Location:** `/etc/systemd/system/wifi_portal.service`

**Service File:**
```ini
# Started by boot_decider.service - do not enable this one directly
[Unit]
Description=PieSS WiFi Configuration Portal
# hostapd/dnsmasq are not required here: the portal stops and starts them itself
After=network.target pigpiod.service
Wants=pigpiod.service

[Service]
Type=simple
User=piess
WorkingDirectory=/home/piess/PieSS
ExecStart=/home/piess/PieSS/venv/bin/python3 -u /home/piess/PieSS/wifi_portal.py
Restart=on-failure
RestartSec=5
StandardOutput=append:/var/log/piess-portal.log
StandardError=append:/var/log/piess-portal.log

[Install]
WantedBy=multi-user.target
```

**Commands:**
```bash
# Start, stop or restart
sudo systemctl start wifi_portal
sudo systemctl stop wifi_portal
sudo systemctl restart wifi_portal

# View status
systemctl status wifi_portal

# View logs
tail -f /var/log/piess-portal.log
```

### pigpiod.service

**Purpose:** GPIO daemon that drives the servo and all LEDs.

**Location:** `/etc/systemd/system/pigpiod.service`

**Service File:**
```ini
[Unit]
Description=Pigpio daemon (GPIO and servo control)
After=network.target

[Service]
Type=forking
# -l: accept connections from this Pi only
# piess_installer.sh changes this path if pigpiod was built from source
ExecStart=/usr/bin/pigpiod -l
Restart=on-failure
RestartSec=5

[Install]
WantedBy=multi-user.target
```

**Commands:**
```bash
# Start, stop or restart
sudo systemctl start pigpiod
sudo systemctl stop pigpiod
sudo systemctl restart pigpiod

# View status
systemctl status pigpiod

# View logs
sudo journalctl -u pigpiod -b
```

### Service Management

#### Starting/Stopping Services

```bash
# Start a service
sudo systemctl start <service_name>

# Stop a service
sudo systemctl stop <service_name>

# Restart a service
sudo systemctl restart <service_name>

# View status
systemctl status <service_name>
```

#### Enabling/Disabling Services

```bash
# Enable service (start on boot)
sudo systemctl enable <service_name>

# Disable service (don't start on boot)
sudo systemctl disable <service_name>

# Check if enabled
systemctl is-enabled <service_name>
```

#### Viewing Logs

```bash
# Follow live logs
sudo journalctl -u <service_name> -f

# View last 100 lines
sudo journalctl -u <service_name> -n 100

# View logs since boot
sudo journalctl -u <service_name> -b

# View only errors
sudo journalctl -u <service_name> -p err
```

---

## Configuration Files

### /etc/hostapd/hostapd.conf

**Purpose:** WiFi Access Point configuration.

```ini
# PieSS setup access point. Installed to /etc/hostapd/hostapd.conf
# piess_installer.sh sets ssid and wpa_passphrase from its own settings.
interface=wlan0
driver=nl80211

ssid=PieSS-Setup
hw_mode=g
channel=6
ieee80211n=1
wmm_enabled=1

auth_algs=1
ignore_broadcast_ssid=0

wpa=2
wpa_passphrase=christmas
wpa_key_mgmt=WPA-PSK
rsn_pairwise=CCMP
```

**Configuration Details:**

| Parameter | Value | Description |
|-----------|-------|-------------|
| interface | wlan0 | WiFi interface to use |
| driver | nl80211 | Modern Linux WiFi driver |
| ssid | PieSS-Setup | Network name (visible to users) |
| hw_mode | g | 2.4 GHz band (802.11g) |
| channel | 6 | WiFi channel (1-11) |
| ieee80211n | 1 | Enable 802.11n (faster speeds) |
| wpa | 2 | WPA2 security |
| wpa_passphrase | christmas | Network password |
| wpa_key_mgmt | WPA-PSK | Pre-shared key authentication |
| rsn_pairwise | CCMP | AES encryption |

**Changing Configuration:**

```bash
# Edit configuration
sudo nano /etc/hostapd/hostapd.conf

# Restart to apply (when PieSS is in WiFi Configuration Mode)
sudo systemctl restart hostapd
```

### /etc/dnsmasq.conf

**Purpose:** DHCP server configuration for Access Point mode.

```ini
interface=wlan0
dhcp-range=192.168.4.10,192.168.4.50,255.255.255.0,12h
domain-needed
bogus-priv
```

**Configuration Details:**

| Parameter | Value | Description |
|-----------|-------|-------------|
| interface | wlan0 | Interface to provide DHCP on |
| dhcp-range | 192.168.4.10-50 | IP address pool |
| netmask | 255.255.255.0 | Subnet mask (/24) |
| lease-time | 12h | How long IPs are assigned |
| domain-needed | enabled | Don't forward non-FQDN queries |
| bogus-priv | enabled | Don't forward private IP queries |

**The DHCP Setup:**
- Gateway: 192.168.4.1 (PieSS)
- DNS: 192.168.4.1 (PieSS)
- Range: 192.168.4.10 - 192.168.4.50
- Subnet: 255.255.255.0
- Max clients: 41

**Testing DHCP:**

```bash
# Check if dnsmasq is running
systemctl status dnsmasq

# View DHCP leases
cat /var/lib/misc/dnsmasq.leases
```

### /etc/sudoers.d/piess-sudoers

**Purpose:** Lets the WiFi portal, which runs as the `piess` user, control the network without a password.

**Source file:** `conf/sudoers_config.sh`

```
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
```

**Why These Permissions:**

- `systemctl start/stop` commands: Turn the access point off for scanning and back on
- `systemctl restart boot_decider`: Start the ISS tracker after connecting to WiFi
- `nmcli`: Scan for and connect to WiFi networks
- `ip`: Set or remove the access point address

**Verification:**

```bash
# Check that the rules are valid
sudo visudo -cf /etc/sudoers.d/piess-sudoers

# List permissions for the piess user
sudo -l -U piess
```

---

## Application Details

### iss_tracker.py

**Purpose:** Main application. Runs the LED countdown, servo flag and direction LEDs. The pass calculations are in `iss_passes.py`.

**Flow:**
1. Lower the flag, switch off the LEDs and run the hardware self-test
2. Load sun position data and detect the location
3. Repeat:
   - Refresh the ISS orbital data if it is more than 12 hours old
   - Find the next visible pass in the next 24 hours
   - Recalculate every hour while waiting
   - Run the LED countdown for the last 30 minutes
   - Raise the flag 1 minute before the ISS becomes visible
   - Show the direction with the LEDs while the ISS is visible
   - Lower the flag when it is no longer visible

If anything fails, the hardware is reset and the tracker tries again after 1 minute.

**Progressive LED Countdown:**

The blink cycle is the time for one complete on and off.

| Time Remaining | LED | Blink Cycle |
|----------------|-----|-------------|
| 30-25 min | Red | 4.0s |
| 25-20 min | Red | 3.0s |
| 20-15 min | Red | 2.0s |
| 15-10 min | Red | 1.0s |
| 10-8 min | Yellow | 3.0s |
| 8-6 min | Yellow | 2.0s |
| 6-5 min | Yellow | 1.0s |
| 5-3 min | Green | 2.0s |
| 3-1 min | Green | 1.0s |
| 1-0 min | Green (flag up) | 0.5s |
| Pass active | Directional | Solid, updates every 0.5s |

**Directional LED Logic:**
- North (Green): 315 to 45 degrees azimuth
- East (Red): 45 to 135 degrees azimuth
- South (Yellow): 135 to 225 degrees azimuth
- West (Red): 225 to 315 degrees azimuth

**Hardware Self-Test:** Each LED lights for 0.5 seconds, then the flag goes up and down. This runs every time the tracker starts.

**Configuration Constants (iss_tracker.py):**
```python
SERVO_UP = 530              # Servo pulse width with the flag raised
SERVO_DOWN = 1530           # Servo pulse width with the flag lowered
COUNTDOWN_SECONDS = 1800    # Start the LED countdown 30 minutes ahead
RAISE_FLAG_SECONDS = 60     # Raise the flag this long before the pass
RECALCULATE_SECONDS = 3600  # Refresh the prediction this often while waiting
```

The `COUNTDOWN` table in the same file sets the LED and blink speed for each step.

### iss_passes.py

**Purpose:** Works out when the ISS can be seen. Shared by `iss_tracker.py` and `check_passes.py`, and runs on any computer.

#### Visibility Rules

A pass counts as visible while all of these are true:
1. The ISS is at least 15 degrees above the horizon
2. The sky is dark: the sun is more than 6 degrees below the horizon
3. The ISS is in sunlight, outside the Earth's shadow

The countdown runs to the moment the ISS becomes visible, which can be partway through a pass as it leaves the Earth's shadow. Glimpses shorter than 20 seconds are ignored.

Most visible passes happen within a few hours of sunset or sunrise. It is normal to have several days in a row with no visible passes.

#### Location Detection
- Tries ipapi.co, ipinfo.io and ifconfig.co in order
- Saves the result in `last_location.json`
- Uses the saved location if every provider fails, then tries again later
- Uses Toronto city centre if no location has ever been saved

#### Orbital Data
- Downloads ISS data from CelesTrak and caches it in `stations.tle`
- Refreshes it every 12 hours
- Checks each download before replacing the cached copy
- Uses the cached copy if a download fails

**Configuration Constants (iss_passes.py):**
```python
MIN_ELEVATION = 15.0      # Minimum degrees above horizon
MAX_SUN_ELEVATION = -6.0  # Sun must be lower than this (civil twilight)
MIN_VISIBLE_SECONDS = 20  # Ignore glimpses shorter than this
TLE_REFRESH_HOURS = 12    # Orbital data refresh interval
```

### wifi_portal.py

**Purpose:** Web-based WiFi configuration interface using Flask, with LED feedback.

**Address:** http://192.168.4.1:8080 (when in WiFi Configuration Mode)

**Status LEDs:**
- Red 30-minute LED blinking (0.5s on, 0.5s off): waiting for the user
- Direction LEDs circling North, East, South, West: scanning or connecting

#### Network List

boot_decider saves a list of nearby networks in `/run/piess-networks` just before the access point starts. The setup page shows this list straight away.

"Refresh list" makes a new scan. The Pi has one WiFi radio, so PieSS-Setup turns off for about 20 seconds while the portal:
1. Stops hostapd and dnsmasq
2. Scans with `nmcli` until no new networks appear
3. Saves the network list, strongest first
4. Starts the access point again

The setup page updates by itself when the phone is back on PieSS-Setup.

#### Connecting

The portal shows a page explaining what to look for, then:
1. Stops the access point
2. Connects with `nmcli`, including to hidden networks typed in by name
3. **If it works:** runs boot_decider again, which starts the ISS tracker
4. **If it fails:** removes the failed network profile, restarts PieSS-Setup and shows the reason on the setup page

#### Web Routes

| Route | Purpose |
|-------|---------|
| GET / | Setup page with the latest network list |
| GET /scan | Starts a scan |
| GET /results | Latest scan results as JSON |
| POST /connect | Starts connecting to the chosen network |
| GET /logo.png | PieSS logo |

**Templates:**
- `wifi_portal.html`: Setup page
- `wifi_result.html`: Connecting and error page

**Log file:** `/var/log/piess-portal.log`

### hardware_test.py

**Purpose:** Standalone hardware testing utility. Repeats until stopped with Ctrl+C.

**Usage:**
```bash
cd ~/PieSS
source venv/bin/activate
sudo systemctl stop iss_tracker
python3 hardware_test.py

# When finished
sudo systemctl start iss_tracker
```

**Test Sequence:**
1. Lights each LED for 1.5 seconds
2. Raises the flag for 2 seconds
3. Lowers the flag for 2 seconds

**Output:**
```
=== PieSS Hardware Test ===
Testing all LEDs and servo in sequence...
Press Ctrl+C to exit

--- Test Cycle 1 ---
Testing: North LED (GPIO 5)... OK
Testing: West LED (GPIO 12)... OK
Testing: South LED (GPIO 13)... OK
Testing: East LED (GPIO 6)... OK
Testing: 30-minute LED - Red (GPIO 22)... OK
Testing: 10-minute LED - Yellow (GPIO 27)... OK
Testing: 5-minute LED - Green (GPIO 17)... OK
Testing: Servo - Flag UP (GPIO 16)... OK
Testing: Servo - Flag DOWN (GPIO 16)... OK
```

"OK" means the command was sent. Watch the device to confirm that each part responds.

### check_passes.py

**Purpose:** Lists every ISS pass in the next 48 hours and shows which ones can be seen. Uses the same calculation as the tracker.

**Usage:**
```bash
cd ~/PieSS
source venv/bin/activate

# Detect the location automatically
python3 check_passes.py

# Or use a specific latitude and longitude
python3 check_passes.py 43.26 -79.87
```

**Output Example:**
```
ISS passes in the next 48 hours (above 15 degrees):

  not visible  2026-12-27 04:57:23 EST (daylight, or ISS in Earth's shadow)
  VISIBLE      2026-12-27 11:35:28 UTC / 2026-12-27 06:35:28 EST, visible for 175s, look NNW (334 deg), max elevation 20 deg
  not visible  2026-12-27 08:11:38 EST (daylight, or ISS in Earth's shadow)

1 of 3 passes can be seen.
```

The times and passes above show the format only.

---

## Network Configuration

### Access Point Details

**Network Name:** PieSS-Setup

**Password:** `christmas` (all lowercase)

**IP Address:** 192.168.4.1

**DHCP Range:** 192.168.4.10 - 192.168.4.50

**Configuration Portal:** http://192.168.4.1:8080

### WiFi Configuration Process

#### For Users (Connecting to PieSS)

A printable version of these steps is in `documentation/PieSS_Quick_Start_Guide.pdf`.

1. **Power on PieSS**
   - Wait until the red LED blinks steadily, once per second
   - This takes about 1 minute, or 2 minutes if PieSS has been connected to another WiFi network before

2. **Connect to the PieSS-Setup network**
   - Open WiFi settings on your phone or computer
   - Choose "PieSS-Setup"
   - Password: `christmas` (all lowercase, case sensitive)
   - If the phone warns that there is no internet, choose to stay connected

3. **Open the setup page**
   - Open a browser and go to http://192.168.4.1:8080

4. **Select and connect**
   - Choose your WiFi network under "Nearby networks"
   - Enter the password
   - Tap "Connect"
   - If the network is missing, tap "Refresh list" and wait about 20 seconds, or type its name

5. **Check the result** (up to 1 minute)
   - **Connected:** PieSS-Setup stays off, then the LEDs and flag run a self-test
   - **Failed:** PieSS-Setup comes back and the red LED blinks again. Join it again and the setup page shows the reason.

#### Network Transition Flow

```
User connects to PieSS-Setup
    |
    v
Opens 192.168.4.1:8080 (nearby networks are already listed)
    |
    v
Selects a network and enters the password
    |
    v
[PieSS-Setup turns off, LEDs circle, portal connects]
    |
    +---> [Success] ----> boot_decider starts the ISS tracker
    |                      LEDs and flag run a self-test
    |
    +---> [Failure] ----> PieSS-Setup turns back on
                          Setup page shows the reason
```

#### Changing to a Different WiFi Network

Move PieSS out of range of the old network, or switch that network off, then power PieSS off and on. The setup network starts after about 2 minutes.

### NetworkManager Configuration

PieSS uses NetworkManager for WiFi management, which provides several advantages:

**Benefits:**
- Automatic connection to known networks
- Persistent connection profiles
- Better roaming support
- Integration with systemd

**Connection Management:**
```bash
# List saved connections
nmcli con show

# Delete a connection
sudo nmcli con delete "SSID_NAME"

# Show current connection
nmcli con show --active

# Manually connect
sudo nmcli dev wifi connect "SSID" password "PASSWORD"
```

**Connection Priority:**

When several saved networks are available, NetworkManager uses the one with the highest `autoconnect-priority`, then the one used most recently.

**Troubleshooting Connections:**

```bash
# Check WiFi status
nmcli radio wifi

# Turn WiFi on
sudo nmcli radio wifi on

# Rescan for networks
sudo nmcli dev wifi rescan

# Show detailed connection info
nmcli -f ALL con show "CONNECTION_NAME"
```

### Firewall Configuration

PieSS does not use a firewall by default for simplicity, but you can add one:

```bash
# Install UFW (Uncomplicated Firewall)
sudo apt install ufw

# Allow SSH
sudo ufw allow 22/tcp

# Allow web portal and DHCP for the setup network
sudo ufw allow 8080/tcp
sudo ufw allow in on wlan0 to any port 67 proto udp

# Enable firewall
sudo ufw enable

# Check status
sudo ufw status verbose
```

---

## Troubleshooting

### Common Issues

#### 1. Service Won't Start

**Symptoms:**
- `systemctl status <service>` shows "failed" or "inactive"
- Errors in journal logs

**Diagnosis:**
```bash
# Check service status
systemctl status iss_tracker

# View detailed logs
sudo journalctl -u iss_tracker -n 50

# Check if dependencies are running
systemctl status pigpiod
```

**Solutions:**

a) **Missing Python packages:**
```bash
cd ~/PieSS
source venv/bin/activate
pip install -r requirements.txt
```

b) **Permission issues:**
```bash
# Check file ownership
ls -l ~/PieSS/iss_tracker.py

# Fix ownership if needed
sudo chown piess:piess ~/PieSS/*.py
```

c) **pigpiod not running:**
```bash
sudo systemctl start pigpiod
sudo systemctl enable pigpiod
```

#### 2. No Internet Connection / Stuck in AP Mode

**Symptoms:**
- Red LED keeps blinking and the ISS tracker does not start
- PieSS does not reconnect to the home WiFi

**Solutions:**

a) **Power PieSS off and on:** After a power cut, the router may take longer than 90 seconds to start. Once the WiFi is working, restart PieSS.

b) **Set up the WiFi again:** Follow [WiFi Configuration Process](#wifi-configuration-process). The setup page shows the reason if a connection fails.

c) **Check the router:**
- 2.4 GHz WiFi is on (the Pi 3 Model B does not support 5 GHz)
- MAC address filtering is off
- DHCP is on

d) **Check from the command line** (connect PieSS with an Ethernet cable):
```bash
# See what was decided at boot
sudo journalctl -u boot_decider -b

# List saved networks
nmcli con show

# Remove a network with an old password
sudo nmcli con delete "NETWORK_NAME"

# Connect by hand
sudo nmcli dev wifi connect "YOUR_SSID" password "YOUR_PASSWORD"
```

#### 3. LEDs Not Working

**Symptoms:**
- LEDs don't light up during hardware test
- Some LEDs work, others don't

**Diagnosis:**
```bash
cd ~/PieSS
source venv/bin/activate
sudo systemctl stop iss_tracker
python3 hardware_test.py

# When finished
sudo systemctl start iss_tracker
```

**Solutions:**

a) **Check physical connections:**
- LED polarity (long leg = +, short leg = -)
- Resistor in series
- Secure jumper wire connections

b) **Check pigpiod:**
```bash
systemctl status pigpiod
sudo systemctl restart pigpiod
```

c) **Test individual GPIO:**
```bash
# LED on, then off (GPIO 22 is the 30-minute red LED)
pigs m 22 w w 22 1
pigs w 22 0
```

d) **LED or resistor failure:**
- Test LED with multimeter
- Replace LED if needed
- Check resistor value (should be 220 Ohm)

#### 4. Servo Not Moving

**Symptoms:**
- Flag doesn't raise/lower
- Servo makes clicking noise
- Servo jitters

**Diagnosis:**
```bash
# Run hardware test
cd ~/PieSS
source venv/bin/activate
sudo systemctl stop iss_tracker
python3 hardware_test.py

# Check pigpiod
systemctl status pigpiod
```

**Solutions:**

a) **Check power supply:**
- Servo draws significant current
- Use 2.5A power supply minimum
- Check 5V pin voltage with multimeter

b) **Check servo connection:**
- Red wire to 5V
- Brown/Black wire to GND
- Orange/Yellow wire to GPIO 16

c) **Adjust pulse width:**
Edit `iss_tracker.py`:
```python
SERVO_UP = 530    # Try values 500-700
SERVO_DOWN = 1530 # Try values 1400-1600
```

d) **Test servo independently:**
```python
import pigpio
import time

pi = pigpio.pi()
pi.set_servo_pulsewidth(16, 530)   # Flag up
time.sleep(2)
pi.set_servo_pulsewidth(16, 1530)  # Flag down
time.sleep(2)
pi.set_servo_pulsewidth(16, 0)     # Release
pi.stop()
```

#### 5. WiFi Portal Not Accessible

**Symptoms:**
- Connected to PieSS-Setup but the page does not open
- Browser shows "connection refused"
- Portal page doesn't load

**Diagnosis:**
```bash
# Check AP services
systemctl status hostapd
systemctl status dnsmasq
systemctl status wifi_portal

# Check if portal is listening
sudo ss -tlnp | grep 8080

# Check wlan0 configuration
ip addr show wlan0
```

**Solutions:**

a) **Phone using mobile data:** Turn mobile data off, stay connected to PieSS-Setup and enter the full address: http://192.168.4.1:8080

b) **Services not running:**
```bash
sudo systemctl restart boot_decider
```

c) **Wrong IP address:**
```bash
# Set correct IP
sudo ip addr flush dev wlan0
sudo ip addr add 192.168.4.1/24 dev wlan0
sudo ip link set wlan0 up
```

d) **Port conflict:**
```bash
# Check what's using port 8080
sudo ss -tlnp | grep 8080

# Kill conflicting process
sudo kill <PID>
```

e) **Firewall blocking:**
```bash
# If UFW is enabled
sudo ufw allow 8080/tcp
```

#### 6. ISS Tracker Not Alerting

**Symptoms:**
- Tracker running but no alerts
- No passes found

**Diagnosis:**
```bash
# Check pass calculations
cd ~/PieSS
source venv/bin/activate
python3 check_passes.py

# Check logs for pass info
sudo journalctl -u iss_tracker | grep "Next visible pass"
```

**Solutions:**

a) **No visible passes in next 24 hours:**
- It is normal to have several days in a row with no visible passes
- PieSS checks again every hour
- Compare with the ISS Detector app. PieSS only counts the part of a pass above 15 degrees.

b) **Location detection failed:**
```bash
# Check logs
sudo journalctl -u iss_tracker | grep -i "location"

# Manually test geolocation
python3 -c "import requests; print(requests.get('https://ipapi.co/json/').json())"
```

c) **Time/timezone issue:**
```bash
# Check system time
timedatectl

# Set correct timezone
sudo timedatectl set-timezone America/Toronto
```

d) **TLE data stale:**
```bash
# Remove cached TLE data
cd ~/PieSS
rm stations.tle

# Restart tracker to re-download
sudo systemctl restart iss_tracker
```

### Log Files

**Location:** Logs are stored in the systemd journal. The WiFi portal writes to `/var/log/piess-portal.log`.

**Viewing Logs:**

```bash
# ISS Tracker logs
sudo journalctl -u iss_tracker -f

# WiFi Portal logs
tail -f /var/log/piess-portal.log

# Boot Decider logs
sudo journalctl -u boot_decider -f

# All PieSS logs
sudo journalctl -u boot_decider -u iss_tracker -u pigpiod -f

# View logs since last boot
sudo journalctl -u iss_tracker -b

# View problems reported by the tracker
sudo journalctl -u iss_tracker | grep -i error

# Export logs to file
sudo journalctl -u iss_tracker > ~/iss_logs.txt
```

### Hardware Diagnostics

#### LED Test Sequence

```bash
cd ~/PieSS
source venv/bin/activate
sudo systemctl stop iss_tracker
python3 hardware_test.py

# When finished
sudo systemctl start iss_tracker
```

See [hardware_test.py](#hardware_testpy) for the expected output.

#### Manual GPIO Testing

Stop the tracker first with `sudo systemctl stop iss_tracker`, then test individual components:

```python
import pigpio
import time

pi = pigpio.pi()

# Test LED (GPIO 22)
pi.write(22, 1)  # On
time.sleep(1)
pi.write(22, 0)  # Off

# Test Servo
pi.set_servo_pulsewidth(16, 530)   # Flag up
time.sleep(2)
pi.set_servo_pulsewidth(16, 1530)  # Flag down
time.sleep(2)
pi.set_servo_pulsewidth(16, 0)     # Release

pi.stop()
```

### Network Diagnostics

#### Check Connectivity

```bash
# Test internet
ping -c 3 8.8.8.8

# Test DNS
nslookup google.com

# Show routing table
ip route show

# Show WiFi connections
nmcli con show
```

#### Check AP Mode

```bash
# Check hostapd
systemctl status hostapd

# Check dnsmasq
systemctl status dnsmasq

# Check wlan0
ip addr show wlan0

# Check DHCP leases
cat /var/lib/misc/dnsmasq.leases
```

### Performance Monitoring

```bash
# CPU usage
top -u piess

# Memory usage
free -h

# Disk space
df -h

# Temperature
vcgencmd measure_temp

# System load
uptime
```

---

## Maintenance

### Regular Maintenance Tasks

**Automatic:**
- ISS orbital data refresh (every 12 hours)
- Pass calculations (every hour)
- Hardware self-test (every start)

**Occasionally:**
- Update system packages
- Check disk space and logs
- Run the hardware test

### System Updates

```bash
# Update package lists
sudo apt update

# Upgrade installed packages
sudo apt upgrade -y

# Reboot if kernel updated
sudo reboot
```

To update PieSS itself, see [Updating an Existing PieSS](#updating-an-existing-piess).

### Backup Procedures

#### Configuration Backup

```bash
# Create backup directory
mkdir -p ~/piess_backup

# Backup service files
sudo cp /etc/systemd/system/boot_decider.service ~/piess_backup/
sudo cp /etc/systemd/system/iss_tracker.service ~/piess_backup/
sudo cp /etc/systemd/system/wifi_portal.service ~/piess_backup/
sudo cp /etc/systemd/system/pigpiod.service ~/piess_backup/

# Backup configuration files
sudo cp /etc/hostapd/hostapd.conf ~/piess_backup/
sudo cp /etc/dnsmasq.conf ~/piess_backup/
sudo cp /etc/sudoers.d/piess-sudoers ~/piess_backup/

# Backup application files
cp ~/PieSS/*.py ~/piess_backup/
cp ~/PieSS/*.sh ~/piess_backup/
sudo chown -R piess:piess ~/piess_backup
chmod 700 ~/piess_backup

# Create archive
cd ~
tar -czf piess_backup_$(date +%Y%m%d).tar.gz piess_backup/
```

#### SD Card Image Backup

**Windows (Win32DiskImager):**
1. Download Win32DiskImager
2. Insert SD card in card reader
3. Select drive letter
4. Choose output file location
5. Click "Read" to create image

**macOS/Linux:**
```bash
# Find SD card device
lsblk  # or diskutil list on macOS

# Create image (replace /dev/sdX with your device)
sudo dd if=/dev/sdX of=~/piess_backup.img bs=4M status=progress

# Compress image
gzip ~/piess_backup.img
```

### Log Management

#### View Log Sizes

```bash
# Journal logs
sudo journalctl --disk-usage

# Portal logs
ls -lh /var/log/piess-portal.log
```

#### Clean Old Logs

```bash
# Keep only 1 week of journal logs
sudo journalctl --vacuum-time=1w

# Keep only 500MB of journal logs
sudo journalctl --vacuum-size=500M

# Empty the portal log
sudo truncate -s 0 /var/log/piess-portal.log
```

### Performance Optimization

#### Reduce Boot Time

```bash
# Check boot time
systemd-analyze

# Check service startup times
systemd-analyze blame

# Disable unnecessary services
sudo systemctl disable bluetooth.service
sudo systemctl disable hciuart.service
```

#### Reduce Memory Usage

```bash
# Check memory
free -h
```

To reduce GPU memory, add this line to `/boot/firmware/config.txt` and reboot:
```
gpu_mem=16
```

### Hardware Maintenance

#### LED Replacement

If an LED fails:
1. Power off Raspberry Pi
2. Remove faulty LED
3. Check LED polarity (long leg = +)
4. Insert new LED
5. Verify resistor still present (220 Ohm)
6. Power on and test with `hardware_test.py`

#### Servo Maintenance

Servos can wear out over time:
- Listen for grinding noises
- Check for smooth movement
- Replace if erratic or weak
- Use same voltage rating (5V)

#### Connection Maintenance

Periodically check:
- Jumper wire connections (can loosen)
- Breadboard connections
- Solder joints (if using perfboard)
- Power supply cable

### Factory Reset

To completely reset PieSS:

```bash
# Stop all services
sudo systemctl stop iss_tracker
sudo systemctl stop wifi_portal
sudo systemctl stop boot_decider

# Disable services
sudo systemctl disable iss_tracker
sudo systemctl disable wifi_portal
sudo systemctl disable boot_decider

# Remove service files
sudo rm /etc/systemd/system/boot_decider.service
sudo rm /etc/systemd/system/iss_tracker.service
sudo rm /etc/systemd/system/wifi_portal.service
sudo systemctl daemon-reload

# Remove configuration files
sudo rm /etc/hostapd/hostapd.conf
sudo rm /etc/dnsmasq.conf
sudo rm /etc/sudoers.d/piess-sudoers

# Remove application files
rm -rf ~/PieSS

# Remove a saved WiFi network (list them with: nmcli con show)
sudo nmcli con delete "NETWORK_NAME"

# Reboot
sudo reboot
```

Then reinstall from scratch using the installation instructions.

---

## Technical Reference

### Satellite Tracking Mathematics

#### Two-Line Element (TLE) Format

TLE files contain orbital parameters:

```
ISS (ZARYA)
1 25544U 98067A   25005.12345678  .00002182  00000-0  48726-4 0  9990
2 25544  51.6416 123.4567 0003456  34.5678 325.5678 15.51234567890123
```

**Line 1:**
- Satellite number (25544)
- Epoch (year and day)
- Drag coefficient
- Ephemeris type

**Line 2:**
- Inclination (51.6416 degrees)
- Right ascension (123.4567 degrees)
- Eccentricity (0.0003456)
- Argument of perigee (34.5678 degrees)
- Mean anomaly (325.5678 degrees)
- Mean motion (15.51 orbits/day)

#### Pass Prediction Algorithm

1. **Load TLE data** for the ISS
2. **Set observer location** (latitude and longitude)
3. **Find every pass** above 15 degrees in the next 24 hours
4. **Check each pass every 2 seconds:** sun more than 6 degrees below the horizon, and ISS in sunlight
5. **Keep the longest visible stretch** of the pass, if it lasts 20 seconds or more
6. **Return the first visible pass** with its start, end, direction and maximum elevation

#### Coordinate Systems

**Horizontal Coordinates (Alt-Az):**
- Altitude (elevation): 0 degrees to 90 degrees above horizon
- Azimuth: 0 degrees to 360 degrees clockwise from North

**Geographic Coordinates:**
- Latitude: -90 degrees (South) to +90 degrees (North)
- Longitude: -180 degrees (West) to +180 degrees (East)
- Elevation: meters above sea level

### GPIO Technical Details

#### Electrical Specifications

**Raspberry Pi 3B GPIO:**
- Logic levels: 3.3V (HIGH), 0V (LOW)
- Maximum current per pin: 16mA
- Total current all GPIO: 50mA maximum
- Input impedance: ~50k Ohm pull-up/down

**LED Current Calculations:**

For RED LED on GPIO 22:
```
V_gpio = 3.3V
V_led = 2.0V (red LED forward voltage)
R = 220 Ohm
I = (V_gpio - V_led) / R
I = (3.3 - 2.0) / 220 = 5.9 mA
```

**Why 220 Ohm Resistors:**
- Limits current to about 6 mA or less
- Well below the GPIO maximum (16mA)
- Standard value, easily available

**LED Specifications:**

| Color | Vf (typ) | Actual Current | Resistor |
|-------|----------|----------------|----------|
| Red | 2.0V | 5.9mA | 220 Ohm |
| Yellow | 2.1V | 5.5mA | 220 Ohm |
| Green | 3.0V | 1.4mA | 220 Ohm |

Using 220 Ohm for all LEDs:
- Red: (3.3-2.0)/220 = 5.9mA (good brightness)
- Yellow: (3.3-2.1)/220 = 5.5mA (good brightness)
- Green: (3.3-3.0)/220 = 1.4mA (dimmer, but safe and visible)

### Network Protocols

**DHCP (Dynamic Host Configuration Protocol):**
- Server: dnsmasq on PieSS
- Range: 192.168.4.10 - 192.168.4.50
- Lease time: 12 hours
- Gateway: 192.168.4.1 (PieSS)
- DNS: 192.168.4.1 (PieSS)

**WPA2-PSK (WiFi Security):**
- Encryption: AES-CCMP
- Pre-shared key: "christmas"
- More secure than WEP/WPA
- Supported by all modern devices

**HTTP (Web Portal):**
- Protocol: HTTP (not HTTPS)
- Port: 8080
- Server: Flask development server
- Reachable only through the password-protected PieSS-Setup network

### Geolocation APIs

PieSS tries these services in order:

1. **ipapi.co**
   - Endpoint: https://ipapi.co/json/
   - Returns: latitude, longitude, city, country
   - No API key required

2. **ipinfo.io**
   - Endpoint: https://ipinfo.io/json
   - Returns: location as "lat,lon" string
   - No API key required

3. **ifconfig.co**
   - Endpoint: https://ifconfig.co/json
   - Returns: latitude, longitude
   - No API key required

**Fallback:**
- The last location that was detected, saved in `last_location.json`
- Toronto city centre (43.65, -79.38) if no location has ever been saved

### File Formats

**TLE (Two-Line Element) Format:**
```
Line 0: Satellite name
Line 1: Orbital elements (epoch, drag, etc.)
Line 2: Orbital elements (inclination, eccentricity, etc.)
```

Cached in: `stations.tle`

**BSP (Binary SPK) Ephemeris:**
- Format: JPL DE421 ephemeris
- Contains: Sun, Moon, planetary positions
- File: `de421.bsp` (17 MB)
- Auto-downloaded by Skyfield on first run
- Valid: 1900-2050

**Service Files (.service):**
- Format: systemd unit files
- Sections: [Unit], [Service], [Install]
- Location: `/etc/systemd/system/`

---

## Appendix

### Command Reference

#### System Management
```bash
# Reboot
sudo reboot

# Shutdown
sudo shutdown -h now

# View system info
uname -a
cat /etc/os-release

# Check disk space
df -h

# Check memory
free -h

# Check CPU temperature
vcgencmd measure_temp
```

#### Service Management
```bash
# Start service
sudo systemctl start <service>

# Stop service
sudo systemctl stop <service>

# Restart service
sudo systemctl restart <service>

# Enable on boot
sudo systemctl enable <service>

# Disable on boot
sudo systemctl disable <service>

# View status
systemctl status <service>

# View logs
sudo journalctl -u <service> -f
```

#### Network Management
```bash
# Check connectivity
ping -c 3 google.com

# WiFi status
nmcli dev wifi

# Connect to WiFi
sudo nmcli dev wifi connect "SSID" password "PASSWORD"

# Show connections
nmcli con show

# Delete connection
sudo nmcli con delete "SSID"

# Check interfaces
ip addr show

# Check routing
ip route show
```

#### GPIO Management
```bash
# Test pigpiod
systemctl status pigpiod

# Show the state of all pins
pinctrl get

# LED on, then off (GPIO 22 is the 30-minute red LED)
pigs m 22 w w 22 1
pigs w 22 0
```

### Glossary

**AP (Access Point):** WiFi router mode where PieSS creates its own network

**Azimuth:** Horizontal angle measured clockwise from North (0-360 degrees)

**BSP:** Binary SPK - NASA/JPL file format for positions of the sun and planets

**DHCP:** Dynamic Host Configuration Protocol - assigns IP addresses

**Elevation:** Vertical angle above horizon (0-90 degrees)

**Ephemeris:** Table of astronomical positions over time

**GPIO:** General Purpose Input/Output - Raspberry Pi pins

**ISS:** International Space Station

**NORAD:** North American Aerospace Defense Command - tracks satellites

**PWM:** Pulse Width Modulation - method for controlling servos

**SSID:** Service Set Identifier - WiFi network name

**TLE:** Two-Line Element - orbital parameter format

**UTC:** Coordinated Universal Time - standard time reference

**WPA2:** WiFi Protected Access 2 - encryption standard

### Useful Resources

**Official Documentation:**
- Raspberry Pi: https://www.raspberrypi.com/documentation/
- Skyfield: https://rhodesmill.org/skyfield/
- Flask: https://flask.palletsprojects.com/
- pigpio: https://abyz.me.uk/rpi/pigpio/

**ISS Tracking:**
- CelesTrak: https://celestrak.org/
- Heavens Above: https://www.heavens-above.com/
- ISS Detector App: https://issdetector.com/

**Hardware:**
- GPIO Pinout: https://pinout.xyz/
- LED Resistor Calculator: https://www.digikey.com/en/resources/conversion-calculators/conversion-calculator-led-series-resistor

### Troubleshooting Checklist

**Before contacting support, verify:**

- [ ] Raspberry Pi has power and boots
- [ ] All LEDs physically connected and working (use hardware_test.py)
- [ ] Servo connected and moving (use hardware_test.py)
- [ ] Internet connectivity available
- [ ] pigpiod service running
- [ ] boot_decider service enabled
- [ ] No error messages in journalctl logs
- [ ] SD card has free space (df -h)
- [ ] System is up to date (sudo apt update)
- [ ] Configuration files have correct permissions
- [ ] Virtual environment activated when testing manually

---

## Support

For issues, questions, or contributions:
- GitHub: https://github.com/CPowerMav/PieSS
- Issues: https://github.com/CPowerMav/PieSS/issues

**When reporting issues, please include:**
1. Output of `sudo journalctl -u iss_tracker -n 100`
2. Output of `systemctl status iss_tracker`
3. Output of `python3 --version`
4. Description of expected vs actual behavior
5. Steps to reproduce the issue

---

**Document End**

*For updates and latest information, refer to the GitHub repository at https://github.com/CPowerMav/PieSS*
