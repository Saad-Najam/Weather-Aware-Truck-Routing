from django.test import SimpleTestCase

from routeplanner.recommend import Candidate, checkpoint_spans, explain, rank, summarize
from routeplanner.risk import Risk


def cand(cid, levels, duration_h, spans=None):
    spans = spans or [(i * 10.0, (i + 1) * 10.0) for i in range(len(levels))]
    return Candidate(cid, f"Route {cid}", summarize(spans, levels), duration_h * 3600)


class SpanTests(SimpleTestCase):
    def test_spans_tile_the_route(self):
        spans = checkpoint_spans([0, 25, 50, 60], 60)
        self.assertEqual(spans, [(0, 12.5), (12.5, 37.5), (37.5, 55), (55, 60)])
        self.assertAlmostEqual(sum(e - s for s, e in spans), 60)


class SummaryTests(SimpleTestCase):
    def test_miles_and_weighted_average(self):
        s = summarize([(0, 10), (10, 40)], [Risk.LOW, Risk.SEVERE])
        self.assertEqual(s.miles(Risk.SEVERE), 30)
        self.assertAlmostEqual(s.avg_risk, (0 * 10 + 3 * 30) / 40)
        self.assertEqual((s.max_level, s.worst_index), (Risk.SEVERE, 1))


class RankTests(SimpleTestCase):
    def test_no_travel_beats_everything(self):
        blocked = cand("A", [Risk.NO_TRAVEL, Risk.LOW, Risk.LOW], 5)
        severe = cand("B", [Risk.SEVERE, Risk.SEVERE, Risk.SEVERE], 9)
        self.assertEqual(rank([blocked, severe])[0].id, "B")

    def test_severe_then_high_then_avg_then_time(self):
        fewer_severe = cand("A", [Risk.SEVERE, Risk.LOW, Risk.LOW], 10)
        more_severe = cand("B", [Risk.SEVERE, Risk.SEVERE, Risk.LOW], 5)
        self.assertEqual(rank([more_severe, fewer_severe])[0].id, "A")

        fewer_high = cand("C", [Risk.HIGH, Risk.LOW, Risk.LOW], 10)
        more_high = cand("D", [Risk.HIGH, Risk.HIGH, Risk.LOW], 5)
        self.assertEqual(rank([more_high, fewer_high])[0].id, "C")

        # same severe/high miles -> lower average risk wins even if slower
        low_avg = cand("E", [Risk.LOW, Risk.LOW, Risk.LOW], 10)
        mod_avg = cand("F", [Risk.MODERATE, Risk.MODERATE, Risk.MODERATE], 5)
        self.assertEqual(rank([mod_avg, low_avg])[0].id, "E")

    def test_time_breaks_ties_once_risk_is_rounded_equal(self):
        slow = cand("A", [Risk.LOW] * 10, 8)
        fast = cand("B", [Risk.LOW] * 9 + [Risk.MODERATE], 6)  # avg 0.1 vs 0.0 -> rounds 0.1 vs 0.0
        self.assertEqual(rank([slow, fast])[0].id, "A")
        near = cand("C", [Risk.LOW] * 30 + [Risk.MODERATE], 6, spans=[(i * 10.0, (i + 1) * 10.0) for i in range(31)])
        far = cand("D", [Risk.LOW] * 31, 8, spans=[(i * 10.0, (i + 1) * 10.0) for i in range(31)])
        self.assertEqual(round(near.summary.avg_risk, 1), 0.0)  # 0.03 rounds away
        self.assertEqual(rank([far, near])[0].id, "C")  # equal after rounding -> faster wins


class ExplainTests(SimpleTestCase):
    def test_reason_mentions_severe_miles_and_time_penalty(self):
        a = cand("A", [Risk.SEVERE, Risk.LOW], 5)
        b = cand("B", [Risk.LOW, Risk.LOW], 6)
        text = explain(rank([a, b]))
        self.assertIn("Route B has 0 severe mi vs 10 on Route A", text)
        self.assertIn("1h 00m longer than Route A", text)

    def test_warns_when_everything_is_blocked(self):
        text = explain(rank([cand("A", [Risk.NO_TRAVEL], 5), cand("B", [Risk.NO_TRAVEL], 6)]))
        self.assertIn("delaying departure", text)

    def test_single_route(self):
        self.assertIn("only route", explain([cand("A", [Risk.LOW], 1)]))
