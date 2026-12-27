"""Wind-independent straight-leg geometry and constant-wind flight time."""

from __future__ import annotations

from dataclasses import dataclass, field
import math

from sr22_course_simulator.aircraft.state import GeoPosition
from sr22_course_simulator.environment.wind import WindVector
from sr22_course_simulator.errors import ValidationError
from sr22_course_simulator.geometry import enu_displacement
from sr22_course_simulator.nav.wind_triangle import (
    WindCorrectionSolution,
    solve_heading_for_ground_track,
)
from sr22_course_simulator.units import wrap_radians_2pi


@dataclass(frozen=True, slots=True)
class NavLeg:
    """A straight ground leg in the simulator's local ENU approximation."""

    start: GeoPosition
    end: GeoPosition
    distance_m: float = field(init=False)
    course_true_rad: float = field(init=False)

    def __post_init__(self) -> None:
        """Derive distance and clockwise True Course from distinct endpoints."""
        east, north = enu_displacement(self.start, self.end)
        distance = math.hypot(east, north)
        if distance == 0.0:
            raise ValidationError("a zero-length NAV leg has no course")
        object.__setattr__(self, "distance_m", distance)
        object.__setattr__(self, "course_true_rad", wrap_radians_2pi(math.atan2(east, north)))

    def solve(self, *, true_airspeed_mps: float, wind: WindVector) -> NavLegSolution:
        """Solve the leg at a constant horizontal TAS and wind vector."""
        triangle = solve_heading_for_ground_track(
            desired_track_true_rad=self.course_true_rad,
            true_airspeed_mps=true_airspeed_mps,
            wind=wind,
        )
        return NavLegSolution(self, true_airspeed_mps, wind, triangle)


@dataclass(frozen=True, slots=True)
class NavLegSolution:
    """Leg and inputs together with their analytical wind correction."""

    leg: NavLeg
    true_airspeed_mps: float
    wind: WindVector
    triangle: WindCorrectionSolution

    @property
    def ete_s(self) -> float:
        """Estimated time en route in seconds at the solved ground speed."""
        return self.triangle.time_for_distance_s(self.leg.distance_m)
