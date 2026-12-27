"""Straight NAV legs, intercepts and horizontal wind triangles in True reference."""

from sr22_course_simulator.nav.intercept import InterceptSolution, solve_intercept
from sr22_course_simulator.nav.leg import NavLeg, NavLegSolution
from sr22_course_simulator.nav.wind_triangle import (
    WindCorrectionSolution,
    solve_heading_for_ground_track,
)

__all__ = [
    "InterceptSolution",
    "NavLeg",
    "NavLegSolution",
    "WindCorrectionSolution",
    "solve_heading_for_ground_track",
    "solve_intercept",
]
