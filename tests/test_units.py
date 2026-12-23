import unittest
from demcommon.units import COIN, DECIMALS, format_dem, parse_dem


class UnitsTest(unittest.TestCase):
    def test_constants_are_six_decimals(self):
        self.assertEqual((COIN, DECIMALS), (1_000_000, 6))      # 1 DEM = 1.000.000 Einheiten (eMark src/main.h: COIN)

    def test_format(self):
        self.assertEqual(format_dem(50 * COIN), "50")
        self.assertEqual(format_dem(25_000_000), "25")    # Blocksubvention 25 DEM (src/main.cpp GetProofOfWorkReward)
        self.assertEqual(format_dem(12_500_000), "12.5")
        self.assertEqual(format_dem(1_500_000), "1.5")
        self.assertEqual(format_dem(1), "0.000001")
        self.assertEqual(format_dem(0), "0")
        self.assertEqual(format_dem(-2_250_000), "-2.25")

    def test_parse_roundtrip(self):
        for units in (0, 1, 99, 100, 5_000, 12_500_000, 123_456_789, 2_100_000_000_000):
            self.assertEqual(parse_dem(format_dem(units)), units)

    def test_parse_rejects_bad_input(self):
        for bad in ("", "abc", "1.2.3", "0.0000001", "1e6"):
            with self.assertRaises(ValueError):
                parse_dem(bad)

    def test_format_rejects_float(self):
        with self.assertRaises(TypeError):
            format_dem(1.5)


if __name__ == "__main__":
    unittest.main()
