import copy
import json
import os
from pathlib import Path
import tempfile
import unittest

import monitor


class Observations(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for key, value in {
            "sys/kernel/random/boot_id": "boot",
            "power/suspend_stats/success": "3",
            "power/suspend_stats/fail": "1",
            "power/suspend_stats/failed_freeze": "1",
            "class/power_supply/macsmc-battery/energy_now": "30000000",
            "class/power_supply/macsmc-battery/status": "Discharging",
            "class/power_supply/macsmc-ac/online": "0",
            "class/wakeup/wakeup2/name": "private-device-name",
            "class/wakeup/wakeup2/event_count": "3",
            "kernel/debug/pm_genpd/pm_genpd_summary": "agx   off-0\n   /devices/metadata active",
            "bus/platform/devices/test.gpu/power/runtime_status": "unsupported",
        }.items():
            f = self.root / key
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(value)
        (self.root / "bus/platform/devices/test.gpu/driver").symlink_to("../../drivers/aurora")
        self.before = monitor.snapshot(self.root, self.root)
        self.after = copy.deepcopy(self.before)
        self.after["suspended"] += 7200
        self.after["stats"]["success"] += 1
        self.after["time"] -= 3600
        self.after["uwh"] -= 1000000
        self.after["wake"]["wakeup2"]["event_count"] += 1

    def test_suspend_clock_and_private_snapshot(self):
        data = monitor.compare(self.before, self.after)
        self.assertEqual((data["seconds"], data["watts"]), (7200, 0.5))
        self.assertEqual(data["event_count"], ["wakeup2"])
        self.assertEqual(data["wakeup_count"], [])
        self.assertNotIn("private-device-name", json.dumps(self.after))
        self.assertEqual(self.after["runtime_pm"]["test.gpu"]["status"], "unsupported")
        self.assertEqual(self.after["genpd"], {"agx": "off-0"})

    def test_uncertain_pairs_never_report_watts(self):
        for changes in ({"boot": "other"}, {"ac": None}, {"ac": 1}, {"status": "Charging"},
                        {"uwh": 31000000}, {"uwh": 0}, {"uwh": None}, {"uwh": 30000000},
                        {"suspended": self.before["suspended"] + 60}):
            self.assertNotIn("watts", monitor.compare(self.before, self.after | changes))

    def test_failures(self):
        self.after["stats"].update(success=3, fail=2, failed_freeze=2)
        data = monitor.compare(self.before, self.after)
        self.assertEqual(data["failed_freeze"], 1)
        self.assertNotIn("wh", data)

    def test_pairing_retention(self):
        for n in range(100):
            os.environ["INVOCATION_ID"] = f"{n:032x}"
            monitor.observe(self.root, "pre", self.before)
        monitor.observe(self.root, "post", self.after)
        rows = [json.loads(p.read_text()) for p in self.root.glob("*.json")]
        self.assertEqual(len(rows), 96)
        self.assertEqual([r["summary"]["wh"] for r in rows if "after" in r], [1.0])


if __name__ == "__main__":
    unittest.main()
