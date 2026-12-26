# Vancouver Weather Clock

A full-colour weather clock for a Linux computer's built-in display. It draws directly to the screen through DRM/KMS, so it does not need a desktop environment. The live display shows local time with seconds, temperature, current conditions, and sunrise or sunset.

![Clear, cloudy, rainy, and snowy display scenes](docs/preview.jpg)

The scene changes through sunrise, morning, noon, afternoon, sunset, and night. It supports clear, cloudy, rain, and snow. Weather and solar times come from Open-Meteo. A cached reading is shown when the network is unavailable, and weather requests retry every two minutes until they succeed.

## Art

The background is based on the Side B room painting from [Wallscreen](https://github.com/frodo4fingers/wallscreen), licensed under MIT. The dry clear, bright cloudy, sunrise, and night versions are generative edits of that painting. Their room and foreground details preserve the Side B composition. DM Sans is licensed under the SIL Open Font License. Credits and notices are in art/SOURCE.txt, art/LICENSE, and art/OFL.txt.

## Install on Ubuntu

The installer adds a systemd service that starts the clock at boot, grants it access to the graphics device, and takes over tty1. A separate login console remains available with Alt+F2.

    git clone https://github.com/samzhangubc/vancouver-weather-clock.git
    cd vancouver-weather-clock
    sudo ./install.sh

To use a different location, edit the latitude and longitude in clock.py and update the ZONE value. The default is Vancouver, BC.

## Requirements

- Ubuntu or a similar Linux distribution with systemd
- Python 3.14 (the included Pillow binary is built for CPython 3.14)
- An active DRM/KMS graphics device with an internal eDP display
- Network access for current weather data

The bundled Pillow wheel targets x86-64 Linux with glibc 2.27 or newer.

## Project files

- clock.py fetches weather and draws each frame
- panel.py displays frames and alternates DRM buffers so the panel refreshes
- art/ contains the Side B backgrounds, font, and license notices
- install.sh and weather-clock.service.in set up automatic startup

To stop the display, run sudo systemctl disable --now weather-clock.service. To remove the installed service and files, run sudo ./uninstall.sh.

## Weather mapping

| Open-Meteo codes | Display |
| --- | --- |
| 0–1 | Clear |
| 2–3, 45, 48 | Cloudy |
| 51–67, 80–82, 95–99 | Rain |
| 71–77, 85–86 | Snow |
