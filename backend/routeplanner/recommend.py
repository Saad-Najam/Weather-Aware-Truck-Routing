"""Per-route risk summary and route ranking. Pure functions, no I/O.

Ranking (lexicographic, lower is better), following the brief's preference order:

    1. No Travel miles   <- not in the brief's list, but a route you cannot legally/safely
                            drive must always lose to one you can, so it comes first
    2. Severe miles
    3. High miles
    4. Average risk      (distance-weighted, 0=Low .. 4=No Travel, rounded to 0.1)
    5. Travel time       (rounded to the minute)

Miles are rounded to whole miles and the average to one decimal *before* comparing.
Raw floats essentially never tie, which would make criterion 5 unreachable; rounding
makes "effectively equal weather" fall through to "pick the faster route".
"""

from __future__ import annotations

from dataclasses import dataclass

from .risk import Risk


def checkpoint_spans(mile_marks: list[float], total_miles: float) -> list[tuple[float, float]]:
    """Stretch of road each checkpoint is responsible for.

    A checkpoint owns the road from the midpoint with the previous checkpoint to the
    midpoint with the next one; the first starts at mile 0 and the last ends at the
    destination, so the spans tile the whole route exactly.
    """
    n = len(mile_marks)
    spans = []
    for i, m in enumerate(mile_marks):
        start = 0.0 if i == 0 else (mile_marks[i - 1] + m) / 2
        end = total_miles if i == n - 1 else (m + mile_marks[i + 1]) / 2
        spans.append((start, end))
    return spans


@dataclass(frozen=True)
class RiskSummary:
    miles_by_level: dict[Risk, float]
    avg_risk: float
    max_level: Risk
    worst_index: int  # checkpoint index of the first occurrence of the max level

    def miles(self, level: Risk) -> float:
        return self.miles_by_level.get(level, 0.0)


def summarize(spans: list[tuple[float, float]], levels: list[Risk]) -> RiskSummary:
    miles = {lvl: 0.0 for lvl in Risk}
    weighted = 0.0
    total = 0.0
    for (start, end), lvl in zip(spans, levels):
        length = max(0.0, end - start)
        miles[lvl] += length
        weighted += length * int(lvl)
        total += length
    max_level = max(levels) if levels else Risk.LOW
    worst_index = levels.index(max_level) if levels else 0
    return RiskSummary(miles, weighted / total if total else 0.0, max_level, worst_index)


@dataclass(frozen=True)
class Candidate:
    id: str
    label: str
    summary: RiskSummary
    duration_seconds: float


def sort_key(c: Candidate) -> tuple[int, int, int, float, int]:
    s = c.summary
    return (
        round(s.miles(Risk.NO_TRAVEL)),
        round(s.miles(Risk.SEVERE)),
        round(s.miles(Risk.HIGH)),
        round(s.avg_risk, 1),
        round(c.duration_seconds / 60),
    )


def rank(candidates: list[Candidate]) -> list[Candidate]:
    return sorted(candidates, key=sort_key)


def _minutes(seconds: float) -> str:
    m = round(seconds / 60)
    h, m = divmod(m, 60)
    return f"{h}h {m:02d}m" if h else f"{m}m"


def explain(ranked: list[Candidate]) -> str:
    """One-sentence, human-readable reason for the top pick."""
    best = ranked[0]
    if len(ranked) == 1:
        return f"{best.label} is the only route available."

    other = ranked[1]
    a, b = sort_key(best), sort_key(other)
    diff = next(i for i in range(5) if a[i] != b[i]) if a != b else 4
    s_best, s_other = best.summary, other.summary

    if diff == 0:
        why = (
            f"{best.label} has {a[0]} mi of No Travel weather vs {b[0]} mi on {other.label}"
            if a[0]
            else f"{best.label} avoids the {b[0]} mi of No Travel weather on {other.label}"
        )
    elif diff == 1:
        why = f"{best.label} has {a[1]} severe mi vs {b[1]} on {other.label}"
    elif diff == 2:
        why = f"{best.label} has {a[2]} high-risk mi vs {b[2]} on {other.label} (severe miles are equal)"
    elif diff == 3:
        why = (
            f"{best.label} has the lowest average risk ({s_best.avg_risk:.2f} vs "
            f"{s_other.avg_risk:.2f} on {other.label})"
        )
    else:
        why = f"Weather risk is effectively equal across routes, and {best.label} is the quickest"

    fastest = min(ranked, key=lambda c: c.duration_seconds)
    if fastest.id != best.id:
        extra = best.duration_seconds - fastest.duration_seconds
        why += f"; it takes {_minutes(extra)} longer than {fastest.label}, the fastest route"

    if best.summary.miles(Risk.NO_TRAVEL) >= 0.5:
        why += ". Warning: every route still crosses No Travel conditions, so consider delaying departure"
    return why + "."
