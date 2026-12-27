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

    def time_for_distance_s(self, distance_m: float) -> float:
        """Return flight time in seconds along this ground track at constant GS."""
        if not math.isfinite(distance_m) or distance_m < 0:
            raise ValidationError("ground distance must be finite and non-negative")
        return distance_m / self.ground_speed_mps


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
    # Cardinal projections are exact component swaps/sign changes. Do not
    # round a representable wind on either side of TAS to the limiting case.
    cardinal = track % (math.pi / 2) == 0.0
    if cardinal:
        along_east = round(along_east)
        along_north = round(along_north)
    wind_along = wind.east_mps * along_east + wind.north_mps * along_north
    wind_cross = wind.east_mps * along_north - wind.north_mps * along_east
    # Allow for separate degree conversions of wind and track plus ENU
    # projection. Resolve the boundary before sqrt magnifies roundoff.
    roundoff = 16 * math.ulp(speed)
    if not cardinal and abs(abs(wind_cross) - speed) <= roundoff:
        wind_cross = math.copysign(speed, wind_cross)
    elif abs(wind_cross) > speed:
        raise UnsupportedModelError("crosswind exceeds TAS; desired ground track is infeasible")

    # Even on cardinal tracks, meteorological FROM conversion can leave a
    # tiny apparent tailwind. Without a tailwind TAS must exceed wind speed.
    # A single ENU component gives the speed directly. Reconstructing it
    # from two components can lose a few ulps even for a cardinal track.
    axial = cardinal and min(abs(wind_cross), abs(wind_along)) <= roundoff
    limit = speed if axial else speed - roundoff
    if wind_along <= roundoff and wind.horizontal_speed_mps >= limit:
        raise UnsupportedModelError("wind prevents positive progress on desired ground track")

    # Factor TAS² - crosswind² to retain a small positive difference without
    # squaring either speed or overflowing their sum.
    cross = abs(wind_cross)
    air_along = speed * math.sqrt(((speed - cross) / speed) * (1.0 + cross / speed))
    ground_speed = air_along + wind_along
    if not math.isfinite(ground_speed):
        raise UnsupportedModelError("ground speed must be finite")
    if ground_speed <= 0.0:
        raise UnsupportedModelError("headwind prevents positive progress on desired ground track")
    heading = wrap_radians_2pi(track + math.atan2(-wind_cross, air_along))
    return WindCorrectionSolution(
        desired_track_true_rad=track,
        required_heading_true_rad=heading,
        ground_speed_mps=ground_speed,
        crosswind_mps=wind_cross,
    )
