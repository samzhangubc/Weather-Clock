#!/bin/sh
set -eu

if [ "$(id -u)" -eq 0 ]; then
    printf '%s\n' "Run this installer as your regular user with sudo available."
    exit 1
fi

project_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
service_file=/etc/systemd/system/weather-clock.service
service_content=$(sed "s/@USER@/$USER/g" "$project_dir/weather-clock.service.in")

printf '%s\n' "$service_content" | sudo tee "$service_file" >/dev/null
sudo install -d -m 755 /opt/vancouver-weather-clock
sudo install -m 644 "$project_dir/clock.py" "$project_dir/panel.py" /opt/vancouver-weather-clock/
sudo cp -R "$project_dir/art" "$project_dir/lib" /opt/vancouver-weather-clock/
sudo systemctl daemon-reload
sudo systemctl disable --now getty@tty1.service 2>/dev/null || true
sudo systemctl enable --now weather-clock.service
printf '%s\n' "Weather clock is running. Use Alt+F2 for another local login console."
