"""Follow Apple AOP lux when visible. Respect Omarchy's manual and idle controls."""

import argparse
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import time

SYS = Path("/sys")
RUNTIME = Path(os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}"))
STATE = Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local/state")) / "m2air-light"
DEVICES = {"display": "backlight/apple-panel-bl", "keyboard": "leds/kbd_backlight"}


def ambient():
    for path in (SYS / "bus/iio/devices").glob("iio:device*/in_illuminance_input"):
        if (path.parent / "name").read_text().strip() == "aop-sensors-als":
            lux = float(path.read_text())
            if math.isfinite(lux) and lux >= 0:
                return lux
    raise ValueError("No valid Apple ambient light reading")


def visible():
    markers = ("omarchy-brightness-zero", "m2air-light-idle",
               "omarchy-brightness-keyboard-kbd_backlight")
    if any((RUNTIME / name).exists() for name in markers):
        return False
    if not int((SYS / "class" / DEVICES["display"] / "brightness").read_text()):
        return False
    return any(p.read_text().strip() == "On"
               for p in (SYS / "class/drm").glob("card*-eDP-*/dpms"))


def targets(lux, ac, offset):
    # Logarithmic interpolation between tentative lux anchors. No outdoor cap.
    curve = [(0, 15, 30), (20, 32, 25), (100, 48, 10), (250, 58, 0),
             (1000, 80, 0), (5000, 100, 0)]
    lux = min(lux, curve[-1][0])
    for (a, x, k), (b, y, j) in zip(curve, curve[1:]):
        if lux <= b:
            fraction = math.log((lux + 1) / (a + 1)) / math.log((b + 1) / (a + 1))
            panel = x + (y - x) * fraction + (8 if ac else 0) + offset
            keyboard = (k + (j - k) * fraction) * (1 if ac else 0.7)
            return {"display": max(12, min(100, round(panel))), "keyboard": round(keyboard)}


def preference(name, default):
    try:
        return (STATE / name).read_text().strip()
    except FileNotFoundError:
        return default


def save(name, value):
    STATE.mkdir(mode=0o700, parents=True, exist_ok=True)
    tmp = STATE / f".{name}-{os.getpid()}"
    tmp.write_text(str(value) + "\n")
    tmp.replace(STATE / name)


def automatic(name):
    return preference(name, "auto") == "auto"


def write(device, value):
    # Use the same logind/brightnessctl access as the existing keyboard shortcuts.
    subprocess.run(["brightnessctl", "-q", "-d", device.name, "set", str(value)],
                   check=True, timeout=2)


class Channel:
    def __init__(self, name):
        self.name = name
        self.expected = None

    def adjust(self, pct):
        device = SYS / "class" / DEVICES[self.name]
        if not device.is_dir() or not automatic(self.name):
            self.expected = None
            return
        maximum = int((device / "max_brightness").read_text())
        level = device / "brightness"
        current = int(level.read_text())
        if self.expected is None:
            self.expected = current
            # A user who already turned their keyboard off should not lose that
            # choice. Previously automated zero is identified across restarts.
            if self.name == "keyboard" and current == 0 and preference("keyboard", "") == "":
                save(self.name, "manual")
                return
        target = round(maximum * pct / 100)
        deadband = max(1, round(0.04 * maximum))
        step = max(1, round(maximum * 0.03))
        if abs(target - current) < deadband and target != 0:
            target = current
        while visible() and automatic(self.name):
            if int(level.read_text()) != self.expected:
                # Any outside write wins, including during a transition.
                save(self.name, "manual")
                self.expected = None
                return
            if target == self.expected:
                return
            value = self.expected + max(-step, min(step, target - self.expected))
            if self.name == "keyboard" and value == 0:
                save("keyboard", "auto")
            write(device, value)
            if int(level.read_text()) != value:
                save(self.name, "manual")
                raise ValueError(f"{self.name} readback changed, yielding to manual control")
            self.expected = value
            time.sleep(0.12)


def run():
    channels = [Channel(name) for name in DEVICES]
    filtered = None
    while True:
        try:
            if visible() and any(automatic(name) for name in DEVICES):
                lux = ambient()
                filtered = lux if filtered is None else 0.65 * filtered + 0.35 * lux
                ac = int((SYS / "class/power_supply/macsmc-ac/online").read_text())
                goals = targets(filtered, ac, int(preference("offset", "0")))
                for channel in channels:
                    channel.adjust(goals[channel.name])
            else:
                filtered = None
                for channel in channels:
                    if not automatic(channel.name):
                        channel.expected = None
            time.sleep(6 if filtered is not None else 12)
        except (OSError, ValueError, subprocess.SubprocessError) as err:
            print(err, file=sys.stderr)
            time.sleep(60)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["status", "auto", "manual", "keyboard-auto",
                                          "keyboard-manual", "offset", "run"])
    parser.add_argument("points", type=int, nargs="?")
    args = parser.parse_args()
    if args.action == "run":
        run()
    elif args.action == "offset":
        if args.points is None or abs(args.points) > 25:
            parser.error("Choose an offset between -25 and 25 percentage points")
        save("offset", args.points)
    elif args.action == "status":
        print(json.dumps({"visible": visible(), "lux": ambient(),
                          "offset": int(preference("offset", "0")),
                          **{k: preference(k, "auto") for k in DEVICES}}))
    else:
        name, _, mode = args.action.rpartition("-")
        save(name or "display", mode)


if __name__ == "__main__":
    main()
