"""Probe terrace and street context in five pinned images, offline, aggregates only.

The only manual scopes are image-space review corridors; no reconstructed
camera, owner correction, site dimension or prior model enters the calculation.
"""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

from brickhouse.spatial_terrain import classify_raster_ground_edges, review_raster_cue
from brickhouse.vision.architectural_image_cues import line_segments
from scripts.benchmark_independent_house import PHOTOS, validate_photos, write_json
from scripts.investigate_street_photo import TRACKS, edge_track

# Scoped landmarks from the original photos, not from an outline or survey.
# Eaves and window/vent heads are trial facade-parallel directions, not
# assumptions about any curb or road direction in 3D.
STREET = {
    "upper_opening_head": ((467, 374), (516, 416)),
    "lower_opening_head": ((505, 940), (558, 944)),
    "eave_lower": ((185, 83), (554, 397)),
    "eave_upper": ((172, 38), (530, 343)),
}
DECK = {
    3: {
        "rail_front": ((641, 329), (943, 329)),
        "rail_return": ((973, 333), (1040, 372)),
        "fascia_front": ((660, 422), (936, 423)),
        "fascia_return": ((978, 426), (1042, 454)),
    },
    4: {"visible_rail": ((555, 668), (666, 729))},
    5: {"visible_rail": ((660, 758), (681, 770))},
}
# Three front stiles, distinct from the top/fascia tracks or corner itself.
STILES = (((902, 350), (902, 409)), ((923, 350), (923, 409)), ((947, 350), (947, 409)))
WIDTHS = (7, 9, 12)


def common_vanishing_point(a, b):
    """Intersection of two finite directed segments' infinite image lines.

    The output is homogeneous, admitted at infinity for parallel supports.
    Coincident lines provide no vanishing constraint.
    """
    def line(s):
        p = np.column_stack((np.asarray(s, float), [1, 1]))
        normal = np.cross(*p)
        n = float(np.linalg.norm(normal[:2]))
        if n <= 1e-12:
            raise ValueError("Vanishing line needs two distinct points")
        return normal / n

    point = np.cross(line(a), line(b))
    length = float(np.linalg.norm(point))
    return point / length if length > 1e-12 else None


def signed_bend(first_deg, second_deg):
    """Shortest signed difference between two unoriented line directions."""
    return float((second_deg - first_deg + 90) % 180 - 90)


def slim(row):
    return {k: row[k] for k in ("screen_angle_deg", "holdout_median_residual_px",
                                "samples_within_3px", "samples", "locally_supported")}


def _px_track(im, seed, width):
    return edge_track(im, seed, tolerance=width)


def _street(source, first, semantic):
    previous = {k: _px_track(first, v, 12) for k, v in TRACKS[1].items()}
    walls = {name: _px_track(source, s, 9) for name, s in STREET.items()}
    supports = {name: row["endpoint_fit_px"] for name, row in walls.items()}
    lines = line_segments(source, max_count=240)
    curbs = [e for e in classify_raster_ground_edges(lines, semantic) if e["role"] == "curb"]
    results = {}
    attempted = (
        ("two_opening_heads", ("upper_opening_head", "lower_opening_head")),
        ("eave_lower_and_lower_opening", ("eave_lower", "lower_opening_head")),
        ("eave_upper_and_lower_opening", ("eave_upper", "lower_opening_head")),
        ("eave_lower_and_upper_opening", ("eave_lower", "upper_opening_head")),
    )
    for name, pair in attempted:
        point = common_vanishing_point(*(supports[k] for k in pair))
        if point is None:
            continue
        def deviation(segment, role):
            value = review_raster_cue(*segment, role, horizontal_vanishing_points=[point])
            residual = value["closest_angle_deg"]
            return round(residual, 2) if residual is not None else None
        results[name] = {
            "fit_local_supports": sum(bool(walls[k]["locally_supported"]) for k in pair),
            "held_out_facade_deviation_deg": {
                k: deviation(v, "facade_direction_candidate")
                for k, v in supports.items() if k not in pair
            },
            "held_out_semantic_curb_deviation_deg": [
                deviation(x["endpoints"], "curb") for x in curbs
            ],
        }
    return {
        "P1_secondary_view_same_road_heading_unverified": {k: slim(v) for k, v in previous.items()},
        "P2_facade_measurements": {k: slim(v) for k, v in walls.items()},
        "P2_semantic_curb_candidates": len(curbs),
        "trials": results,
        "interpretation": "A facade-parallel level curb requires alignment with the facade's candidate vanishing point; failure under that heading is not proof of grade because the street may have another heading.",
        "levels_along_street_or_street_to_garden_resolved": False,
        "physical_grade_known": False,
    }


def _deck(images):
    tracks = {
        f"P{i}": {str(w): {name: _px_track(images[i], seed, w) for name, seed in scope.items()}
                  for w in WIDTHS}
        for i, scope in DECK.items()
    }
    bends = {}
    upright = [_px_track(images[3], span, 6) for span in STILES]
    upright_angles = [r["screen_angle_deg"] for r in upright if r["locally_supported"]]
    for w, d in tracks["P3"].items():
        def angle(part):
            return round(signed_bend(d[f"{part}_front"]["screen_angle_deg"],
                                     d[f"{part}_return"]["screen_angle_deg"]), 2)
        r, f = angle("rail"), angle("fascia")
        bends[w] = {"fit_top_rail_deg": r, "reserved_fascia_deg": f,
                    "abs_difference_deg": round(abs(r - f), 2),
                    "all_four_edges_locally_supported": all(x["locally_supported"] for x in d.values())}
        corners = [common_vanishing_point(d[f"{part}_front"]["endpoint_fit_px"],
                                         d[f"{part}_return"]["endpoint_fit_px"])
                   for part in ("rail", "fascia")]
        if all(c is not None and abs(c[2]) > 1e-8 for c in corners) and upright_angles:
            rail, fascia = (c[:2] / c[2] for c in corners)
            dx, dy = fascia - rail
            if np.hypot(dx, dy) > 1e-6:
                direction = np.degrees(np.arctan2(dy, dx))
                # Same photograph, geometrically disjoint scope. A small gap
                # is an image-coherence witness, not a physical vertical datum.
                bends[w]["rail_to_fascia_corner_deviation_from_median_stile_deg"] = round(
                    abs(signed_bend(float(np.median(upright_angles)), direction)), 2
                )
    return {
        "tracks": {v: {w: {k: slim(t) for k, t in ts.items()} for w, ts in bands.items()}
                   for v, bands in tracks.items()},
        "P3_signed_image_bend_deg": bends,
        "P3_independently_sampled_stiles_supported": len(upright_angles),
        "P4_P5_independent_corner_check": "only a visible flank line in each; neither a fully visible corner nor a verified matching rail track",
        "equal_hypotheses_under_current_observations": [
            "rectangle with its return foreshortened in the photograph",
            "oblique or bevelled return",
        ],
        "conclusion": "A visible return is robust in P3. Two connected image lines alone, even at two rail/fascia heights, cannot establish their physical angle or reveal a third hidden edge.",
        "world_angle_or_change_of_level_known": False,
    }


def run(paths, depth):
    images = {}
    for i, source in paths.items():
        with Image.open(source) as im:
            images[i] = np.asarray(ImageOps.exif_transpose(im).convert("RGB"))
    with np.load(depth / "p2.npz", allow_pickle=False) as data:
        semantics = data["semantic_labels"]
    if semantics.shape != images[2].shape[:2]:
        raise ValueError("P2 labels and image must refer to the same local raster.")
    return {
        "schema": "boldungo.constructive-context.v1",
        "scope": "Offline P1–P5 audit; corridor pixels and feature coordinates are not exported.",
        "street": _street(images[2], images[1], semantics),
        "terrace": _deck(images),
        "owner_information_used": False,
        "private_photos_transmitted": False,
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--photos", type=Path, default=PHOTOS)
    p.add_argument("--depth-dir", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args()
    write_json(args.output, run(validate_photos(args.photos), args.depth_dir))
