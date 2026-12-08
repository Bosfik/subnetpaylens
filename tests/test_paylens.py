"""Offline tests (standard library unittest): known Substrate vectors and the pay split. Run: python -m unittest discover tests"""
import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from paylens.chain import twox128, ss58, compact, dec_vec, dec_identity, xxh64
from paylens import metrics


class Chain(unittest.TestCase):
    def test_twox128_known(self):
        self.assertEqual(twox128("System").hex(), "26aa394eea5630e07c48ae0c9558cef7")
        self.assertEqual(twox128("Timestamp").hex() + twox128("Now").hex(),
                         "f0c365c3cf59d671eb72da0e7a4113c49f1f0515f462cdcf84e0f1d6045dfcbb")

    def test_ss58_alice(self):
        pub = bytes.fromhex("d43593c715fdd31c61141abd04a99fd6822c8558854ccde39a5684e7a56da27d")
        self.assertEqual(ss58(pub), "5GrwvaEF5zXb26Fz9rcQpDWS57CtERHpNehXCPcNoHGKutQY")

    def test_compact(self):
        self.assertEqual(compact(bytes([0x04]), 0), (1, 1))
        self.assertEqual(compact(bytes([0x15, 0x01]), 0), (69, 2))
        self.assertEqual(dec_vec("0x08" + "0100" + "ffff", "<H", 2), [1, 65535])

    def test_identity(self):
        enc = "0x" + "".join(["0c" + b"abc".hex()] + ["00"] * 7)
        self.assertEqual(dec_identity(enc)["name"], "abc")


class Pay(unittest.TestCase):
    def snap(self):
        # 4 UIDs: 0 = owner (miner), 1 = miner A, 2 = miner B (same coldkey as 1), 3 = pure validator
        return {"netuid": 9, "name": "t", "Tempo": 359, "SubnetTAO": 100 * 10**9, "SubnetAlphaIn": 1000 * 10**9,
                "Burn": 10**8, "ImmunityPeriod": 5000, "MaxAllowedUids": 4, "NetworkRegisteredAt": 0, "mechanisms": 1,
                "inc0": [32767, 16384, 16384, 0], "inc1": [], "dividends": [0, 0, 0, 65535],
                "emission": [2 * 10**9, 1 * 10**9, 1 * 10**9, 4 * 10**9],
                "hotkeys": ["HO", "H1", "H2", "HV"], "coldkeys": ["CO", "C1", "C1", "CV"],
                "owner_hotkey": "HO", "owner_coldkey": "CO", "reg_block": [0, 0, 10**7, 0]}

    def test_split_and_capture(self):
        m = metrics.subnet_metrics(self.snap(), block=10**7 + 100)
        epd = 7200 / 360
        self.assertAlmostEqual(m["miner_pay_tao_day"], 4 * epd * 0.1, places=6)   # 4 alpha/epoch x 20 epochs x 0.1 tau
        self.assertEqual(m["owner_capture_pct"], 50.0)
        self.assertEqual(m["paid_coldkeys_ext"], 1)          # UIDs 1 and 2 share coldkey C1
        self.assertEqual(m["top1_ck_pct"], 100.0)
        self.assertIn("CAPTURED", m["flags"]); self.assertIn("WINNER-TAKES-ALL", m["flags"])
        self.assertEqual(m["newcomer_pay_pct"], 50.0)        # UID 2 registered inside the 30-day window
        self.assertEqual(m["validators_paid"], 1)


if __name__ == "__main__":
    unittest.main()
