from django.test import SimpleTestCase

from routeplanner.risk import Risk, assess, classify_rain, classify_snow, classify_wind


class WindTests(SimpleTestCase):
    def test_table_boundaries(self):
        cases = {0: Risk.LOW, 24.9: Risk.LOW, 25: Risk.MODERATE, 34: Risk.MODERATE, 34.6: Risk.MODERATE,
                 35: Risk.HIGH, 44.9: Risk.HIGH, 45: Risk.SEVERE, 54.9: Risk.SEVERE, 55: Risk.NO_TRAVEL, 90: Risk.NO_TRAVEL}
        for mph, expected in cases.items():
            self.assertEqual(classify_wind(mph), expected, mph)


class PrecipTests(SimpleTestCase):
    def test_rain_boundaries(self):
        cases = {0: Risk.LOW, 0.09: Risk.LOW, 0.10: Risk.MODERATE, 0.24: Risk.MODERATE, 0.25: Risk.HIGH,
                 0.49: Risk.HIGH, 0.50: Risk.SEVERE, 1.00: Risk.SEVERE, 1.01: Risk.NO_TRAVEL}
        for v, expected in cases.items():
            self.assertEqual(classify_rain(v), expected, v)

    def test_snow_boundaries(self):
        cases = {0.4: Risk.LOW, 0.5: Risk.MODERATE, 0.99: Risk.MODERATE, 1.0: Risk.HIGH, 1.99: Risk.HIGH,
                 2.0: Risk.SEVERE, 3.0: Risk.SEVERE, 3.01: Risk.NO_TRAVEL}
        for v, expected in cases.items():
            self.assertEqual(classify_snow(v), expected, v)


class LoadRuleTests(SimpleTestCase):
    def test_55_mph_is_no_travel_for_any_load(self):
        self.assertEqual(assess(55, 0, 0, 0).level, Risk.NO_TRAVEL)
        self.assertEqual(assess(60, 0, 0, 1000).level, Risk.NO_TRAVEL)

    def test_45_to_54_heavy_load_is_no_travel(self):
        self.assertEqual(assess(50, 0, 0, 30_001).level, Risk.NO_TRAVEL)
        self.assertEqual(assess(45, 0, 0, 45_000).level, Risk.NO_TRAVEL)
        self.assertEqual(assess(54.9, 0, 0, 80_000).level, Risk.NO_TRAVEL)

    def test_45_to_54_exactly_30000_is_not_over_the_limit(self):
        self.assertEqual(assess(50, 0, 0, 30_000).level, Risk.SEVERE)  # strictly "> 30,000"
        self.assertEqual(assess(50, 0, 0, 10_000).level, Risk.SEVERE)

    def test_35_to_44_heavy_load_is_severe(self):
        a = assess(40, 0, 0, 40_001)
        self.assertEqual(a.level, Risk.SEVERE)
        self.assertEqual(a.driver, "wind")
        self.assertIn("40,000", a.load_rule)

    def test_35_to_44_exactly_40000_stays_high(self):
        a = assess(40, 0, 0, 40_000)
        self.assertEqual(a.level, Risk.HIGH)
        self.assertIsNone(a.load_rule)

    def test_load_rule_never_lowers_a_worse_level(self):
        a = assess(40, 0.6, 0, 50_000)  # rain is Severe too; wind rule also Severe
        self.assertEqual(a.level, Risk.SEVERE)
        self.assertEqual(assess(40, 2.0, 0, 50_000).level, Risk.NO_TRAVEL)  # heavy rain wins

    def test_load_rules_do_not_affect_calm_wind(self):
        self.assertEqual(assess(20, 0, 0, 80_000).level, Risk.LOW)
        self.assertEqual(assess(30, 0, 0, 80_000).level, Risk.MODERATE)


class OverallTests(SimpleTestCase):
    def test_worst_factor_wins_and_is_reported(self):
        a = assess(10, 0.3, 1.2, 20_000)  # rain High, snow High
        self.assertEqual(a.level, Risk.HIGH)
        self.assertEqual(a.driver, "rain")  # tie -> wind > rain > snow
        a = assess(10, 0.3, 2.5, 20_000)
        self.assertEqual((a.level, a.driver), (Risk.SEVERE, "snow"))

    def test_all_low_has_no_driver(self):
        a = assess(5, 0, 0, 30_000)
        self.assertEqual((a.level, a.driver, a.load_rule), (Risk.LOW, None, None))

    def test_load_rule_only_reported_when_wind_sets_level(self):
        a = assess(40, 0.8, 0, 50_000)  # Severe from both; wind wins ties
        self.assertEqual(a.driver, "wind")
        a = assess(40, 1.5, 0, 50_000)  # rain is No Travel
        self.assertEqual((a.driver, a.load_rule), ("rain", None))
