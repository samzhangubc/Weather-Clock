#!/bin/sh
set -eu
sudo systemctl disable --now weather-clock.service
sudo rm -f /etc/systemd/system/weather-clock.service
sudo rm -rf /opt/vancouver-weather-clock
sudo systemctl unmask getty@tty1.service 2>/dev/null || true
sudo systemctl enable --now getty@tty1.service
sudo systemctl daemon-reload
