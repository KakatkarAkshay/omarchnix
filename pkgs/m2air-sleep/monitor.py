"""Private system sleep observations. Never change a device's power state."""
import argparse
import gzip
import json
import os
from pathlib import Path
import re
import time

STATE = Path("/var/lib/m2air-sleep")
DRIVERS = {
    "apple-dcp", "aurora", "asahi", "brcmfmac", "hci_bcm4377", "nvme-apple",
    "dwc3-apple", "xhci-hcd", "phy-apple-atc", "thunderbolt-apple-acio",
}
CONFIG = {"APPLE_SOC_SLEEP", "SUSPEND", "NO_HZ_FULL", "RCU_LAZY", "CPU_IDLE"}


def read(path):
    try:
        return path.read_text().strip()
    except (OSError, UnicodeError):
        return None


def number(path):
    try:
        return int(read(path))
    except (ValueError, TypeError):
        return None


def config(path):
    try:
        with gzip.open(path, "rt") as source:
            return dict(re.findall(
                r"^CONFIG_(" + "|".join(CONFIG) + r")=(\w+)$", source.read(), re.M))
    except (OSError, EOFError):
        return None


def store_name(path):
    try:
        dst = Path(path).resolve(strict=True)
        return dst.parts[3] if dst.is_relative_to("/nix/store") else None
    except (OSError, IndexError):
        return None


def runtime_pm(root):
    result = {}
    for bus in ("platform", "pci"):
        for dev in (root / "bus" / bus / "devices").glob("*"):
            try:
                driver = (dev / "driver").readlink().name
            except OSError:
                continue
            if driver in DRIVERS:
                p = dev / "power"
                result[dev.name] = {
                    "driver": driver, "status": read(p / "runtime_status"),
                    "control": read(p / "control"), "wakeup": read(p / "wakeup"),
                    "active_ms": number(p / "runtime_active_time"),
                    "suspended_ms": number(p / "runtime_suspended_time"),
                }
    return result


def domains(root):
    # Optional root-only diagnostic. Never mount debugfs or change permissions.
    text = read(root / "kernel/debug/pm_genpd/pm_genpd_summary")
    if text is None:
        return None
    return dict(re.findall(r"^([a-zA-Z0-9._@:-]+)\s+(on|off-?\d*)\b", text, re.M))


def snapshot(root=Path("/sys"), proc=Path("/proc")):
    power = root / "power"
    supplies = root / "class/power_supply"
    battery = supplies / "macsmc-battery"
    cpu = root / "devices/system/cpu"
    # Wake source names and external products can be user-controlled. Only
    # preserve numeric handles plus an allowlist of built-in wake sources.
    wake = {}
    for dev in (root / "class/wakeup").glob("wakeup[0-9]*"):
        name = read(dev / "name") or ""
        if not re.fullmatch(r"macsmc-(ac|battery|input)|alarmtimer\.\d+\.auto|"
                            r"0000:01:00\.[01]|tps6598x-source-psy-0-00[0-9a-f]{2}|"
                            r"[0-9a-f]+\.(smc|usb|input)|xhci-hcd\.\d+\.auto", name):
            name = dev.name
        wake[name] = {k: number(dev / k) for k in ("wakeup_count", "event_count")}
    stats = power / "suspend_stats"
    irq = number(power / "pm_wakeup_irq")
    result = {
        "boot": read(proc / "sys/kernel/random/boot_id"),
        "kernel": store_name("/run/booted-system/kernel"),
        "generation": store_name("/run/current-system"),
        "config_y": config(proc / "config.gz"),
        "nohz_full": read(cpu / "nohz_full"),
        "cpuidle_driver": read(cpu / "cpuidle/current_driver"),
        "cpuidle_governor": read(cpu / "cpuidle/current_governor"),
        "apple_sleep": {key: read(root / "module/apple_sleep/parameters" / key)
                        for key in ("deep", "boot_auto", "boot_auto_dry", "cluster_power_down")},
        "mem_sleep": read(power / "mem_sleep"),
        "stats": {key: number(stats / key) for key in
                  ("success", "fail", "failed_freeze", "last_failed_errno")},
        "last_failed_step": read(stats / "last_failed_step"),
        "wake_irq": irq, "wake": wake,
        "runtime_pm": runtime_pm(root),
        "genpd": domains(root),
        "cpu_pd_us": {c.name: number(c / "cpuidle/state1/time")
                      for c in cpu.glob("cpu[0-9]*")
                      if read(c / "cpuidle/state1/name") == "CPU PD"},
        "display": {d.name: read(d / "status")
                    for d in (root / "class/drm").glob("card*-*")},
        "usb_devices": sum(1 for d in (root / "bus/usb/devices").glob("*-*")
                           if ":" not in d.name and not d.name.endswith("-0")),
        "typec": sorted(p.name for p in (root / "class/typec").glob("port*-partner")),
        "pd_online": {d.name: number(d / "online") for d in supplies.glob("tps6598x-*")},
        "ac": number(supplies / "macsmc-ac/online"),
        "status": read(battery / "status"),
        "uwh": number(battery / "energy_now"),
        "time": time.time(),
        "suspended": time.clock_gettime(time.CLOCK_BOOTTIME) - time.monotonic(),
    }
    return result


def compare(before, after):
    if not before["boot"] or before["boot"] != after["boot"]:
        return {"result": "different or unknown boot"}
    seconds = round(after["suspended"] - before["suspended"], 3)
    result = {"seconds": seconds}
    for key in ("success", "fail", "failed_freeze"):
        a, b = before["stats"][key], after["stats"][key]
        result[key] = None if a is None or b is None else b - a
    if result["success"] != 1 or result["fail"] != 0 or seconds <= 0:
        return dict(result, result="failed or unverified")
    result.update(result="resumed", wake_irq=after["wake_irq"])
    for key in ("wakeup_count", "event_count"):
        changed = []
        for name, old in before["wake"].items():
            new = after["wake"].get(name, {}).get(key)
            if old[key] is not None and new is not None and new > old[key]:
                changed.append(name)
        result[key] = changed
    if all(s["ac"] == 0 and s["status"] == "Discharging" and
           s["uwh"] is not None and s["uwh"] > 0 for s in (before, after)):
        drop = before["uwh"] - after["uwh"]
        if drop >= 0:
            result["wh"] = drop / 1e6
            if seconds >= 300 and drop > 0:
                result["watts"] = round(result["wh"] * 3600 / seconds, 4)
    return result


def save(path, data):
    tmp = path.with_suffix(".tmp")
    with tmp.open("w") as stream:
        json.dump(data, stream, separators=(",", ":"))
        stream.flush()
        os.fsync(stream.fileno())
    tmp.replace(path)


def observe(state, mode, snap):
    # The boot + invocation pair prevents a failed resume being joined to
    # the next suspend. Unpaired snapshots remain evidence of interruptions.
    path = state / (os.environ["INVOCATION_ID"] + ".json")
    if mode == "pre":
        for old in sorted(state.glob("*.json"), key=lambda p: p.stat().st_mtime)[:-95]:
            old.unlink()
        save(path, {"before": snap})
    else:
        data = json.loads(path.read_text())
        data.update(after=snap, summary=compare(data["before"], snap))
        save(path, data)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("now", "history", "raw", "pre", "post"))
    mode = parser.parse_args().mode
    if mode == "now":
        print(json.dumps(snapshot(), indent=2))
    elif mode in ("history", "raw"):
        if not os.access(STATE, os.R_OK | os.X_OK):
            parser.error("history requires root after the first observed sleep")
        for path in sorted(STATE.glob("*.json"), key=lambda p: p.stat().st_mtime):
            record = json.loads(path.read_text())
            pre = record["before"]
            print(json.dumps(record if mode == "raw" else {
                "start": pre["time"], "kernel": pre["kernel"], "generation": pre["generation"],
                **record.get("summary", {"result": "no post snapshot"})}))
    else:
        os.umask(0o077)
        if not re.fullmatch("[a-f0-9]{32}", os.environ.get("INVOCATION_ID", "")):
            parser.error("observation requires a systemd invocation")
        observe(STATE, mode, snapshot())


if __name__ == "__main__":
    main()
