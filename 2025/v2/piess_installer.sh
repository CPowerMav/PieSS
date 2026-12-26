#!/usr/bin/env bash
#
# PieSS Installation Script
# Automated installation and configuration for Raspberry Pi
#
# Usage: sudo ./piess_installer.sh
#

set -e  # Exit on error

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Configuration
PIESS_USER="piess"
PIESS_DIR="/home/${PIESS_USER}/PieSS/2025/v2"
AP_SSID="PieSS-Setup"
AP_PASSWORD="christmas"
PIGPIO_VERSION="v79"

# Helper functions
print_header() {
    echo -e "\n${BLUE}===================================================================${NC}"
    echo -e "${BLUE}$1${NC}"
    echo -e "${BLUE}===================================================================${NC}\n"
}

print_success() {
    echo -e "${GREEN}✓ $1${NC}"
}

print_error() {
    echo -e "${RED}✗ $1${NC}"
}

print_warning() {
    echo -e "${YELLOW}⚠ $1${NC}"
}

print_info() {
    echo -e "${BLUE}ℹ $1${NC}"
}

# Check if running as root
if [[ $EUID -ne 0 ]]; then
   print_error "This script must be run as root (use sudo)"
   exit 1
fi

print_header "PieSS Installation Script"
echo "This script will install and configure PieSS on your Raspberry Pi."
echo "Installation directory: ${PIESS_DIR}"
echo "User: ${PIESS_USER}"
echo ""
read -p "Continue with installation? (y/n) " -n 1 -r
echo
if [[ ! $REPLY =~ ^[Yy]$ ]]; then
    print_warning "Installation cancelled."
    exit 0
fi

# Step 1: Check everything is in place before changing the system
print_header "Step 1: Checking Project Files"
if ! id "${PIESS_USER}" &>/dev/null; then
    print_error "User '${PIESS_USER}' does not exist."
    print_info "Set the username to '${PIESS_USER}' in Raspberry Pi Imager."
    exit 1
fi
if [ ! -d "${PIESS_DIR}" ]; then
    print_error "Directory ${PIESS_DIR} not found!"
    print_info "Please clone the PieSS repository first:"
    print_info "  git clone https://github.com/CPowerMav/PieSS.git /home/${PIESS_USER}/PieSS"
    exit 1
fi

REQUIRED_FILES=(
    "iss_tracker.py"
    "iss_passes.py"
    "wifi_portal.py"
    "boot_decider.sh"
    "hardware_test.py"
    "check_passes.py"
    "requirements.txt"
    "conf/hostapd.conf"
    "conf/dnsmasq.conf"
    "conf/sudoers_config.sh"
    "services/boot_decider.service"
    "services/iss_tracker.service"
    "services/wifi_portal.service"
    "services/pigpiod.service"
    "templates/wifi_portal.html"
    "templates/wifi_result.html"
    "templates/logo.png"
)

cd "${PIESS_DIR}"
ALL_FILES_FOUND=true
for file in "${REQUIRED_FILES[@]}"; do
    if [ ! -s "$file" ]; then
        print_error "Required file missing or empty: $file"
        ALL_FILES_FOUND=false
    fi
done
if [ "$ALL_FILES_FOUND" = false ]; then
    print_error "Some required files are missing. Please ensure repository is complete."
    exit 1
fi
chown -R "${PIESS_USER}:${PIESS_USER}" "/home/${PIESS_USER}/PieSS"
print_success "Project files verified"

# Step 2: System Update
print_header "Step 2: Updating System Packages"
apt-get update
apt-get upgrade -y
print_success "System packages updated"

# Step 3: Install Dependencies
print_header "Step 3: Installing Dependencies"
apt-get install -y \
    python3-pip \
    python3-venv \
    python3-dev \
    build-essential \
    network-manager \
    iproute2 \
    hostapd \
    dnsmasq \
    git \
    nano \
    curl
print_success "Dependencies installed"

# Step 4: Install pigpiod
print_header "Step 4: Installing pigpiod"
if command -v pigpiod >/dev/null; then
    print_info "pigpiod is already installed"
elif apt-get install -y pigpio && command -v pigpiod >/dev/null; then
    print_success "pigpiod installed from the package manager"
else
    # Raspberry Pi OS Trixie has no pigpio package, so build it
    print_info "No pigpio package for this OS, building ${PIGPIO_VERSION} from source..."
    BUILD_DIR=$(mktemp -d)
    git clone --quiet --depth 1 -c advice.detachedHead=false \
        --branch "${PIGPIO_VERSION}" https://github.com/joan2937/pigpio.git "${BUILD_DIR}"
    make -C "${BUILD_DIR}" pigpiod pigs
    install -m 0755 "${BUILD_DIR}/libpigpio.so.1" /usr/local/lib/
    install -m 0755 "${BUILD_DIR}/pigpiod" "${BUILD_DIR}/pigs" /usr/local/bin/
    ldconfig
    rm -rf "${BUILD_DIR}"
    print_success "pigpiod built and installed"
fi

# Step 5: Create Python Virtual Environment
print_header "Step 5: Creating Python Virtual Environment"
cd ${PIESS_DIR}
if [ -d "venv" ]; then
    print_warning "Virtual environment already exists, skipping..."
else
    sudo -u ${PIESS_USER} python3 -m venv venv
    print_success "Virtual environment created"
fi

# Install Python packages
print_info "Installing Python packages..."
sudo -u ${PIESS_USER} venv/bin/pip install --upgrade pip
sudo -u ${PIESS_USER} venv/bin/pip install -r requirements.txt
print_success "Python packages installed"

# Step 6: Configure pigpiod
print_header "Step 6: Configuring pigpiod Service"
# Use wherever pigpiod really is: /usr/bin (package) or /usr/local/bin (built)
sed "s|^ExecStart=.*|ExecStart=$(command -v pigpiod) -l|" \
    services/pigpiod.service > /etc/systemd/system/pigpiod.service
systemctl daemon-reload
systemctl enable pigpiod
systemctl restart pigpiod
print_success "pigpiod configured and started"

# Step 7: Configure hostapd
print_header "Step 7: Configuring WiFi Access Point"
if [ ${#AP_PASSWORD} -lt 8 ] || [ ${#AP_PASSWORD} -gt 63 ]; then
    print_error "AP_PASSWORD must be 8 to 63 characters long"
    exit 1
fi
mkdir -p /etc/hostapd
{
    grep -vE '^(ssid|wpa_passphrase)=' conf/hostapd.conf
    printf 'ssid=%s\nwpa_passphrase=%s\n' "${AP_SSID}" "${AP_PASSWORD}"
} > /etc/hostapd/hostapd.conf
chmod 600 /etc/hostapd/hostapd.conf
# Debian masks hostapd when it is first installed
systemctl unmask hostapd
print_success "hostapd configured (SSID: ${AP_SSID}, Password: ${AP_PASSWORD})"

# Step 8: Configure dnsmasq
print_header "Step 8: Configuring DHCP Server"
cp conf/dnsmasq.conf /etc/dnsmasq.conf
print_success "dnsmasq configured"

# Step 9: Configure sudo permissions
print_header "Step 9: Configuring Sudo Permissions"
visudo -cf conf/sudoers_config.sh  # Stops here if the rules are not valid
install -m 0440 -o root -g root conf/sudoers_config.sh /etc/sudoers.d/piess-sudoers
print_success "Sudo permissions configured"

# Step 10: Install systemd services
print_header "Step 10: Installing System Services"

# Copy service files
cp ${PIESS_DIR}/services/boot_decider.service /etc/systemd/system/
cp ${PIESS_DIR}/services/iss_tracker.service /etc/systemd/system/
cp ${PIESS_DIR}/services/wifi_portal.service /etc/systemd/system/

print_success "Service files installed"

# Step 11: Create log file
print_header "Step 11: Setting Up Log Files"
touch /var/log/piess-portal.log
chown ${PIESS_USER}:${PIESS_USER} /var/log/piess-portal.log
print_success "Log files created"

# Step 12: File ownership
print_header "Step 12: Setting File Ownership"
chown -R ${PIESS_USER}:${PIESS_USER} /home/${PIESS_USER}/PieSS
print_success "File ownership set"

# Step 13: Enable services
print_header "Step 13: Enabling System Services"
systemctl daemon-reload
systemctl enable boot_decider.service
# boot_decider starts these when they are needed
systemctl disable --now hostapd dnsmasq wifi_portal
systemctl disable iss_tracker
print_success "Services enabled"

# Step 14: Configure boot to CLI
print_header "Step 14: Configuring Boot Mode"
systemctl set-default multi-user.target
print_success "Boot mode set to CLI"

# Step 15: Final checks
print_header "Step 15: Running Final Checks"

# Check if pigpiod is running
if systemctl is-active --quiet pigpiod; then
    print_success "pigpiod is running"
else
    print_warning "pigpiod is not running"
fi

# Check the Python packages and the project's own module load
if sudo -u ${PIESS_USER} venv/bin/python3 -c "import flask, pigpio, gpiozero, iss_passes"; then
    print_success "Python packages working"
else
    print_error "Python packages are not working"
fi

# Installation complete
print_header "Installation Complete!"

echo ""
echo -e "${GREEN}PieSS has been successfully installed!${NC}"
echo ""
echo -e "${BLUE}Repository Structure:${NC}"
echo "  ${PIESS_DIR}/"
echo "  ├── iss_tracker.py          - Main ISS tracking application"
echo "  ├── iss_passes.py           - Pass and visibility calculations"
echo "  ├── wifi_portal.py          - WiFi configuration portal"
echo "  ├── boot_decider.sh         - Boot mode orchestrator"
echo "  ├── hardware_test.py        - Hardware testing utility"
echo "  ├── check_passes.py         - ISS pass calculation debug tool"
echo "  ├── conf/                   - Configuration files"
echo "  │   ├── hostapd.conf        - WiFi AP configuration"
echo "  │   ├── dnsmasq.conf        - DHCP configuration"
echo "  │   └── sudoers_config.sh   - Sudo permission rules"
echo "  ├── services/               - Systemd service files"
echo "  │   ├── boot_decider.service"
echo "  │   ├── iss_tracker.service"
echo "  │   ├── wifi_portal.service"
echo "  │   └── pigpiod.service"
echo "  ├── templates/              - Web interface templates"
echo "  │   ├── wifi_portal.html"
echo "  │   ├── wifi_result.html"
echo "  │   └── logo.png"
echo "  └── documentation/          - Project documentation"
echo "      ├── PieSS_Full_Documentation.md"
echo "      └── PieSS_Full_Documentation.pdf"
echo ""
echo -e "${BLUE}Next steps:${NC}"
echo -e "1. Reboot the Raspberry Pi: ${YELLOW}sudo reboot${NC}"
echo "2. On first boot:"
echo "   - With WiFi: System will auto-detect location and start tracking ISS"
echo "   - Without WiFi: Connect to '${AP_SSID}' (password: ${AP_PASSWORD})"
echo "                   Then browse to http://192.168.4.1:8080"
echo ""
echo -e "${BLUE}Hardware Test:${NC}"
echo -e "   ${YELLOW}cd ${PIESS_DIR}${NC}"
echo -e "   ${YELLOW}source venv/bin/activate${NC}"
echo -e "   ${YELLOW}sudo systemctl stop iss_tracker${NC}"
echo -e "   ${YELLOW}python3 hardware_test.py${NC}"
echo ""
echo -e "${BLUE}Check Status:${NC}"
echo -e "   ${YELLOW}sudo journalctl -u iss_tracker -f${NC}"
echo -e "   ${YELLOW}systemctl status boot_decider${NC}"
echo ""
echo -e "${BLUE}Debug ISS Passes:${NC}"
echo -e "   ${YELLOW}cd ${PIESS_DIR}${NC}"
echo -e "   ${YELLOW}source venv/bin/activate${NC}"
echo -e "   ${YELLOW}python3 check_passes.py${NC}"
echo ""
echo -e "${BLUE}GPIO Pin Assignments:${NC}"
echo "   Servo:        GPIO 16 (Pin 36)"
echo "   Red LED:      GPIO 22 (Pin 15) - 30-min alert"
echo "   Yellow LED:   GPIO 27 (Pin 13) - 10-min alert"
echo "   Green LED:    GPIO 17 (Pin 11) - 5-min alert"
echo "   North LED:    GPIO 5  (Pin 29)"
echo "   East LED:     GPIO 6  (Pin 31)"
echo "   South LED:    GPIO 13 (Pin 33)"
echo "   West LED:     GPIO 12 (Pin 32)"
echo ""
echo -e "${GREEN}Installation log saved to: /var/log/piess-install.log${NC}"
echo ""

# Save installation info
cat > /var/log/piess-install.log << EOF
PieSS Installation Log
Date: $(date)
User: ${PIESS_USER}
Directory: ${PIESS_DIR}
AP SSID: ${AP_SSID}
Installation completed successfully.

Repository structure follows:
${PIESS_DIR}/
├── Main scripts in root
├── conf/ - System configuration files
├── services/ - Systemd service files
├── templates/ - Web interface files
└── documentation/ - Project docs
EOF

read -p "Would you like to reboot now? (y/n) " -n 1 -r
echo
if [[ $REPLY =~ ^[Yy]$ ]]; then
    print_info "Rebooting in 5 seconds..."
    sleep 5
    reboot
else
    print_warning "Please reboot manually when ready: sudo reboot"
fi
