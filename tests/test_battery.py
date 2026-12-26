"""Finishing-round tests: the optional Win32 battery read (answer A6).

The sampler battery dimension is injectable, so laptop and desktop
behaviour is exercised without needing either machine: a battery present
reports its state, and a machine without one carries reason "no battery"
without ever raising. The default reader is also probed on the real
machine here, where only its shape is asserted.
"""

import os
import shutil
import tempfile
import unittest

from tephra.app import TephraApp
from tephra.hw import HardwareSampler

SMI_FIXTURE = "NVIDIA GeForce RTX 4090, 45, 120.5, 8192, 24576, 4\n"


class BatterySamplingTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="tephra-f3-")
        self.app = TephraApp(os.path.join(self.tmp, "data"),
                             service_mode="web")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _sampler(self, battery):
        return HardwareSampler(self.app,
                               run_command=lambda cmd: SMI_FIXTURE,
                               battery_reader=lambda: dict(battery))

    def test_battery_present_reports_state(self):
        sampler = self._sampler({"available": True, "reason": None,
                                 "source": "windows-api",
                                 "ac_line_status": 1, "charging": True,
                                 "percent": 87})
        snap = sampler.sample()
        self.assertTrue(snap["battery"]["available"])
        self.assertEqual(snap["battery"]["percent"], 87)
        items = [u["item"] for u in snap["unavailable"]]
        self.assertNotIn("battery", items)

    def test_no_battery_carries_reason_without_error(self):
        sampler = self._sampler({"available": False, "reason": "no battery",
                                 "source": "windows-api",
                                 "ac_line_status": 1, "charging": False,
                                 "percent": None})
        snap = sampler.sample()
        self.assertFalse(snap["battery"]["available"])
        reasons = {u["item"]: u["reason"] for u in snap["unavailable"]}
        self.assertEqual(reasons.get("battery"), "no battery")
        # the rest of the snapshot stays complete
        self.assertTrue(snap["gpu"]["available"])
        self.assertIn("energy_mwh", snap)

    def test_battery_failure_does_not_break_energy(self):
        sampler = self._sampler({"available": False,
                                 "reason": "power status api failed",
                                 "source": "windows-api"})
        first = sampler.sample()
        self.assertEqual(first["energy_mwh"], 0.0)
        second = sampler.sample()
        self.assertIn("energy_mwh", second)

    def test_default_reader_is_quiet_on_this_machine(self):
        # the real Win32 poll must never raise; a desktop reports
        # "no battery", a laptop reports state -- either is acceptable
        sampler = HardwareSampler(self.app,
                                  run_command=lambda cmd: SMI_FIXTURE)
        snap = sampler.sample()
        self.assertIn("available", snap["battery"])
        if not snap["battery"]["available"]:
            self.assertTrue(snap["battery"]["reason"])


if __name__ == "__main__":
    unittest.main()
