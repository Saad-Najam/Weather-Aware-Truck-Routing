"""Weather risk classification.

Pure functions, no I/O. This is the single source of truth for the risk rules
in the assessment brief; the frontend only renders levels it receives.

Boundary convention
-------------------
The brief's table has gaps/overlaps at the edges (e.g. wind "25-34" then
"35-44", rain "0.10-0.25" then "0.25-0.50"). Forecast values are continuous
floats, so we use half-open intervals with the *lower bound inclusive*:

    wind  : <25 Low | <35 Moderate | <45 High | <55 Severe | >=55 No Travel
    rain  : <0.10 Low | <0.25 Moderate | <0.50 High | <=1.00 Severe | >1.00 No Travel
    snow  : <0.5 Low  | <1.0  Moderate | <2.0  High | <=3.0  Severe | >3.0  No Travel

The top edges of rain/snow follow the brief literally (">1.00" and ">3.0" are
No Travel, so exactly 1.00 / 3.0 is still Severe).

Load rules (strict ">" as written in the brief), applied to wind only:
    wind >= 55                    -> No Travel (any load)
    45 <= wind < 55 and > 30,000  -> No Travel
    35 <= wind < 45 and > 40,000  -> Severe (never lowers a worse level)
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import IntEnum


class Risk(IntEnum):
    LOW = 0
    MODERATE = 1
    HIGH = 2
    SEVERE = 3
    NO_TRAVEL = 4

    @property
    def label(self) -> str:
        return {
            Risk.LOW: "Low",
            Risk.MODERATE: "Moderate",
            Risk.HIGH: "High",
            Risk.SEVERE: "Severe",
            Risk.NO_TRAVEL: "No Travel",
        }[self]

    @property
    def key(self) -> str:
        return self.name.lower()


# Wind speed (mph): upper-exclusive cut-offs for Low, Moderate, High, Severe.
WIND_CUTOFFS = (25.0, 35.0, 45.0, 55.0)
# Rain / snow (in/hr): Low, Moderate, High are upper-exclusive; Severe is
# upper-inclusive (the brief says ">1.00" / ">3.0" for No Travel).
RAIN_CUTOFFS = (0.10, 0.25, 0.50, 1.00)
SNOW_CUTOFFS = (0.5, 1.0, 2.0, 3.0)

HEAVY_LOAD_NO_TRAVEL_LB = 30_000  # with 45-54 mph wind
HEAVY_LOAD_SEVERE_LB = 40_000  # with 35-44 mph wind


def classify_wind(mph: float) -> Risk:
    low, moderate, high, severe = WIND_CUTOFFS
    if mph < low:
        return Risk.LOW
    if mph < moderate:
        return Risk.MODERATE
    if mph < high:
        return Risk.HIGH
    if mph < severe:
        return Risk.SEVERE
    return Risk.NO_TRAVEL


def _classify_precip(value: float, cutoffs: tuple[float, float, float, float]) -> Risk:
    low, moderate, high, severe = cutoffs
    if value < low:
        return Risk.LOW
    if value < moderate:
        return Risk.MODERATE
    if value < high:
        return Risk.HIGH
    if value <= severe:
        return Risk.SEVERE
    return Risk.NO_TRAVEL


def classify_rain(in_per_hr: float) -> Risk:
    return _classify_precip(in_per_hr, RAIN_CUTOFFS)


def classify_snow(in_per_hr: float) -> Risk:
    return _classify_precip(in_per_hr, SNOW_CUTOFFS)


def apply_wind_load_rules(wind_mph: float, load_lb: float, base: Risk) -> tuple[Risk, str | None]:
    """Escalate the wind level using the load rules.

    Returns (level, rule_text). rule_text is only set when a load rule
    actually raised the level.
    """
    level, rule = base, None
    if 45.0 <= wind_mph < 55.0 and load_lb > HEAVY_LOAD_NO_TRAVEL_LB:
        level, rule = Risk.NO_TRAVEL, f"Wind 45-54 mph with load over {HEAVY_LOAD_NO_TRAVEL_LB:,} lb"
    elif 35.0 <= wind_mph < 45.0 and load_lb > HEAVY_LOAD_SEVERE_LB:
        level, rule = Risk.SEVERE, f"Wind 35-44 mph with load over {HEAVY_LOAD_SEVERE_LB:,} lb"
    if level > base:
        return level, rule
    return base, None


@dataclass(frozen=True)
class Assessment:
    level: Risk
    wind: Risk  # wind level *including* load rules
    rain: Risk
    snow: Risk
    driver: str | None  # "wind" | "rain" | "snow" | None when everything is Low
    load_rule: str | None


def assess(wind_mph: float, rain_in_hr: float, snow_in_hr: float, load_lb: float) -> Assessment:
    """Overall risk at a point = worst of wind / rain / snow after load rules."""
    wind, load_rule = apply_wind_load_rules(wind_mph, load_lb, classify_wind(wind_mph))
    rain = classify_rain(rain_in_hr)
    snow = classify_snow(snow_in_hr)

    level = max(wind, rain, snow)
    driver = None
    if level > Risk.LOW:
        # Ties resolve wind > rain > snow (wind is the one the load rules touch).
        driver = next(name for name, lvl in (("wind", wind), ("rain", rain), ("snow", snow)) if lvl == level)
    if driver != "wind":
        load_rule = None  # a load rule only matters when wind is what sets the level
    return Assessment(level, wind, rain, snow, driver, load_rule)
