"""Straight cut to a reference leg in a single local ENU frame."""

from __future__ import annotations

from dataclasses import dataclass
import math

from sr22_course_simulator.aircraft.state import GeoPosition
from sr22_course_simulator.environment.wind import WindVector
from sr22_course_simulator.errors import UnsupportedModelError, ValidationError
from sr22_course_simulator.geometry import displace_position, enu_displacement
from sr22_course_simulator.nav.leg import NavLeg
from sr22_course_simulator.nav.wind_triangle import (
    WindCorrectionSolution,
    solve_heading_for_ground_track,
)

# Allow for round trips through degree conversions and longitude wrapping.
_COORDINATE_ROUNDOFF_M = 2e-8
_POSITION_TOLERANCE_M = 1e-6
_MAX_ENDPOINT_TOLERANCE_M = 0.00025


@dataclass(frozen=True, slots=True)
class InterceptSolution:
    """Ground geometry and constant-wind solution for the cut segment."""

    reference_leg: NavLeg
    cut_start: GeoPosition
    cut_angle_rad: float
    intercept: GeoPosition
    distance_m: float
    triangle: WindCorrectionSolution

    @property
    def ete_s(self) -> float:
        """Time from cut start to intercept, excluding any turn."""
        return self.triangle.time_for_distance_s(self.distance_m)


def solve_intercept(
    *,
    reference_leg: NavLeg,
    cut_start: GeoPosition,
    cut_angle_rad: float,
    true_airspeed_mps: float,
    wind: WindVector,
    extend_course: bool = False,
) -> InterceptSolution:
    """Intersect a forward ray with the leg, optionally extending past its end.

    Cut angle is clockwise positive from reference True Course to cut ground
    track, strictly between -pi and pi. A positive cut approaches from the left.
    Parallel, zero-distance, backwards and out-of-bounds cuts raise ValidationError.
    Wind feasibility errors propagate from the shared wind triangle.
    """
    if not isinstance(extend_course, bool):
        raise ValidationError("extend_course must be a boolean")
    if isinstance(cut_angle_rad, bool) or not -math.pi < cut_angle_rad < math.pi:
        raise ValidationError("cut angle must be finite and strictly between -pi and pi")
    lateral = math.sin(cut_angle_rad)
    if abs(lateral) <= 1e-12:
        raise ValidationError("parallel cut has no unique intercept")

    # Both vectors must share the reference origin. Rebuilding a NavLeg from
    # cut_start would change the mean latitude used for the eastward scale.
    origin = reference_leg.start
    east, north = enu_displacement(origin, cut_start)
    leg_east, leg_north = enu_displacement(origin, reference_leg.end)
    along = (east * leg_east + north * leg_north) / reference_leg.distance_m
    right = (east * leg_north - north * leg_east) / reference_leg.distance_m
    if abs(right) <= _POSITION_TOLERANCE_M:
        raise ValidationError("cut start is already on the reference course")
    distance = -right / lateral
    if distance <= 0:
        raise ValidationError("intercept is behind the cut start")

    station = along + distance * math.cos(cut_angle_rad)
    # The lateral coordinate error is amplified by division by sin(angle).
    # Bound the allowance so nearly parallel cuts cannot absorb a 1 mm miss.
    tolerance = min(
        _MAX_ENDPOINT_TOLERANCE_M,
        max(_POSITION_TOLERANCE_M, _COORDINATE_ROUNDOFF_M / abs(lateral)),
    )
    if station < -tolerance:
        raise ValidationError("intercept precedes the reference leg start")
    if not extend_course and station > reference_leg.distance_m + tolerance:
        raise ValidationError("intercept is beyond the reference leg end")
    if abs(station) <= tolerance:
        intercept = origin
        distance = math.hypot(east, north)
    elif abs(station - reference_leg.distance_m) <= tolerance:
        intercept = reference_leg.end
        distance = math.hypot(east - leg_east, north - leg_north)
    else:
        fraction = station / reference_leg.distance_m
        x, y = fraction * leg_east, fraction * leg_north
        intercept = displace_position(origin, east_m=x, north_m=y)
        if math.dist(enu_displacement(origin, intercept), (x, y)) > _POSITION_TOLERANCE_M:
            raise UnsupportedModelError("intercept is outside the local ENU frame")

    triangle = solve_heading_for_ground_track(
        desired_track_true_rad=reference_leg.course_true_rad + cut_angle_rad,
        true_airspeed_mps=true_airspeed_mps,
        wind=wind,
    )
    return InterceptSolution(reference_leg, cut_start, cut_angle_rad, intercept, distance, triangle)
