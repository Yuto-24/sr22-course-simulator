"""Horizontal guidance targets at existing, wind-independent path samples."""

from __future__ import annotations

from dataclasses import dataclass, field

from sr22_course_simulator.environment.wind import WindVector
from sr22_course_simulator.errors import ValidationError
from sr22_course_simulator.geometry import distance_m
from sr22_course_simulator.nav import NavLeg, WindCorrectionSolution, solve_heading_for_ground_track
from sr22_course_simulator.path.reference import PathPoint, PolylineReferencePath, PylonSpiralPath
from sr22_course_simulator.provenance import EvidenceKind


# Longitude wrapping and ENU round trips can introduce several nanometres
# of noise. At 1 mm, 10 nm of transverse error changes track by ~1e-5 rad.
_MIN_CHORD_M = 0.001


def path_track_true_rad(
    path: PolylineReferencePath | PylonSpiralPath, sample_index: int,
) -> float:
    """Return the local True Track at a zero-based sample in traversal order.

    Use the outgoing polyline segment, or the incoming segment at the end.
    Skip samples within 1 mm horizontally, including altitude-only changes.
    """
    if not isinstance(path, (PolylineReferencePath, PylonSpiralPath)):
        raise ValidationError("path guidance requires a polyline or pylon spiral")
    points = path.points()
    if isinstance(sample_index, bool) or not isinstance(sample_index, int):
        raise ValidationError("sample_index must be an integer")
    if not 0 <= sample_index < len(points):
        raise ValidationError("sample_index outside the reference path")

    position = points[sample_index].position
    if isinstance(path, PylonSpiralPath):
        return path.project(position).tangent_track_true_rad

    for index in range(sample_index + 1, len(points)):
        following = points[index].position
        if distance_m(position, following) > _MIN_CHORD_M:
            return NavLeg(position, following).course_true_rad
    for index in range(sample_index - 1, -1, -1):
        previous = points[index].position
        if distance_m(previous, position) > _MIN_CHORD_M:
            return NavLeg(previous, position).course_true_rad
    raise ValidationError("no track defined within 1 mm of all other samples")


@dataclass(frozen=True, slots=True)
class PathGuidanceSolution:
    """Preserve the path's evidence and citation separately from the derivation."""

    path: PolylineReferencePath | PylonSpiralPath = field(repr=False)
    sample_index: int
    true_airspeed_mps: float
    wind: WindVector
    triangle: WindCorrectionSolution
    calculation_evidence: EvidenceKind = field(default=EvidenceKind.PHYSICS_DERIVED, init=False)

    @property
    def point(self) -> PathPoint:
        """Original sample, including its altitude and any semantic label."""
        return self.path.points()[self.sample_index]


def solve_path_guidance(
    path: PolylineReferencePath | PylonSpiralPath,
    sample_index: int,
    *,
    true_airspeed_mps: float,
    wind: WindVector,
) -> PathGuidanceSolution:
    """Solve the shared NAV wind triangle at one sample using horizontal TAS."""
    triangle = solve_heading_for_ground_track(
        desired_track_true_rad=path_track_true_rad(path, sample_index),
        true_airspeed_mps=true_airspeed_mps,
        wind=wind,
    )
    return PathGuidanceSolution(path, sample_index, true_airspeed_mps, wind, triangle)
