"""Analytical cases for local NAV geometry and wind triangles."""

import math
import unittest

from sr22_course_simulator.aircraft import GeoPosition
from sr22_course_simulator.environment import ConstantWind, NoWind, WindVector
from sr22_course_simulator.errors import UnsupportedModelError, ValidationError
from sr22_course_simulator.geometry import displace_position
from sr22_course_simulator.nav import NavLeg, solve_heading_for_ground_track
from sr22_course_simulator.simulation.physics import add_wind, air_velocity_enu
from sr22_course_simulator.units import (
    knots_to_metres_per_second,
    metres_per_second_to_knots,
    signed_angle_difference_rad,
)


class NavLegTests(unittest.TestCase):
    origin = GeoPosition(31.0, 131.0)

    def leg(self, east_m: float, north_m: float) -> NavLeg:
        end = displace_position(self.origin, east_m=east_m, north_m=north_m)
        return NavLeg(self.origin, end)

    def test_calm_cardinal_and_oblique_legs(self) -> None:
        calm = NoWind().velocity_at(self.origin, altitude_m=0.0, time_s=0.0)
        for east, north, course in (
            (0, 1000, 0.0),
            (1000, 0, math.pi / 2),
            (0, -1000, math.pi),
            (-1000, 0, 3 * math.pi / 2),
            (6, 1000, math.atan(0.006)),
        ):
            with self.subTest(east=east, north=north):
                leg = self.leg(east, north)
                self.assertAlmostEqual(leg.distance_m, math.hypot(east, north))
                self.assertAlmostEqual(leg.course_true_rad, course, places=11)
                result = leg.solve(true_airspeed_mps=50.0, wind=calm)
                self.assertIs(result.leg, leg)
                self.assertEqual(result.true_airspeed_mps, 50.0)
                self.assertEqual(result.wind, calm)
                self.assertEqual(result.triangle.desired_track_true_rad, leg.course_true_rad)
                self.assertEqual(result.triangle.required_heading_true_rad, leg.course_true_rad)
                self.assertEqual(result.triangle.wca_rad, 0.0)
                self.assertEqual(result.triangle.ground_speed_mps, 50.0)
                self.assertEqual(result.ete_s, leg.distance_m / 50.0)

    def test_zero_length_has_no_course(self) -> None:
        with self.assertRaises(ValidationError):
            NavLeg(self.origin, self.origin)

    def test_reciprocal_legs_swap_headwind_and_tailwind(self) -> None:
        outbound = self.leg(3000, 0)
        inbound = NavLeg(outbound.end, outbound.start)
        self.assertAlmostEqual(outbound.distance_m, inbound.distance_m)
        wind = ConstantWind.from_meteorological(from_direction_deg_true=90, speed_mps=10).vector
        for leg, degrees, gs, ete in ((outbound, 90, 40, 75), (inbound, 270, 60, 50)):
            with self.subTest(degrees=degrees):
                result = leg.solve(true_airspeed_mps=50, wind=wind)
                self.assertAlmostEqual(leg.course_true_rad, math.radians(degrees))
                self.assertAlmostEqual(result.triangle.required_heading_true_rad, leg.course_true_rad)
                self.assertAlmostEqual(result.triangle.wca_rad, 0.0)
                self.assertAlmostEqual(result.triangle.ground_speed_mps, gs)
                self.assertAlmostEqual(result.ete_s, ete)

    def test_crosswinds_from_both_sides_of_northbound_course(self) -> None:
        leg = self.leg(0, 3000)
        for direction, sign in ((90, 1), (270, -1)):
            with self.subTest(direction=direction):
                wind = ConstantWind.from_meteorological(
                    from_direction_deg_true=direction, speed_mps=30,
                )
                result = leg.solve(true_airspeed_mps=50, wind=wind.vector)
                triangle = result.triangle
                wca = sign * math.atan(3 / 4)
                self.assertEqual(leg.course_true_rad, 0.0)
                self.assertAlmostEqual(triangle.crosswind_mps, -sign * 30)
                self.assertAlmostEqual(triangle.wca_rad, wca)
                self.assertAlmostEqual(triangle.required_heading_true_rad, wca % math.tau)
                self.assertAlmostEqual(triangle.ground_speed_mps, 40)
                self.assertAlmostEqual(result.ete_s, 75)

    def test_combined_crosswind_and_headwind_on_oblique_leg(self) -> None:
        # Track (0.6, 0.8), right (0.8, -0.6). Wind is 30 right and 10 back.
        leg = self.leg(1800, 2400)
        wind = WindVector(18, -26, up_mps=2)
        result = leg.solve(true_airspeed_mps=50, wind=wind)
        triangle = result.triangle
        self.assertAlmostEqual(leg.course_true_rad, math.atan(3 / 4))
        self.assertAlmostEqual(triangle.wca_rad, -math.atan(3 / 4))
        self.assertAlmostEqual(signed_angle_difference_rad(triangle.required_heading_true_rad, 0), 0)
        self.assertAlmostEqual(triangle.ground_speed_mps, 30)
        self.assertAlmostEqual(result.ete_s, 100)
        air = air_velocity_enu(
            true_airspeed_mps=50,
            heading_true_rad=triangle.required_heading_true_rad,
            flight_path_angle_rad=0,
        )
        ground = add_wind(air, wind)
        self.assertAlmostEqual(ground.east_mps, 18)
        self.assertAlmostEqual(ground.north_mps, 24)

    def test_knots_and_si_inputs_agree(self) -> None:
        leg = self.leg(0, 1852)
        wind = ConstantWind.from_meteorological_knots(from_direction_deg_true=90, speed_kt=60)
        result = leg.solve(true_airspeed_mps=knots_to_metres_per_second(100), wind=wind.vector)
        si = leg.solve(true_airspeed_mps=100 * 1852 / 3600, wind=WindVector(-60 * 1852 / 3600, 0))
        self.assertAlmostEqual(result.triangle.wca_rad, si.triangle.wca_rad)
        self.assertAlmostEqual(metres_per_second_to_knots(result.triangle.ground_speed_mps), 80)
        self.assertAlmostEqual(result.ete_s, si.ete_s)
        self.assertAlmostEqual(result.ete_s, 45)

    def test_infeasible_wind_propagates_from_triangle(self) -> None:
        leg = self.leg(0, 1000)
        for wind in (WindVector(51, 20), WindVector(0, -50), WindVector(0, -51), WindVector(30, -40)):
            with self.subTest(wind=wind), self.assertRaises(UnsupportedModelError):
                leg.solve(true_airspeed_mps=50, wind=wind)

    def test_crosswind_equal_to_tas_with_tailwind(self) -> None:
        result = self.leg(0, 1000).solve(true_airspeed_mps=50, wind=WindVector(50, 10))
        self.assertAlmostEqual(result.triangle.wca_rad, -math.pi / 2)
        self.assertAlmostEqual(result.triangle.ground_speed_mps, 10)
        self.assertAlmostEqual(result.ete_s, 100)


class WindTriangleTests(unittest.TestCase):
    def test_cardinal_tracks_preserve_adjacent_speed_limits(self) -> None:
        below = math.nextafter(50.0, 0.0)
        above = math.nextafter(50.0, math.inf)
        for degrees, east, north in ((0, 0, 1), (90, 1, 0), (180, 0, -1), (270, -1, 0)):
            with self.subTest(degrees=degrees):
                track = math.radians(degrees)
                headwind = WindVector(-below * east, -below * north)
                crosswind = WindVector(below * north, -below * east)
                for wind, gs in (
                    (headwind, 50 - below),
                    (crosswind, math.sqrt((50 - below) * (50 + below))),
                ):
                    result = solve_heading_for_ground_track(
                        desired_track_true_rad=track, true_airspeed_mps=50, wind=wind,
                    )
                    self.assertTrue(math.isclose(result.ground_speed_mps, gs, rel_tol=1e-12))
                with self.assertRaises(UnsupportedModelError):
                    solve_heading_for_ground_track(
                        desired_track_true_rad=track,
                        true_airspeed_mps=50,
                        wind=WindVector(above * north + east, -above * east + north),
                    )

    def test_overflowing_ground_speed_is_unsupported(self) -> None:
        with self.assertRaisesRegex(UnsupportedModelError, "finite"):
            solve_heading_for_ground_track(
                desired_track_true_rad=0, true_airspeed_mps=1.7e308, wind=WindVector(0, 1.7e308),
            )

    def test_rotating_limiting_crosswind_and_tailwind_preserves_progress(self) -> None:
        for degrees in (1, 4, 180, 270):
            track = math.radians(degrees)
            east, north = math.sin(track), math.cos(track)
            # Rotate 10 m/s forward and 50 m/s right into ENU.
            wind = WindVector(10 * east + 50 * north, 10 * north - 50 * east)
            with self.subTest(degrees=degrees):
                triangle = solve_heading_for_ground_track(
                    desired_track_true_rad=track, true_airspeed_mps=50, wind=wind,
                )
                self.assertAlmostEqual(triangle.wca_rad, -math.pi / 2)
                self.assertAlmostEqual(triangle.ground_speed_mps, 10)

    def test_wrapped_tracks_and_headings(self) -> None:
        for track, expected in ((-1, 359), (360, 0), (721, 1)):
            with self.subTest(track=track):
                triangle = solve_heading_for_ground_track(
                    desired_track_true_rad=math.radians(track),
                    true_airspeed_mps=50,
                    wind=WindVector(0, 0),
                )
                self.assertAlmostEqual(math.degrees(triangle.desired_track_true_rad), expected)
                self.assertEqual(triangle.required_heading_true_rad, triangle.desired_track_true_rad)
                self.assertEqual(triangle.wca_rad, 0.0)

    def test_projection_roundoff_is_not_forward_progress(self) -> None:
        for track, direction, speed in (
            (0, 270, 50),
            (153, 63, 50),
            (63, 63, 50),
            (276.4, 6.4, 63),
            (90, 120, 100 * 1852 / 3600),
        ):
            wind = ConstantWind.from_meteorological(from_direction_deg_true=direction, speed_mps=speed)
            with self.subTest(track=track, direction=direction), self.assertRaises(UnsupportedModelError):
                solve_heading_for_ground_track(
                    desired_track_true_rad=math.radians(track), true_airspeed_mps=speed, wind=wind.vector,
                )

    def test_invalid_inputs_are_rejected_even_in_calm_air(self) -> None:
        for track, speed in ((math.nan, 50), (math.inf, 50), (0, 0), (0, -1), (0, math.nan), (0, math.inf)):
            with self.subTest(track=track, speed=speed), self.assertRaises(ValidationError):
                solve_heading_for_ground_track(
                    desired_track_true_rad=track, true_airspeed_mps=speed, wind=WindVector(0, 0),
                )
