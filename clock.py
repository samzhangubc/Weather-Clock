"""Weather clock for the server's built-in display."""
import json
import os
import random
from queue import SimpleQueue
from threading import Thread
import signal
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path
from urllib.request import urlopen
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / 'lib'))
sys.path.insert(0, str(ROOT))
from PIL import Image, ImageDraw, ImageFont, ImageChops, ImageFilter
from panel import Panel

ZONE = ZoneInfo('America/Vancouver')
URL = ('https://api.open-meteo.com/v1/forecast?latitude=49.28&longitude=-123.12'
       '&current=temperature_2m,weather_code&daily=sunrise,sunset'
       '&timezone=America%2FVancouver&timeformat=unixtime&forecast_days=2')
ART = ROOT / 'art'
CACHE = Path(os.environ.get('XDG_RUNTIME_DIR', '/tmp')) / f'weather-clock-{os.getuid()}.json'


def condition(code):
    if code in (71, 73, 75, 77, 85, 86):
        return 'snow'
    if code >= 51:
        return 'rain'
    return 'clear' if code <= 1 else 'cloudy'


def parse(data):
    current = data['current']
    daily = data['daily']
    days = {}
    for rise, setting in zip(daily['sunrise'], daily['sunset'], strict=True):
        sunrise = datetime.fromtimestamp(rise, ZONE)
        days[sunrise.date()] = sunrise, datetime.fromtimestamp(setting, ZONE)
    if not days:
        raise ValueError('Missing sunrise')
    return (datetime.fromtimestamp(current['time'], ZONE), round(current['temperature_2m']),
            condition(current['weather_code']), days)


def phase(now, rise, setting):
    margin = timedelta(minutes=36)
    noon = rise + (setting - rise) / 2
    if now < rise - margin or now >= setting + margin:
        return 'night'
    if now < rise + margin:
        return 'sunrise'
    if now >= setting - margin:
        return 'sunset'
    if now < noon - timedelta(hours=1):
        return 'morning'
    if now < noon + timedelta(hours=1):
        return 'noon'
    return 'afternoon'


def scene_art(sky, kind):
    # Sunset keeps the original Side B dusk. Day scenes preserve their own artwork.
    if sky == 'sunset':
        with Image.open(ART / 'sideb.jpg') as room:
            return room.crop((606, 0, 2766, 1440)).resize((1800, 1200), Image.Resampling.LANCZOS)

    def variant(name):
        with Image.open(ART / f'sideb-{name}.png') as painting:
            return painting.convert('RGB').resize((1800, 1200), Image.Resampling.LANCZOS)

    if sky == 'sunrise':
        dawn = variant('sunrise')
        if kind == 'clear':
            return dawn
        cloudy = variant('cloudy')
        if kind == 'cloudy':
            return Image.blend(dawn, cloudy, .46)
        return Image.blend(dawn, cloudy, .68)

    if kind == 'cloudy':
        return variant('cloudy')
    if sky == 'night':
        return variant('dry-night')
    return variant('clear')


def background(sky, kind, minute):
    image = scene_art(sky, kind)
    if sky == 'sunset':
        red, green, blue, ambient = (1.22, .95, .88, (38, 10, 4))
    elif kind == 'clear':
        red, green, blue, ambient = {
            'morning': (1.06, 1.01, .94, (12, 8, 2)),
            'noon': (1.04, 1.06, 1.08, (5, 6, 7)),
            'afternoon': (1.13, .98, .86, (18, 6, 0)),
        }.get(sky, (1, 1, 1, (0, 0, 0)))
    elif kind == 'cloudy':
        red, green, blue, ambient = {
            'sunrise': (1.06, .98, .91, (12, 5, 0)),
            'morning': (1.10, 1.10, 1.02, (9, 12, 12)),
            'noon': (1.12, 1.13, 1.08, (14, 15, 13)),
            'afternoon': (1.15, 1.06, .94, (17, 9, 3)),
            'night': (.30, .34, .46, (0, 0, 1)),
        }[sky]
    else:
        red, green, blue, ambient = {
            'sunrise': (1, 1, 1, (0, 0, 0)),
            'morning': (1.14, 1.09, 1.02, (13, 9, 4)),
            'noon': (1.13, 1.14, 1.15, (11, 12, 13)),
            'afternoon': (1.16, 1.01, .91, (17, 5, 1)),
            'night': (.59, .62, .79, (0, 0, 4)),
        }[sky]
    # Daylight comes through the window. Keep the lamplight and sleeping cat warm.
    glass = Image.new('L', (180, 120))
    mask = ImageDraw.Draw(glass)
    mask.polygon([(0, 0), (180, 0), (180, 52), (154, 52), (144, 73),
                  (144, 86), (114, 86), (99, 73), (76, 73), (48, 91), (0, 91)], fill=255)
    glass = glass.filter(ImageFilter.GaussianBlur(4)).resize(image.size)
    light = image.convert('RGB', (red,0,0,ambient[0], 0,green,0,ambient[1], 0,0,blue,ambient[2]))
    image.paste(light, mask=glass)
    if kind in ('snow', 'rain'):
        rng = random.Random(minute)
        precipitation = Image.new('RGBA', image.size)
        strokes = ImageDraw.Draw(precipitation)
        for _ in range(780):
            x, y = rng.randrange(image.width), rng.randrange(927)
            if kind == 'rain':
                strokes.line((x,y,x-6,y+29), fill=(192,221,254,100), width=2)
            else:
                r = rng.randrange(2, 7)
                strokes.ellipse((x-r,y-r,x+r,y+r), fill=(250,253,255,rng.randrange(130,245)))
        image.paste(precipitation, mask=ImageChops.multiply(precipitation.getchannel('A'), glass))
    shade = Image.new('L', (image.width, 1))
    shade.putdata([round(182 * max(0, 1 - x / 1180) ** 1.1) for x in range(image.width)])
    image.paste((6, 13, 34), (0, 0, *image.size), shade.resize(image.size))
    return image


def draw(now, reading, size, *, with_seconds=False):
    days = reading[3] if reading else {}
    rise, setting = days.get(now.date(), (now.replace(hour=7, minute=0), now.replace(hour=18, minute=0)))
    sky = phase(now, rise, setting)
    kind = reading[2] if reading else 'clear'
    image = background(sky, kind, now.minute)
    pen = ImageDraw.Draw(image)
    white = '#fffcf0'

    def write(x, y, value, height, weight=500, color=white):
        font = ImageFont.truetype(str(ART / 'DM.ttf'), height)
        font.set_variation_by_axes([40, weight])
        pen.text((x+2, y+3), value, font=font, anchor='ls', fill='#10183364',
                 stroke_width=1, stroke_fill='#10183345')
        pen.text((x, y), value, font=font, anchor='ls', fill=color)
        return round(x + pen.textlength(value, font=font))

    write(113, 168, now.strftime('%A, %B %-d'), 53)
    end = write(99, 398, now.strftime('%-I:%M'), 258, 550)
    write(end+21, 395, now.strftime('%p'), 59, 650)
    seconds_left = end + 21
    if reading:
        end = write(111, 536, f'{reading[1]}°C', 86, 600)
        write(end+38, 535, kind.capitalize(), 69, 450)
    else:
        write(113, 534, 'Weather unavailable', 54)
    write(112, 1107, 'Vancouver, BC', 44, 600)
    if reading and (now - reading[0]).total_seconds() > 3600:
        detail = reading[0].strftime('Last reading  %b %-d, %-I:%M %p')
    elif now.date() not in days:
        detail = ''
    elif now < rise:
        detail = rise.strftime('Sunrise  %-I:%M %p')
    elif now < setting:
        detail = setting.strftime('Sunset  %-I:%M %p')
    else:
        tomorrow = days.get(now.date()+timedelta(days=1))
        detail = tomorrow[0].strftime('Sunrise  %-I:%M %p') if tomorrow else ''
    if detail:
        write(112, 1156, detail, 35, 450)
    frame = image.resize(size, Image.Resampling.LANCZOS)
    if with_seconds:
        # Keep the original background so each tick erases the previous digits.
        x = round(seconds_left * size[0] / 1800)
        y = round(246 * size[1] / 1200)
        return frame, (x, y)
    return frame


def weather_updates(updates):
    while True:
        try:
            with urlopen(URL, timeout=8) as response:
                data = json.load(response)
            reading = parse(data)
            updates.put(reading)
            print('Weather updated', reading[0].isoformat(), reading[1:3], flush=True)
            CACHE.write_text(json.dumps(data))
        except (OSError, KeyError, ValueError, TypeError, OverflowError) as error:
            print('Weather refresh:', error, flush=True)
            time.sleep(120)
        else:
            time.sleep(900)


def main():
    signal.signal(signal.SIGTERM, lambda *_: sys.exit())
    reading = None
    errors = (OSError, KeyError, ValueError, TypeError, OverflowError)
    try:
        reading = parse(json.loads(CACHE.read_text()))
    except errors:
        pass
    updates = SimpleQueue()
    Thread(target=weather_updates, args=(updates,), daemon=True).start()
    panel = None
    previous = None
    try:
        while True:
            if Path('/sys/class/tty/tty0/active').read_text().strip() != 'tty1':
                if panel:
                    panel.close()
                    panel = None
                time.sleep(1)
                continue
            if panel is None:
                panel = Panel()
                previous = None
            while not updates.empty():
                reading = updates.get()
                previous = None
            now = datetime.now(ZONE)
            minute = int(now.timestamp() // 60)
            frame = None
            if minute != previous:
                frame, position = draw(now, reading, panel.size, with_seconds=True)
                x, y = position
                font = ImageFont.truetype(str(ART / 'DM.ttf'), round(panel.size[0] * 58 / 1800))
                font.set_variation_by_axes([40, 550])
                base = frame.crop((x, y, x + font.size * 2, y + font.size))
            tick = base.copy()
            pen = ImageDraw.Draw(tick)
            pen.text((2, 2), now.strftime('%S'), font=font, anchor='lt', fill='#fffcf0',
                     stroke_width=2, stroke_fill='#101833')
            panel.show(frame, tick, position)
            if minute != previous:
                print(now.strftime('%H:%M'), reading[1:3] if reading else 'offline',
                      'Display', panel.size, 'frame', panel.frame, flush=True)
                previous = minute
            time.sleep(1 - time.time() % 1)
    finally:
        if panel:
            panel.close()


if __name__ == '__main__':
    main()
