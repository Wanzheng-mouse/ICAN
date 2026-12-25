"""Blender procedural hard-surface modeling for warehouse station & charger props."""

from __future__ import annotations

import bpy

from common import (
    clear_scene,
    create_cylinder,
    create_rounded_box,
    create_tapered_prism,
    ensure_collection,
    get_palette,
    make_empty,
)


def build_charger(col_name: str = "Charger") -> list[bpy.types.Object]:
    """Modern autonomous AGV fast-charging dock station."""
    clear_scene()
    pal = get_palette()
    col = ensure_collection(col_name)
    root = make_empty("Charger_Root", col=col, size=0.1)

    # Low steel floor plate & side alignment guides
    create_rounded_box(
        "dock_base", (0.50, 0.42, 0.028), location=(0, 0, 0.014),
        bevel=0.008, segments=3, mat=pal["graphite"], parent=root, col=col,
    )
    for sy in (-0.175, 0.175):
        create_rounded_box(
            f"guide_{'L' if sy > 0 else 'R'}", (0.34, 0.032, 0.024), location=(-0.06, sy, 0.038),
            bevel=0.006, segments=2, mat=pal["safety_amber"], parent=root, col=col,
        )

    # Contact pad & dock floor LED strip (front -X side where AGV docks)
    create_rounded_box(
        "contact_block", (0.042, 0.18, 0.092), location=(0.04, 0, 0.072),
        bevel=0.006, segments=2, mat=pal["charcoal"], parent=root, col=col,
    )
    for py in (-0.055, 0.055):
        create_rounded_box(
            f"copper_pad_{py:.2f}", (0.014, 0.042, 0.048), location=(0.018, py, 0.072),
            bevel=0.002, segments=1, mat=pal["copper"], parent=root, col=col,
        )
    create_rounded_box(
        "charger-floor-led", (0.045, 0.28, 0.012), location=(-0.18, 0, 0.030),
        bevel=0.003, segments=2, mat=pal["led_status"], parent=root, col=col,
    )

    # Sleek vertical cabinet tower
    create_tapered_prism(
        "tower_body", bottom_size=(0.20, 0.24), top_size=(0.17, 0.22), height=0.68,
        location=(0.145, 0, 0.028), bevel=0.016, segments=4, mat=pal["pearl_white"], parent=root, col=col,
    )
    create_rounded_box(
        "tower_accent", (0.036, 0.19, 0.56), location=(0.052, 0, 0.36),
        bevel=0.008, segments=3, mat=pal["sage_teal"], parent=root, col=col,
    )
    # Angled HMI display proud of the sage-teal front panel
    create_rounded_box(
        "hmi_mount", (0.026, 0.075, 0.055), location=(0.036, 0, 0.515),
        bevel=0.004, segments=2, mat=pal["graphite"], parent=root, col=col,
    )
    create_rounded_box(
        "hmi_frame", (0.018, 0.155, 0.112), location=(0.022, 0, 0.515),
        rotation=(0, 0.18, 0), bevel=0.005, segments=2, mat=pal["visor_glass"], parent=root, col=col,
    )
    create_rounded_box(
        "hmi_screen", (0.008, 0.132, 0.088), location=(0.014, 0, 0.517),
        rotation=(0, 0.18, 0), bevel=0.002, segments=1, mat=pal["screen_glow"], parent=root, col=col,
    )
    # Side cooling vents
    for vz in (0.18, 0.22, 0.26, 0.30, 0.34):
        for sy in (-0.116, 0.116):
            create_rounded_box(
                f"vent_{vz:.2f}_{sy:.2f}", (0.088, 0.010, 0.010), location=(0.145, sy, vz),
                bevel=0.002, segments=1, mat=pal["graphite"], parent=root, col=col,
            )

    # Status crown light
    create_cylinder(
        "charger-status-light", radius=0.030, depth=0.040, location=(0.145, 0, 0.728),
        vertices=24, bevel=0.008, mat=pal["led_status"], parent=root, col=col,
    )

    return [obj for obj in col.objects]


def build_station(col_name: str = "Station") -> list[bpy.types.Object]:
    """Ergonomic automated picking / packing workstation with scanner arch and monitor."""
    clear_scene()
    pal = get_palette()
    col = ensure_collection(col_name)
    root = make_empty("Station_Root", col=col, size=0.1)

    # Industrial frame base + feet
    create_rounded_box(
        "base_plinth", (0.72, 0.46, 0.042), location=(0, 0, 0.021),
        bevel=0.008, segments=3, mat=pal["graphite"], parent=root, col=col,
    )
    for fx in (-0.30, 0.30):
        for fy in (-0.17, 0.17):
            create_rounded_box(
                f"leg_{fx:.2f}_{fy:.2f}", (0.034, 0.034, 0.34), location=(fx, fy, 0.21),
                bevel=0.005, segments=2, mat=pal["dark_steel"], parent=root, col=col,
            )

    # Tabletop with rolled edge + roller conveyor strip
    create_rounded_box(
        "table_top", (0.74, 0.48, 0.034), location=(0, 0, 0.388),
        bevel=0.008, segments=3, mat=pal["pearl_white"], parent=root, col=col,
    )
    for rx in (-0.22, -0.14, -0.06, 0.02, 0.10, 0.18):
        create_cylinder(
            f"roller_{rx:.2f}", radius=0.015, depth=0.28, location=(rx, -0.02, 0.415),
            rotation=(1.5708, 0, 0), vertices=16, mat=pal["chrome"], parent=root, col=col,
        )
    # Tote bin guides
    for gy in (-0.175, 0.135):
        create_rounded_box(
            f"guide_rail_{gy:.2f}", (0.56, 0.016, 0.034), location=(-0.02, gy, 0.422),
            bevel=0.003, segments=2, mat=pal["terracotta"], parent=root, col=col,
        )

    # Overhead gantry arch + scanner bar
    for fx in (-0.30, 0.30):
        create_rounded_box(
            f"arch_post_{fx:.2f}", (0.032, 0.032, 0.46), location=(fx, 0.17, 0.625),
            bevel=0.005, segments=2, mat=pal["dark_steel"], parent=root, col=col,
        )
    create_rounded_box(
        "arch_beam", (0.64, 0.038, 0.036), location=(0, 0.17, 0.858),
        bevel=0.006, segments=2, mat=pal["terracotta"], parent=root, col=col,
    )
    create_rounded_box(
        "light_bar", (0.48, 0.026, 0.014), location=(0, 0.158, 0.836),
        bevel=0.002, segments=1, mat=pal["led_warm_white"], parent=root, col=col,
    )

    # Operator monitor on articulated swing arm attached to right gantry post
    create_rounded_box(
        "monitor_clamp", (0.046, 0.048, 0.044), location=(0.30, 0.17, 0.64),
        bevel=0.005, segments=2, mat=pal["graphite"], parent=root, col=col,
    )
    create_rounded_box(
        "monitor_arm", (0.165, 0.022, 0.022), location=(0.218, 0.166, 0.64),
        bevel=0.004, segments=2, mat=pal["dark_steel"], parent=root, col=col,
    )
    create_rounded_box(
        "monitor_frame", (0.22, 0.018, 0.145), location=(0.14, 0.145, 0.64),
        rotation=(0.14, 0, -0.18), bevel=0.005, segments=2, mat=pal["visor_glass"], parent=root, col=col,
    )
    create_rounded_box(
        "monitor_screen", (0.196, 0.008, 0.120), location=(0.138, 0.136, 0.64),
        rotation=(0.14, 0, -0.18), bevel=0.002, segments=1, mat=pal["screen_glow"], parent=root, col=col,
    )

    # Status beacon on arch corner
    create_cylinder(
        "station-status-light", radius=0.024, depth=0.036, location=(0.30, 0.17, 0.892),
        vertices=20, bevel=0.006, mat=pal["led_status"], parent=root, col=col,
    )

    return [obj for obj in col.objects]
