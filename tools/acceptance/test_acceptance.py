"""Loopback device contract tests. No controller or open ports required."""

import unittest

from coyote_peer import Coyote


class DeviceContractTests(unittest.TestCase):
    def setUp(self):
        self.peer = Coyote(6)

    def op(self, kind, value, now=1, **kwargs):
        data = dict(s="fixture", t=kind, v=value, c=0, im=True, p=1)
        data.update(kwargs)
        return self.peer.apply({"m": "device.op", "data": data}, now)

    def test_lease_expiry_and_zero_are_independent(self):
        self.op(4, 6, d=300)
        self.op(4, 2, c=1, d=300)
        self.assertEqual(self.peer.status(1.1), [6, 2])
        self.op(7, 0, now=1.2)
        self.assertEqual(self.peer.status(1.2), [0, 2])
        self.assertEqual(self.peer.status(1.31), [0, 0])

    def test_unleased_or_invalid_frame_is_rejected(self):
        with self.assertRaises(ValueError):
            self.op(0, ["0" * 16], ver=3, d=100)
        self.op(4, 5, d=300)
        with self.assertRaises(ValueError):
            self.op(0, ["abcd"], ver=3, d=100)
        self.assertEqual(self.op(0, ["0" * 16], ver=3, d=100)["reason"], "completed")

    def test_limit_and_invalid_channel_do_not_change_device(self):
        for changes in ({"v": 7}, {"v": -1}, {"c": 2}, {"im": False}, {"d": 1000}):
            params = {"v": 4, "d": 300, **changes}
            with self.assertRaises(ValueError):
                self.op(4, params.pop("v"), **params)
        self.assertEqual(self.peer.status(1), [0, 0])


if __name__ == "__main__":
    unittest.main()
