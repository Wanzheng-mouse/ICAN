"""Blender procedural hard-surface modeling for 3 industrial AGV/AMR variants.

Coordinate convention in Blender (before export_yup=True to glTF/Three.js):
- +Z = UP  (Three.js +Y)
- +X = FORWARD / RIGHT (Three.js +X)
- -Y = FRONT face (Three.js +Z)

Special node names preserved for SimView3D/objects/AGV.ts runtime state updates:
- status-ring   (emissive ring on top/rear)
- status-led    (front/side LED light bars)
- floor-glow    (floor projection halo)
- lidar         (laser scanner turret)
- agv-wheel     (wheel groups)
"""

from __future__ import annotations

import math
import bpy

from common import (
    clear_scene,
    create_bolt_ring,
    create_cylinder,
    create_ring_disc,
    create_rounded_box,
    create_tapered_prism,
    create_torus,
    create_wheel,
    ensure_collection,
    get_palette,
    make_empty,
)


def build_tote_amr(col_name: str = "ToteAMR") -> list[bpy.types.Object]:
    """Sleek under-ride / tote-carrying AMR inspired by Hikrobot/Geek+/Kiva."""
    clear_scene()
    pal = get_palette()
    col = ensure_collection(col_name)
    root = make_empty("ToteAMR_Root", col=col, size=0.1)

    # Lower rubber bumper skirt & recessed chassis (X=0.56, Y=0.40)
    create_rounded_box(
        "chassis_base", (0.52, 0.36, 0.032), location=(0, 0, 0.028),
        bevel=0.010, segments=3, mat=pal["charcoal"], parent=root, col=col,
    )
    create_rounded_box(
        "bumper_skirt", (0.57, 0.41, 0.022), location=(0, 0, 0.022),
        bevel=0.010, segments=4, mat=pal["matte_rubber"], parent=root, col=col,
    )

    # Sculpted lower body cowl (pearl white, chamfered edges)
    create_tapered_prism(
        "body_lower", bottom_size=(0.555, 0.395), top_size=(0.54, 0.38), height=0.056,
        location=(0, 0, 0.034), bevel=0.014, segments=4, mat=pal["pearl_white"], parent=root, col=col,
    )

    # Recessed terracotta accent belt wrapped around mid-body
    create_rounded_box(
        "accent_belt", (0.556, 0.398, 0.014), location=(0, 0, 0.088),
        bevel=0.005, segments=3, mat=pal["terracotta"], parent=root, col=col,
    )

    # Upper sleek sculpted shell
    create_tapered_prism(
        "body_upper", bottom_size=(0.54, 0.38), top_size=(0.495, 0.345), height=0.038,
        location=(0, 0, 0.092), bevel=0.012, segments=4, mat=pal["pearl_white"], parent=root, col=col,
    )

    # Side cooling vent louvers & brushed aluminum trim plates
    for sy in (-0.193, 0.193):
        create_rounded_box(
            f"side_trim_{'L' if sy > 0 else 'R'}", (0.28, 0.008, 0.030),
            location=(0, sy, 0.064), bevel=0.003, segments=2, mat=pal["graphite"], parent=root, col=col,
        )
        for vx in (-0.09, -0.045, 0.0, 0.045, 0.09):
            create_rounded_box(
                f"vent_{vx:.2f}_{sy:.2f}", (0.028, 0.010, 0.005),
                location=(vx, sy, 0.064), bevel=0.001, segments=1, mat=pal["titanium"], parent=root, col=col,
            )

    # Lifting top turntable deck with non-slip slat ribs
    create_cylinder(
        "lift_pedestal", radius=0.115, depth=0.022, location=(0, 0, 0.132),
        vertices=32, bevel=0.004, segments=2, mat=pal["dark_steel"], parent=root, col=col,
    )
    create_rounded_box(
        "lift_deck", (0.45, 0.315, 0.018), location=(0, 0, 0.146),
        bevel=0.007, segments=3, mat=pal["graphite"], parent=root, col=col,
    )
    for rx in (-0.155, -0.105, 0.105, 0.155):
        create_rounded_box(
            f"deck_rib_{rx:.2f}", (0.022, 0.275, 0.006), location=(rx, 0, 0.156),
            bevel=0.002, segments=2, mat=pal["matte_rubber"], parent=root, col=col,
        )
    # Recessed circular center bezel for status ring
    create_cylinder(
        "center_pad", radius=0.084, depth=0.006, location=(0, 0, 0.156),
        vertices=32, bevel=0.002, mat=pal["dark_steel"], parent=root, col=col,
    )
    # Corner tote retention bumpers
    for cx in (-0.20, 0.20):
        for cy in (-0.132, 0.132):
            create_rounded_box(
                f"corner_stop_{cx:.2f}_{cy:.2f}", (0.032, 0.032, 0.016),
                location=(cx, cy, 0.160), bevel=0.004, segments=2, mat=pal["terracotta"], parent=root, col=col,
            )

    # Front (-Y in Blender → +Z in Three.js) & Rear (+Y) optical sensor visors
    for tag, fy, sign in (("front", -0.200, -1.0), ("rear", 0.200, 1.0)):
        create_rounded_box(
            f"{tag}_visor", (0.34, 0.016, 0.032), location=(0, fy, 0.062),
            bevel=0.005, segments=3, mat=pal["visor_glass"], parent=root, col=col,
        )
        # Depth camera lens trio
        for lx in (-0.095, 0.0, 0.095):
            r = 0.011 if lx == 0.0 else 0.008
            create_cylinder(
                f"{tag}_lens_{lx:.2f}", radius=r, depth=0.010,
                location=(lx, fy + sign * 0.006, 0.062), rotation=(math.pi / 2, 0, 0),
                vertices=16, mat=pal["lens_dark"], parent=root, col=col,
            )
            create_torus(
                f"{tag}_lens_bezel_{lx:.2f}", major_radius=r + 0.001, minor_radius=0.0016,
                location=(lx, fy + sign * 0.009, 0.062), rotation=(math.pi / 2, 0, 0),
                major_segments=16, minor_segments=6, mat=pal["chrome"], parent=root, col=col,
            )

    # Corner proximity domes cleanly seated on lower skirt
    for sx in (-0.268, 0.268):
        for sy in (-0.184, 0.184):
            create_cylinder(
                f"corner_sensor_{sx:.2f}_{sy:.2f}", radius=0.014, depth=0.020,
                location=(sx, sy, 0.056), vertices=16, bevel=0.003, mat=pal["visor_glass"],
                parent=root, col=col,
            )

    # Main top safety LiDAR turret (recessed slightly forward)
    create_cylinder(
        "lidar_collar", radius=0.038, depth=0.014, location=(-0.185, 0.0, 0.132),
        vertices=24, bevel=0.003, mat=pal["warm_silver"], parent=root, col=col,
    )
    create_cylinder(
        "lidar", radius=0.028, depth=0.026, location=(-0.185, 0.0, 0.148),
        vertices=24, bevel=0.004, mat=pal["visor_glass"], parent=root, col=col,
    )

    # Emergency stop button (rear deck lip)
    create_cylinder(
        "estop_base", radius=0.014, depth=0.010, location=(0.245, -0.14, 0.118),
        vertices=16, mat=pal["safety_amber"], parent=root, col=col,
    )
    create_cylinder(
        "estop_cap", radius=0.011, depth=0.010, location=(0.245, -0.14, 0.128),
        vertices=16, bevel=0.003, mat=pal["ind_orange"], parent=root, col=col,
    )

    # 4 Mecanum wheels
    for idx, (wx, wy) in enumerate([(-0.185, -0.165), (0.185, -0.165), (-0.185, 0.165), (0.185, 0.165)]):
        w = create_wheel(f"agv-wheel_{idx}", radius=0.036, width=0.024, location=(wx, wy, 0.036), pal=pal, parent=root, col=col, mecanum=True)
        w.name = "agv-wheel"

    # Runtime-controllable status LED bars, ring & floor glow
    create_rounded_box(
        "status-led", (0.31, 0.008, 0.008), location=(0, -0.200, 0.098),
        bevel=0.002, segments=2, mat=pal["led_status"], parent=root, col=col,
    )
    create_torus(
        "status-ring", major_radius=0.066, minor_radius=0.006, location=(0, 0, 0.162),
        major_segments=32, minor_segments=10, mat=pal["led_ring"], parent=root, col=col,
    )
    create_ring_disc(
        "floor-glow", inner_radius=0.09, outer_radius=0.145, location=(0, 0, 0.003),
        segments=32, mat=pal["floor_glow"], parent=root, col=col,
    )

    return [obj for obj in col.objects]


def build_pallet_amr(col_name: str = "PalletAMR") -> list[bpy.types.Object]:
    """Forklift-style autonomous pallet AGV with dual mast, counterweight body, and warning beacon."""
    clear_scene()
    pal = get_palette()
    col = ensure_collection(col_name)
    root = make_empty("PalletAMR_Root", col=col, size=0.12)

    # Rear counterweight chassis (shifted slightly toward -X; forks point +X)
    create_rounded_box(
        "chassis_skirt", (0.42, 0.48, 0.032), location=(-0.15, 0, 0.034),
        bevel=0.012, segments=3, mat=pal["matte_rubber"], parent=root, col=col,
    )
    create_tapered_prism(
        "counterweight_lower", bottom_size=(0.40, 0.46), top_size=(0.38, 0.44), height=0.15,
        location=(-0.15, 0, 0.044), bevel=0.018, segments=4, mat=pal["pearl_white"], parent=root, col=col,
    )
    create_rounded_box(
        "safety_belt", (0.406, 0.464, 0.022), location=(-0.15, 0, 0.118),
        bevel=0.008, segments=3, mat=pal["safety_amber"], parent=root, col=col,
    )
    create_tapered_prism(
        "counterweight_hood", bottom_size=(0.38, 0.44), top_size=(0.32, 0.36), height=0.105,
        location=(-0.16, 0, 0.19), bevel=0.018, segments=4, mat=pal["graphite"], parent=root, col=col,
    )
    # Recessed rear grille & tail lamp strip
    create_rounded_box(
        "rear_grille", (0.012, 0.28, 0.09), location=(-0.348, 0, 0.128),
        bevel=0.003, segments=2, mat=pal["charcoal"], parent=root, col=col,
    )
    create_rounded_box(
        "rear_display_frame", (0.018, 0.18, 0.085), location=(-0.332, 0, 0.242),
        rotation=(0, -0.32, 0), bevel=0.005, segments=2, mat=pal["visor_glass"], parent=root, col=col,
    )
    create_rounded_box(
        "rear_display_screen", (0.008, 0.145, 0.056), location=(-0.339, 0, 0.242),
        rotation=(0, -0.32, 0), bevel=0.002, segments=1, mat=pal["screen_glow"], parent=root, col=col,
    )

    # Side forward outriggers / straddle skirts
    for sy in (-0.21, 0.21):
        create_rounded_box(
            f"straddle_{'L' if sy > 0 else 'R'}", (0.36, 0.055, 0.072), location=(0.20, sy, 0.048),
            bevel=0.010, segments=3, mat=pal["graphite"], parent=root, col=col,
        )

    # Dual vertical steel mast rails + crossbars + lift carriage
    for sy in (-0.175, 0.175):
        create_rounded_box(
            f"mast_rail_{'L' if sy > 0 else 'R'}", (0.048, 0.036, 0.56), location=(0.065, sy, 0.305),
            bevel=0.005, segments=2, mat=pal["dark_steel"], parent=root, col=col,
        )
        # Inner chrome hydraulic piston cylinder
        create_cylinder(
            f"hyd_cyl_{'L' if sy > 0 else 'R'}", radius=0.014, depth=0.38, location=(0.042, sy * 0.72, 0.25),
            vertices=16, mat=pal["chrome"], parent=root, col=col,
        )
    # Mast crossbeams
    for cz in (0.14, 0.38, 0.57):
        create_rounded_box(
            f"mast_cross_{cz:.2f}", (0.036, 0.36, 0.028), location=(0.065, 0, cz),
            bevel=0.004, segments=2, mat=pal["terracotta"] if cz > 0.5 else pal["dark_steel"], parent=root, col=col,
        )

    # Fork carriage backrest grille
    create_rounded_box(
        "fork_carriage", (0.028, 0.37, 0.14), location=(0.098, 0, 0.115),
        bevel=0.004, segments=2, mat=pal["graphite"], parent=root, col=col,
    )
    for gy in (-0.12, -0.06, 0.0, 0.06, 0.12):
        create_rounded_box(
            f"backrest_bar_{gy:.2f}", (0.014, 0.012, 0.16), location=(0.104, gy, 0.19),
            bevel=0.002, segments=1, mat=pal["titanium"], parent=root, col=col,
        )

    # Chamfered forged steel fork tines pointing forward (+X)
    for sy in (-0.125, 0.125):
        create_tapered_prism(
            f"fork_tine_{'L' if sy > 0 else 'R'}", bottom_size=(0.48, 0.062), top_size=(0.46, 0.056),
            height=0.024, location=(0.335, sy, 0.032), bevel=0.004, segments=2,
            mat=pal["brushed_steel"], parent=root, col=col,
        )
        # Heel elbow connecting tine to carriage
        create_rounded_box(
            f"fork_heel_{'L' if sy > 0 else 'R'}", (0.028, 0.062, 0.088), location=(0.106, sy, 0.072),
            bevel=0.004, segments=2, mat=pal["brushed_steel"], parent=root, col=col,
        )

    # Safety LiDAR on mast crown + forward obstacle scanners + warning beacon tower
    create_cylinder(
        "lidar_stand", radius=0.026, depth=0.024, location=(-0.13, 0, 0.305),
        vertices=20, bevel=0.003, mat=pal["warm_silver"], parent=root, col=col,
    )
    create_cylinder(
        "lidar", radius=0.028, depth=0.032, location=(-0.13, 0, 0.332),
        vertices=24, bevel=0.004, mat=pal["visor_glass"], parent=root, col=col,
    )
    create_cylinder(
        "beacon_pole", radius=0.008, depth=0.14, location=(-0.27, 0.14, 0.33),
        vertices=12, mat=pal["chrome"], parent=root, col=col,
    )
    create_cylinder(
        "beacon_lamp", radius=0.018, depth=0.038, location=(-0.27, 0.14, 0.415),
        vertices=16, bevel=0.006, mat=pal["led_amber"], parent=root, col=col,
    )

    # Heavy drive wheels + front load rollers
    for idx, (wx, wy, rad) in enumerate([
        (-0.22, -0.225, 0.052), (-0.22, 0.225, 0.052),
        (0.28, -0.21, 0.034), (0.28, 0.21, 0.034),
    ]):
        w = create_wheel(f"agv-wheel_{idx}", radius=rad, width=0.032, location=(wx, wy, rad), pal=pal, parent=root, col=col, mecanum=False)
        w.name = "agv-wheel"

    # Runtime-controllable status LED & halo
    create_rounded_box(
        "status-led", (0.34, 0.010, 0.010), location=(-0.15, -0.236, 0.165),
        bevel=0.002, segments=2, mat=pal["led_status"], parent=root, col=col,
    )
    create_torus(
        "status-ring", major_radius=0.068, minor_radius=0.007, location=(-0.13, 0, 0.302),
        major_segments=32, minor_segments=10, mat=pal["led_ring"], parent=root, col=col,
    )
    create_ring_disc(
        "floor-glow", inner_radius=0.10, outer_radius=0.17, location=(-0.05, 0, 0.003),
        segments=32, mat=pal["floor_glow"], parent=root, col=col,
    )

    return [obj for obj in col.objects]


def build_heavy_agv(col_name: str = "HeavyAGV") -> list[bpy.types.Object]:
    """Heavy-duty low-profile dual-turret lifting AGV for dense rack/pallet transport."""
    clear_scene()
    pal = get_palette()
    col = ensure_collection(col_name)
    root = make_empty("HeavyAGV_Root", col=col, size=0.12)

    # Low rugged steel chassis (0.82 x 0.58)
    create_rounded_box(
        "heavy_bumper", (0.84, 0.60, 0.028), location=(0, 0, 0.024),
        bevel=0.012, segments=4, mat=pal["matte_rubber"], parent=root, col=col,
    )
    create_tapered_prism(
        "heavy_hull", bottom_size=(0.80, 0.56), top_size=(0.75, 0.51), height=0.088,
        location=(0, 0, 0.044), bevel=0.014, segments=4, mat=pal["graphite"], parent=root, col=col,
    )
    # Corner industrial amber bumper pods cleanly seated outside hull corners
    for cx in (-0.375, 0.375):
        for cy in (-0.255, 0.255):
            create_rounded_box(
                f"corner_pod_{cx:.2f}_{cy:.2f}", (0.072, 0.072, 0.060),
                location=(cx, cy, 0.066), bevel=0.010, segments=3, mat=pal["safety_amber"], parent=root, col=col,
            )

    # Center pearl-white top deck shroud + bolted heavy lift turntable
    create_rounded_box(
        "top_shroud", (0.64, 0.44, 0.028), location=(0, 0, 0.132),
        bevel=0.010, segments=3, mat=pal["pearl_white"], parent=root, col=col,
    )
    create_cylinder(
        "turntable_ring", radius=0.19, depth=0.026, location=(0, 0, 0.156),
        vertices=36, bevel=0.005, segments=2, mat=pal["dark_steel"], parent=root, col=col,
    )
    create_cylinder(
        "turntable_top", radius=0.17, depth=0.018, location=(0, 0, 0.172),
        vertices=36, bevel=0.004, segments=2, mat=pal["terracotta"], parent=root, col=col,
    )
    create_bolt_ring("tt_bolt", count=12, ring_radius=0.14, z=0.184, bolt_radius=0.006, bolt_height=0.008, mat=pal["chrome"], parent=root, col=col)

    # Dual recessed LiDAR bays (diagonal corners for 360° safety coverage)
    for tag, lx, ly in (("FL", -0.32, -0.21), ("RR", 0.32, 0.21)):
        create_cylinder(
            f"lidar_{tag}_base", radius=0.036, depth=0.026, location=(lx, ly, 0.125),
            vertices=20, bevel=0.003, mat=pal["warm_silver"], parent=root, col=col,
        )
        create_cylinder(
            "lidar" if tag == "FL" else f"lidar_{tag}", radius=0.028, depth=0.026, location=(lx, ly, 0.146),
            vertices=20, bevel=0.004, mat=pal["visor_glass"], parent=root, col=col,
        )

    # Forward & rear optical bars
    for tag, fy in (("front", -0.285), ("rear", 0.285)):
        create_rounded_box(
            f"{tag}_visor", (0.44, 0.018, 0.036), location=(0, fy, 0.078),
            bevel=0.006, segments=3, mat=pal["visor_glass"], parent=root, col=col,
        )

    # 4 heavy drive pods
    for idx, (wx, wy) in enumerate([(-0.26, -0.26), (0.26, -0.26), (-0.26, 0.26), (0.26, 0.26)]):
        w = create_wheel(f"agv-wheel_{idx}", radius=0.048, width=0.038, location=(wx, wy, 0.048), pal=pal, parent=root, col=col, mecanum=True)
        w.name = "agv-wheel"

    # Runtime-controllable LEDs & halo
    create_rounded_box(
        "status-led", (0.44, 0.010, 0.010), location=(0, -0.292, 0.118),
        bevel=0.002, segments=2, mat=pal["led_status"], parent=root, col=col,
    )
    create_torus(
        "status-ring", major_radius=0.195, minor_radius=0.008, location=(0, 0, 0.156),
        major_segments=40, minor_segments=10, mat=pal["led_ring"], parent=root, col=col,
    )
    create_ring_disc(
        "floor-glow", inner_radius=0.12, outer_radius=0.20, location=(0, 0, 0.003),
        segments=36, mat=pal["floor_glow"], parent=root, col=col,
    )

    return [obj for obj in col.objects]
