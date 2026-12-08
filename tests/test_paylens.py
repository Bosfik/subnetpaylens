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
                "Burn": 10**8, "ImmunityPeriod": 5000, "SubnetTaoInEmission": 0, "MaxAllowedUids": 4, "NetworkRegisteredAt": 0, "mechanisms": 1,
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


class Operators(unittest.TestCase):
    def network(self):
        # two subnets built from the same factory; coldkey C1 mines on both, C2 only on subnet 10
        a = Pay.snap(None)
        b = dict(Pay.snap(None), netuid=10, coldkeys=["CO", "C1", "C2", "CV"], inc0=[0, 16384, 49151, 0],
                 emission=[0, 1 * 10**9, 3 * 10**9, 4 * 10**9])
        return {"block": 10**7 + 100, "subnets": {"9": a, "10": b}}

    def test_cross_subnet_operators(self):
        snap = self.network()
        ops, s = metrics.network_operators(snap, metrics.coldkey_first_seen(snap))
        by = {o["coldkey"]: o for o in ops}
        self.assertEqual(set(by), {"C1", "C2"})                 # owner coldkey CO and validator CV are not miners' external pay
        self.assertEqual(by["C1"]["subnets_paid"], 2)
        self.assertEqual(by["C1"]["subnets_top1"], 1)           # top on subnet 9; C2 tops subnet 10
        self.assertEqual(by["C2"]["top1_netuids"], [10])
        self.assertAlmostEqual(by["C1"]["pay_tao_day"], (2 + 1) * 20 * 0.1, places=6)
        self.assertAlmostEqual(by["C2"]["pay_tao_day"], 3 * 20 * 0.1, places=6)
        self.assertEqual(s["multi_subnet_operators"], 1)
        self.assertAlmostEqual(sum(o["share_pct"] for o in ops), 100.0, places=1)

    def test_count_check_only_for_full_reads(self):
        snap = self.network()
        snap["total_networks"] = 3          # root + 2 subnets: a full read
        self.assertIs(metrics.checks(snap)["count_ok"], True)
        snap["total_networks"] = 136        # 2 of 135 subnets read with --netuid
        snap["partial"] = True
        self.assertEqual(metrics.checks(snap)["count_ok"], "n/a (partial read)")
        snap["partial"] = False             # a full read that came back short is a real mismatch
        self.assertIs(metrics.checks(snap)["count_ok"], False)

    def test_badge(self):
        from paylens import report
        m = metrics.subnet_metrics(Pay.snap(None), block=10**7 + 100)
        svg = report.badge_svg(m, 10**7 + 100)
        self.assertTrue(svg.startswith("<svg") and svg.endswith("</svg>"))
        self.assertIn("owner 50%", svg)
        self.assertIn(report.BADGE_COLOR["CAPTURED"], svg)      # CAPTURED outranks WINNER-TAKES-ALL


if __name__ == "__main__":
    unittest.main()
