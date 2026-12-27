"""Synthetic, analytical checks of True-course cut geometry and constant wind."""

import math
import unittest

from sr22_course_simulator import GeoPosition
from sr22_course_simulator.environment import ConstantWind, WindVector
from sr22_course_simulator.errors import UnsupportedModelError, ValidationError
from sr22_course_simulator.geometry import displace_position, enu_displacement
from sr22_course_simulator.nav import NavLeg, solve_heading_for_ground_track, solve_intercept
from sr22_course_simulator.units import signed_angle_difference_rad


CALM = WindVector(0, 0)


class InterceptTests(unittest.TestCase):
    origin = GeoPosition(31, 131)

    def point(self, east, north):
        return displace_position(self.origin, east_m=east, north_m=north)

    def setUp(self):
        self.leg = NavLeg(self.origin, self.point(0, 5000))

    def solve(self, east=-1000, north=0, angle=30, wind=CALM, **options):
        return solve_intercept(
            reference_leg=self.leg,
            cut_start=self.point(east, north),
            cut_angle_rad=math.radians(angle),
            true_airspeed_mps=50,
            wind=wind,
            **options,
        )

    def test_calm_symmetric_cuts_and_reciprocal_true_courses(self):
        for course in (0, 180):
            if course == 180:
                self.leg = NavLeg(self.leg.end, self.origin)
            for sign in (1, -1):
                with self.subTest(course=course, sign=sign):
                    start = displace_position(
                        self.leg.start, east_m=(-1000 if course == 0 else 1000) * sign, north_m=0,
                    )
                    angle = math.radians(sign * 30)
                    cut = solve_intercept(
                        reference_leg=self.leg, cut_start=start, cut_angle_rad=angle,
                        true_airspeed_mps=50, wind=CALM,
                    )
                    self.assertEqual(cut.reference_leg.course_true_rad, math.radians(course))
                    self.assertEqual(cut.cut_angle_rad, angle)
                    track = math.radians((course + sign * 30) % 360)
                    self.assertAlmostEqual(cut.triangle.desired_track_true_rad, track)
                    self.assertAlmostEqual(cut.triangle.required_heading_true_rad, track)
                    self.assertEqual(cut.triangle.wca_rad, 0)
                    self.assertEqual(cut.triangle.ground_speed_mps, 50)
                    self.assertAlmostEqual(cut.distance_m, 2000)
                    self.assertAlmostEqual(cut.ete_s, 40)
                    east, north = enu_displacement(self.leg.start, cut.intercept)
                    self.assertAlmostEqual(east, 0)
                    self.assertAlmostEqual(north, math.copysign(1000 * math.sqrt(3), 90 - course))

    def test_cut_crossing_true_north_in_both_directions(self):
        for sign in (1, -1):
            self.leg = NavLeg(self.origin, self.point(-sign * 5, 5000))
            cut = self.solve(east=-sign * 1000, angle=sign * 30)
            track = cut.triangle.desired_track_true_rad
            self.assertTrue(0 <= track < math.tau)
            expected = sign * (math.pi / 6 - math.atan(0.001))
            self.assertAlmostEqual(signed_angle_difference_rad(track, expected), 0)

    def test_oblique_cut_and_plot_share_reference_origin_across_antimeridian(self):
        self.origin = GeoPosition(55, 179.99)
        self.leg = NavLeg(self.origin, self.point(6000, 8000))
        # At station 5000 m, back up 4000 m on a perpendicular track (0.8, -0.6).
        cut = self.solve(-200, 6400, 90)
        self.assertLess(cut.intercept.longitude_deg, 0)
        east, north = enu_displacement(self.origin, cut.intercept)
        self.assertAlmostEqual(east, 3000)
        self.assertAlmostEqual(north, 4000)
        self.assertAlmostEqual(cut.distance_m, 4000)
        self.assertAlmostEqual(cut.triangle.desired_track_true_rad, math.atan2(4, -3))

    def test_head_tail_and_crosswinds_change_only_triangle_and_time(self):
        calm = self.solve()
        for direction, gs, wca in (
            (30, 20, 0), (210, 80, 0), (120, 40, math.asin(0.6)), (300, 40, -math.asin(0.6)),
        ):
            with self.subTest(wind_from_deg_true=direction):
                wind = ConstantWind.from_meteorological(
                    from_direction_deg_true=direction, speed_mps=30,
                ).vector
                cut = self.solve(wind=wind)
                expected = solve_heading_for_ground_track(
                    desired_track_true_rad=math.pi / 6, true_airspeed_mps=50, wind=wind,
                )
                self.assertEqual(cut.triangle, expected)
                self.assertAlmostEqual(cut.triangle.wca_rad, wca)
                self.assertAlmostEqual(cut.triangle.ground_speed_mps, gs)
                self.assertAlmostEqual(cut.ete_s, 2000 / gs)
                self.assertEqual(cut.reference_leg, calm.reference_leg)
                self.assertEqual(cut.intercept, calm.intercept)
                self.assertEqual(cut.distance_m, calm.distance_m)

    def test_endpoints_and_forward_extension_only(self):
        self.assertEqual(self.solve(north=-1000, angle=45).intercept, self.origin)
        self.assertEqual(self.solve(north=4000, angle=45).intercept, self.leg.end)
        self.assertLess(self.solve(north=3999.999, angle=45).intercept.latitude_deg,
                        self.leg.end.latitude_deg)
        with self.assertRaisesRegex(ValidationError, "beyond"):
            self.solve(north=4000.001, angle=45)
        cut = self.solve(north=5000, angle=45, extend_course=True)
        self.assertAlmostEqual(enu_displacement(self.origin, cut.intercept)[1], 6000)
        with self.assertRaisesRegex(ValidationError, "precedes"):
            self.solve(north=-1001, angle=45, extend_course=True)
        with self.assertRaisesRegex(ValidationError, "boolean"):
            self.solve(north=5000, angle=45, extend_course="False")

    def test_shallow_cut_lands_at_endpoint_despite_coordinate_roundoff(self):
        self.origin = GeoPosition(-45, 179.99)
        self.leg = NavLeg(self.origin, self.point(0, 10000))
        angle = math.radians(1)
        cut = self.solve(
            east=-2000 * math.sin(angle),
            north=self.leg.distance_m - 2000 * math.cos(angle),
            angle=1,
        )
        self.assertEqual(cut.intercept, self.leg.end)
        self.assertAlmostEqual(cut.distance_m, 2000, delta=1e-6)

    def test_nearly_parallel_cuts_snap_to_both_endpoints_but_reject_one_mm_outside(self):
        self.leg = NavLeg(self.origin, self.point(0, 10000))
        for degrees in (0.01, -0.01, 179.99, -179.99):
            angle = math.radians(degrees)
            east = -2000 * math.sin(angle)
            for station, endpoint, outside in (
                (0, self.origin, -0.001),
                (self.leg.distance_m, self.leg.end, 0.001),
            ):
                with self.subTest(angle=degrees, station=station):
                    north = station - 2000 * math.cos(angle)
                    cut = self.solve(east, north, degrees)
                    self.assertEqual(cut.intercept, endpoint)
                    self.assertAlmostEqual(cut.distance_m, 2000)
                    self.assertAlmostEqual(cut.ete_s, 40)
                    with self.assertRaises(ValidationError):
                        self.solve(east, north + outside, degrees)
                    inside = self.solve(east, north - outside, degrees)
                    self.assertNotEqual(inside.intercept, endpoint)

    def test_invalid_parallel_and_outward_cuts(self):
        for angle in (0, 180, -180, 360, 1e-12, math.nan, math.inf, -math.inf):
            with self.subTest(angle=angle), self.assertRaises(ValidationError):
                self.solve(angle=angle)
        with self.assertRaisesRegex(ValidationError, "behind"):
            self.solve(angle=-30, extend_course=True)
        with self.assertRaisesRegex(ValidationError, "already"):
            self.solve(east=0, north=2000)

    def test_extended_intercept_cannot_wrap_around_the_earth(self):
        self.leg = NavLeg(self.origin, self.point(5000, 0))
        with self.assertRaisesRegex(UnsupportedModelError, "ENU"):
            self.solve(0, 1000, 0.001, extend_course=True)

    def test_invalid_tas_and_infeasible_wind_propagate_after_geometry(self):
        with self.assertRaisesRegex(ValidationError, "TAS"):
            solve_intercept(
                reference_leg=self.leg, cut_start=self.point(-1000, 0),
                cut_angle_rad=math.pi / 6, true_airspeed_mps=0, wind=CALM,
            )
        for direction, speed in ((120, 51), (30, 50)):
            wind = ConstantWind.from_meteorological(
                from_direction_deg_true=direction, speed_mps=speed,
            ).vector
            with self.assertRaises(UnsupportedModelError):
                self.solve(wind=wind)
            with self.assertRaisesRegex(ValidationError, "behind"):
                self.solve(angle=-30, wind=wind)

    def test_shared_flight_time_rejects_nonfinite_or_negative_distance(self):
        triangle = self.solve().triangle
        for distance in (-1, math.nan, math.inf):
            with self.assertRaises(ValidationError):
                triangle.time_for_distance_s(distance)
