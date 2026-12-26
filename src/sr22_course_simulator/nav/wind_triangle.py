"""Analytical horizontal wind triangle shared by NAV and path guidance."""

from __future__ import annotations

from dataclasses import dataclass
import math

from sr22_course_simulator.environment.wind import WindVector
from sr22_course_simulator.errors import UnsupportedModelError, ValidationError
from sr22_course_simulator.units import signed_angle_difference_rad, wrap_radians_2pi


@dataclass(frozen=True, slots=True)
class WindCorrectionSolution:
    """True bearings and horizontal speeds, with rightward wind positive."""

    desired_track_true_rad: float
    required_heading_true_rad: float
    ground_speed_mps: float
    crosswind_mps: float

    @property
    def wca_rad(self) -> float:
        """Signed turn from desired track to required heading, positive right."""
        return signed_angle_difference_rad(self.required_heading_true_rad, self.desired_track_true_rad)


def solve_heading_for_ground_track(
    *,
    desired_track_true_rad: float,
    true_airspeed_mps: float,
    wind: WindVector,
) -> WindCorrectionSolution:
    """
    Determine the heading and ground speed required to maintain a desired ground track.

    Parameters:
        desired_track_true_rad (float): Desired true ground track in radians.
        true_airspeed_mps (float): True airspeed in meters per second.
        wind (WindVector): Wind velocity toward the east and north in meters per second.

    Returns:
        WindCorrectionSolution: The wrapped desired track, required true heading,
            ground speed, and right-side crosswind component.

    Raises:
        ValidationError: If the track or airspeed is not finite, or the airspeed is
            not positive.
        UnsupportedModelError: If the crosswind exceeds true airspeed or the
            headwind prevents positive progress along the desired track.
    """

    track = float(desired_track_true_rad)
    speed = float(true_airspeed_mps)
    if not math.isfinite(track) or not math.isfinite(speed) or speed <= 0.0:
        raise ValidationError("desired track must be finite and TAS must be positive")
    track = wrap_radians_2pi(track)
    if wind.east_mps == 0.0 and wind.north_mps == 0.0:
        return WindCorrectionSolution(track, track, speed, 0.0)

    along_east = math.sin(track)
    along_north = math.cos(track)
    wind_along = wind.east_mps * along_east + wind.north_mps * along_north
    wind_cross = wind.east_mps * along_north - wind.north_mps * along_east
    # Allow for separate degree conversions of wind and track plus ENU
    # projection. Resolve the boundary before sqrt magnifies roundoff.
    tolerance = 16 * math.ulp(speed)
    if abs(abs(wind_cross) - speed) <= tolerance:
        wind_cross = math.copysign(speed, wind_cross)
    elif abs(wind_cross) > speed:
        raise UnsupportedModelError("crosswind exceeds TAS; desired ground track is infeasible")

    # With no tailwind, progress requires TAS > horizontal wind speed.
    if wind_along <= tolerance and wind.horizontal_speed_mps >= speed - tolerance:
        raise UnsupportedModelError("wind prevents positive progress on desired ground track")

    air_along = speed * math.sqrt(1.0 - (wind_cross / speed) ** 2)
    ground_speed = air_along + wind_along
    if ground_speed <= 0.0:
        raise UnsupportedModelError("headwind prevents positive progress on desired ground track")
    heading = wrap_radians_2pi(track + math.atan2(-wind_cross, air_along))
    return WindCorrectionSolution(
        desired_track_true_rad=track,
        required_heading_true_rad=heading,
        ground_speed_mps=ground_speed,
        crosswind_mps=wind_cross,
    )
