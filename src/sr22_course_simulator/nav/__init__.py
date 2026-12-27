"""Straight NAV legs and horizontal wind triangles in True reference."""

from sr22_course_simulator.nav.leg import NavLeg, NavLegSolution
from sr22_course_simulator.nav.wind_triangle import (
    WindCorrectionSolution,
    solve_heading_for_ground_track,
)

__all__ = [
    "NavLeg",
    "NavLegSolution",
    "WindCorrectionSolution",
    "solve_heading_for_ground_track",
]
