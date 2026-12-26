"""Expose the shared NAV wind triangle through the existing guidance API."""

from sr22_course_simulator.nav.wind_triangle import (
    WindCorrectionSolution,
    solve_heading_for_ground_track,
)

__all__ = ["WindCorrectionSolution", "solve_heading_for_ground_track"]
