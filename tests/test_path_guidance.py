"""Local ground tracks, analytical wind targets and fixed reference geometry."""

import math
import unittest

from sr22_course_simulator.aircraft import GeoPosition
from sr22_course_simulator.environment import ConstantWind, WindVector
from sr22_course_simulator.errors import UnsupportedModelError, ValidationError
from sr22_course_simulator.examples.miyazaki_traffic_patterns import (
    build_rjfm_traffic_pattern_components,
)
from sr22_course_simulator.geometry import displace_position, enu_displacement
from sr22_course_simulator.guidance import path_track_true_rad, solve_path_guidance
from sr22_course_simulator.path import PathPoint, PolylineReferencePath, PylonSpiralPath
from sr22_course_simulator.provenance import EvidenceKind
from sr22_course_simulator.units import signed_angle_difference_rad


CALM = WindVector(0, 0)
ORIGIN = PathPoint(GeoPosition(0, 0), 100)
NORTH = PathPoint(GeoPosition(0.01, 0), 100)
EAST = PathPoint(GeoPosition(0.01, 0.01), 100)


def coordinates(path):
    return tuple(
        (p.position.latitude_deg, p.position.longitude_deg, p.altitude_m)
        for p in path.points()
    )


class PathGuidanceTests(unittest.TestCase):
    def test_cardinal_tracks_and_final_incoming_direction(self) -> None:
        south = PathPoint(GeoPosition(0, 0.01), 100)
        path = PolylineReferencePath("square", (ORIGIN, NORTH, EAST, south, ORIGIN))
        for index, degrees in enumerate((0, 90, 180, 270, 270)):
            with self.subTest(index=index):
                result = solve_path_guidance(path, index, true_airspeed_mps=50, wind=CALM)
                self.assertIs(result.point, path.points()[index])
                self.assertEqual(result.triangle.desired_track_true_rad, math.radians(degrees))
                self.assertEqual(result.triangle.required_heading_true_rad, math.radians(degrees))
                self.assertEqual(result.triangle.wca_rad, 0)
                self.assertEqual(result.triangle.ground_speed_mps, 50)

    def test_repeated_vertices_preserve_sample_identity_and_skip_vertical_steps(self) -> None:
        higher = PathPoint(NORTH.position, 200, "turn")
        path = PolylineReferencePath("corner", (ORIGIN, ORIGIN, NORTH, higher, EAST, EAST))
        for index, degrees in enumerate((0, 0, 90, 90, 90, 90)):
            self.assertEqual(path_track_true_rad(path, index), math.radians(degrees))
        result = solve_path_guidance(path, 3, true_airspeed_mps=50, wind=CALM)
        self.assertIs(result.point, higher)

    def test_undefined_track_and_invalid_indices(self) -> None:
        vertical = PolylineReferencePath("vertical", (ORIGIN, PathPoint(ORIGIN.position, 200)))
        with self.assertRaises(ValidationError):
            path_track_true_rad(vertical, 1)
        path = PolylineReferencePath("north", (ORIGIN, NORTH))
        for index in (-1, 2, True, 0.5):
            with self.subTest(index=index), self.assertRaises(ValidationError):
                path_track_true_rad(path, index)

    def test_chords_near_coordinate_precision_in_both_directions(self) -> None:
        start = GeoPosition(31, 131)
        point = PathPoint(start, 100)
        for distance in (1e-9, 1e-8, 0.999e-3, 1.001e-3):
            with self.subTest(distance=distance):
                offset = distance / math.sqrt(2)
                near = PathPoint(displace_position(start, east_m=offset, north_m=offset), 100)
                east = PathPoint(displace_position(start, east_m=100, north_m=0), 100)
                forward = PolylineReferencePath("out", (point, near, east))
                reverse = PolylineReferencePath("back", (east, near, point))
                expected = math.pi / 2 if distance < 0.001 else math.pi / 4
                self.assertAlmostEqual(path_track_true_rad(forward, 0), expected, delta=1e-5)
                self.assertAlmostEqual(path_track_true_rad(reverse, 2), expected + math.pi, delta=1e-5)
        nearby = displace_position(start, east_m=0, north_m=0.0005)
        tiny = PolylineReferencePath("tiny", (point, PathPoint(nearby, 100)))
        with self.assertRaises(ValidationError):
            path_track_true_rad(tiny, 0)

    def test_northbound_winds_from_both_sides_ahead_and_behind(self) -> None:
        path = PolylineReferencePath("north", (ORIGIN, NORTH))
        for direction, wca, gs in (
            (90, math.atan(3 / 4), 40),
            (270, -math.atan(3 / 4), 40),
            (0, 0, 20),
            (180, 0, 80),
        ):
            with self.subTest(direction=direction):
                wind = ConstantWind.from_meteorological(
                    from_direction_deg_true=direction, speed_mps=30,
                ).vector
                result = solve_path_guidance(path, 0, true_airspeed_mps=50, wind=wind)
                self.assertEqual(result.true_airspeed_mps, 50)
                self.assertEqual(result.wind, wind)
                self.assertEqual(result.triangle.desired_track_true_rad, 0)
                self.assertAlmostEqual(result.triangle.wca_rad, wca)
                self.assertAlmostEqual(
                    signed_angle_difference_rad(result.triangle.required_heading_true_rad, wca), 0,
                )
                self.assertAlmostEqual(result.triangle.ground_speed_mps, gs)

    def test_impossible_winds_and_invalid_tas_propagate(self) -> None:
        path = PolylineReferencePath("north", (ORIGIN, NORTH))
        for wind in (WindVector(51, 10), WindVector(0, -50), WindVector(30, -40)):
            with self.subTest(wind=wind), self.assertRaises(UnsupportedModelError):
                solve_path_guidance(path, 0, true_airspeed_mps=50, wind=wind)
        with self.assertRaises(ValidationError):
            solve_path_guidance(path, 0, true_airspeed_mps=0, wind=CALM)

    def test_spiral_cardinal_tangents_in_both_directions(self) -> None:
        for direction, expected in ((1, (90, 180, 270, 0, 90)), (-1, (270, 180, 90, 0, 270))):
            path = PylonSpiralPath(
                name="spiral", center=ORIGIN.position, radius_m=500,
                start_bearing_rad=0, sweep_rad=direction * math.tau,
                start_altitude_m=600, end_altitude_m=300, point_count=5,
            )
            before = coordinates(path)
            for index, degrees in enumerate(expected):
                with self.subTest(direction=direction, index=index):
                    track = path_track_true_rad(path, index)
                    self.assertAlmostEqual(signed_angle_difference_rad(track, math.radians(degrees)), 0)
                    wind = WindVector(10, -5)
                    result = solve_path_guidance(path, index, true_airspeed_mps=50, wind=wind)
                    self.assertEqual(result.triangle.desired_track_true_rad, track)
                    self.assertNotAlmostEqual(result.triangle.required_heading_true_rad, track)
                    self.assertNotAlmostEqual(result.triangle.ground_speed_mps, 50)
            self.assertEqual(coordinates(path), before)

    def test_rjfm_base_circle_and_270_preserve_coordinates_track_and_sources(self) -> None:
        paths = build_rjfm_traffic_pattern_components()
        for suffix in ("Traffic Pattern (No Circle / No 270)", "Before Downwind Circle", "Before Downwind 270"):
            path = next(p for p in paths if p.name == f"RJFM RWY09 LEFT {suffix}")
            with self.subTest(path=path.name):
                before = coordinates(path)
                index = len(before) // 2
                calm = solve_path_guidance(path, index, true_airspeed_mps=50, wind=CALM)
                wind = WindVector(10, -5)
                result = solve_path_guidance(path, index, true_airspeed_mps=50, wind=wind)
                self.assertEqual(coordinates(path), before)
                self.assertIs(result.path, path)
                self.assertIs(result.path.evidence, EvidenceKind.ASSUMPTION_DEPENDENT)
                self.assertIsNotNone(result.path.citation)
                self.assertIs(result.calculation_evidence, EvidenceKind.PHYSICS_DERIVED)
                triangle = result.triangle
                self.assertEqual(triangle.desired_track_true_rad, calm.triangle.desired_track_true_rad)
                self.assertNotAlmostEqual(triangle.required_heading_true_rad, calm.triangle.required_heading_true_rad)
                self.assertNotAlmostEqual(triangle.ground_speed_mps, calm.triangle.ground_speed_mps)

                # The wind-corrected velocity must point along the original outgoing chord.
                east, north = enu_displacement(result.point.position, path.points()[index + 1].position)
                scale = triangle.ground_speed_mps / math.hypot(east, north)
                heading = triangle.required_heading_true_rad
                self.assertAlmostEqual(50 * math.sin(heading) + wind.east_mps, east * scale)
                self.assertAlmostEqual(50 * math.cos(heading) + wind.north_mps, north * scale)
