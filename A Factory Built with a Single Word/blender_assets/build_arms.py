"""Blender procedural hard-surface modeling for 3 articulated robot arm variants.

All 3 models keep EXACT joint hierarchy and unrotated Empty pivots so that
SimView3D/animation/ArmAnimator.ts drives them seamlessly after export_yup=True:
  Root
    └─ base meshes (static)
    └─ arm-J1  (yaw around Three.js Y = Blender Z)
         └─ arm-J2  (pitch around Three.js Z = Blender -Y)
              └─ arm-J3  (pitch around Three.js Z = Blender -Y)
                   └─ arm-J4  (pitch around Three.js Z = Blender -Y)
                        └─ arm-J6  (wrist / gripper / cargo mount point)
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
    create_tube_curve,
    ensure_collection,
    get_palette,
    make_empty,
)


def _add_servo_cap(name: str, loc, radius: float, length: float, pal, parent, col, accent_mat=None):
    """Machined cylindrical servo joint housing along Blender Y (Three.js Z pitch axis)."""
    create_cylinder(
        f"{name}_body", radius=radius, depth=length, location=loc,
        rotation=(math.pi / 2, 0.0, 0.0), vertices=32, bevel=radius * 0.08, segments=3,
        mat=pal["graphite"], parent=parent, col=col,
    )
    for sign in (-1.0, 1.0):
        create_cylinder(
            f"{name}_cap_{'F' if sign < 0 else 'B'}", radius=radius * 0.78, depth=length * 0.14,
            location=(loc[0], loc[1] + sign * (length * 0.50), loc[2]),
            rotation=(math.pi / 2, 0.0, 0.0), vertices=24, bevel=radius * 0.05, segments=2,
            mat=accent_mat or pal["titanium"], parent=parent, col=col,
        )
        create_torus(
            f"{name}_trim_{'F' if sign < 0 else 'B'}", major_radius=radius * 0.88, minor_radius=radius * 0.06,
            location=(loc[0], loc[1] + sign * (length * 0.44), loc[2]),
            rotation=(math.pi / 2, 0.0, 0.0), major_segments=28, minor_segments=8,
            mat=pal["chrome"], parent=parent, col=col,
        )


def _add_controller_cabinet(name_prefix: str, loc, pal, parent, col):
    cx, cy, cz = loc
    create_rounded_box(
        f"{name_prefix}_cab", (0.16, 0.13, 0.27), location=(cx, cy, cz + 0.135),
        bevel=0.008, segments=3, mat=pal["pearl_white"], parent=parent, col=col,
    )
    create_rounded_box(
        f"{name_prefix}_base", (0.168, 0.138, 0.022), location=(cx, cy, cz + 0.011),
        bevel=0.004, segments=2, mat=pal["graphite"], parent=parent, col=col,
    )
    create_rounded_box(
        f"{name_prefix}_bezel", (0.095, 0.012, 0.068), location=(cx, cy - 0.066, cz + 0.195),
        bevel=0.003, segments=2, mat=pal["visor_glass"], parent=parent, col=col,
    )
    create_rounded_box(
        f"{name_prefix}_screen", (0.078, 0.006, 0.050), location=(cx, cy - 0.071, cz + 0.195),
        bevel=0.001, segments=1, mat=pal["screen_glow"], parent=parent, col=col,
    )
    for lx in (-0.045, -0.02, 0.005):
        create_rounded_box(
            f"{name_prefix}_vent_{lx:.2f}", (0.018, 0.008, 0.005),
            location=(cx + lx, cy - 0.066, cz + 0.11), bevel=0.001, segments=1,
            mat=pal["titanium"], parent=parent, col=col,
        )
    # Emergency stop mushroom button on top
    create_cylinder(
        f"{name_prefix}_estop", radius=0.011, depth=0.016, location=(cx + 0.05, cy - 0.03, cz + 0.278),
        vertices=16, bevel=0.003, mat=pal["ind_orange"], parent=parent, col=col,
    )


def _add_parallel_gripper(pal, parent, col, scale: float = 1.0, accent=None):
    """Detailed industrial pneumatic parallel 2-finger gripper pointing down (-Z)."""
    create_cylinder(
        "wrist_flange", radius=0.032 * scale, depth=0.038 * scale, location=(0, 0, -0.018 * scale),
        vertices=24, bevel=0.004 * scale, mat=pal["titanium"], parent=parent, col=col,
    )
    create_torus(
        "wrist_led_ring", major_radius=0.033 * scale, minor_radius=0.0035 * scale, location=(0, 0, -0.004 * scale),
        major_segments=24, minor_segments=8, mat=pal["led_status"], parent=parent, col=col,
    )
    create_rounded_box(
        "gripper_housing", (0.088 * scale, 0.056 * scale, 0.044 * scale), location=(0, 0, -0.054 * scale),
        bevel=0.006 * scale, segments=3, mat=accent or pal["graphite"], parent=parent, col=col,
    )
    create_rounded_box(
        "gripper_rail", (0.078 * scale, 0.022 * scale, 0.014 * scale), location=(0, 0, -0.078 * scale),
        bevel=0.002 * scale, segments=2, mat=pal["chrome"], parent=parent, col=col,
    )
    for sx in (-0.028 * scale, 0.028 * scale):
        create_rounded_box(
            f"finger_{'L' if sx < 0 else 'R'}", (0.015 * scale, 0.036 * scale, 0.085 * scale),
            location=(sx, 0, -0.118 * scale), bevel=0.003 * scale, segments=2,
            mat=pal["brushed_steel"], parent=parent, col=col,
        )
        create_rounded_box(
            f"finger_pad_{'L' if sx < 0 else 'R'}", (0.007 * scale, 0.032 * scale, 0.048 * scale),
            location=(sx * 0.72, 0, -0.132 * scale), bevel=0.002 * scale, segments=1,
            mat=pal["matte_rubber"], parent=parent, col=col,
        )


def build_industrial_arm(col_name: str = "IndustrialArm") -> list[bpy.types.Object]:
    """Heavy 6-axis industrial picking arm (KUKA/FANUC inspired) in warm terracotta & graphite."""
    clear_scene()
    pal = get_palette()
    col = ensure_collection(col_name)
    root = make_empty("RobotArm_Root", col=col, size=0.1)

    # Heavy cast pedestal base with chamfered flange & 8 hex bolts
    create_cylinder(
        "base_flange", radius=0.225, depth=0.044, location=(0, 0, 0.022),
        vertices=36, bevel=0.006, segments=3, mat=pal["graphite"], parent=root, col=col,
    )
    create_cylinder(
        "base_riser", radius=0.165, depth=0.075, location=(0, 0, 0.078),
        radius_top=0.145, vertices=32, bevel=0.008, segments=3, mat=pal["dark_steel"], parent=root, col=col,
    )
    create_bolt_ring("base_bolt", count=8, ring_radius=0.195, z=0.048, bolt_radius=0.011, bolt_height=0.016, mat=pal["chrome"], parent=root, col=col)

    # Safety floor ring + controller cabinet
    create_ring_disc("safety_ring", inner_radius=0.28, outer_radius=0.315, location=(0, 0, 0.003), segments=40, mat=pal["safety_amber"], parent=root, col=col)
    _add_controller_cabinet("ctrl", (-0.30, 0.16, 0.0), pal, root, col)

    # J1 Rotating turret
    j1 = make_empty("arm-J1", location=(0, 0, 0.118), parent=root, col=col, size=0.08)
    create_cylinder(
        "j1_slewing_ring", radius=0.148, depth=0.028, location=(0, 0, 0.014),
        vertices=32, bevel=0.004, mat=pal["titanium"], parent=j1, col=col,
    )
    create_tapered_prism(
        "j1_turret", bottom_size=(0.24, 0.24), top_size=(0.21, 0.22), height=0.125,
        location=(0.015, 0, 0.026), top_offset=(0.02, 0.0), bevel=0.024, segments=4,
        mat=pal["terracotta"], parent=j1, col=col,
    )
    # Rear counterweight motor blister
    create_cylinder(
        "j1_motor", radius=0.068, depth=0.11, location=(-0.115, 0.0, 0.095),
        rotation=(0, math.pi / 2, 0), vertices=24, bevel=0.008, mat=pal["graphite"], parent=j1, col=col,
    )
    create_rounded_box(
        "j1_logo_plate", (0.12, 0.008, 0.028), location=(0.03, -0.116, 0.092),
        bevel=0.002, mat=pal["pearl_white"], parent=j1, col=col,
    )

    # J2 Shoulder assembly
    j2 = make_empty("arm-J2", location=(0.055, 0, 0.135), parent=j1, col=col, size=0.07)
    _add_servo_cap("j2_servo", (0, 0, 0), radius=0.078, length=0.23, pal=pal, parent=j2, col=col, accent_mat=pal["dark_steel"])
    # Ribbed cast upper arm tilted gently forward
    create_tapered_prism(
        "upper_arm_shell", bottom_size=(0.115, 0.105), top_size=(0.088, 0.088), height=0.39,
        location=(0, 0, 0.01), rotation=(0, 0.22, 0), bevel=0.018, segments=4,
        mat=pal["terracotta"], parent=j2, col=col,
    )
    # Side structural lightening rib
    for sy in (-0.052, 0.052):
        create_rounded_box(
            f"upper_rib_{'L' if sy > 0 else 'R'}", (0.044, 0.016, 0.28),
            location=(0.044, sy, 0.195), rotation=(0, 0.22, 0), bevel=0.005, segments=2,
            mat=pal["pearl_white"], parent=j2, col=col,
        )
    # Flexible cable dress pack along upper arm
    create_tube_curve(
        "upper_cable", [(-0.07, -0.058, 0.02), (-0.04, -0.075, 0.18), (0.02, -0.068, 0.34), (0.085, -0.056, 0.39)],
        radius=0.012, mat=pal["matte_rubber"], parent=j2, col=col,
    )

    # J3 Elbow housing
    j3 = make_empty("arm-J3", location=(0.088, 0, 0.388), parent=j2, col=col, size=0.065)
    _add_servo_cap("j3_servo", (0, 0, 0), radius=0.062, length=0.17, pal=pal, parent=j3, col=col, accent_mat=pal["terracotta"])
    create_cylinder(
        "j3_rear_motor", radius=0.048, depth=0.105, location=(-0.095, 0.02, 0.012),
        rotation=(0, math.pi / 2, 0), vertices=20, bevel=0.006, mat=pal["graphite"], parent=j3, col=col,
    )

    # J4 Forearm boom
    j4 = make_empty("arm-J4", location=(0.0, 0, 0.0), parent=j3, col=col, size=0.06)
    create_tapered_prism(
        "forearm_boom", bottom_size=(0.092, 0.088), top_size=(0.062, 0.062), height=0.295,
        location=(0.02, 0, 0.0), rotation=(0, 1.12, 0), bevel=0.014, segments=4,
        mat=pal["pearl_white"], parent=j4, col=col,
    )
    create_rounded_box(
        "forearm_stripe", (0.020, 0.074, 0.19), location=(0.145, 0, 0.068),
        rotation=(0, 1.12, 0), bevel=0.004, segments=2, mat=pal["terracotta"], parent=j4, col=col,
    )
    create_tube_curve(
        "forearm_cable", [(-0.02, -0.055, 0.04), (0.12, -0.066, 0.105), (0.25, -0.052, 0.142), (0.285, -0.028, 0.125)],
        radius=0.009, mat=pal["matte_rubber"], parent=j4, col=col,
    )
    _add_servo_cap("j5_wrist", (0.285, 0, 0.126), radius=0.042, length=0.105, pal=pal, parent=j4, col=col, accent_mat=pal["dark_steel"])

    # J6 Wrist & pneumatic parallel gripper
    j6 = make_empty("arm-J6", location=(0.285, 0, 0.112), parent=j4, col=col, size=0.05)
    _add_parallel_gripper(pal, j6, col, scale=1.08, accent=pal["graphite"])

    return [obj for obj in col.objects]


def build_cobot_arm(col_name: str = "CobotArm") -> list[bpy.types.Object]:
    """Sleek 6-axis collaborative robot arm (UR/Dobot inspired) in pearl white & anodized sage-teal."""
    clear_scene()
    pal = get_palette()
    col = ensure_collection(col_name)
    root = make_empty("CobotArm_Root", col=col, size=0.1)

    # Compact cylindrical pedestal
    create_cylinder(
        "cobot_base_plate", radius=0.175, depth=0.032, location=(0, 0, 0.016),
        vertices=36, bevel=0.005, segments=3, mat=pal["warm_silver"], parent=root, col=col,
    )
    create_cylinder(
        "cobot_pedestal", radius=0.112, depth=0.11, location=(0, 0, 0.082),
        vertices=32, bevel=0.006, mat=pal["pearl_white"], parent=root, col=col,
    )
    create_bolt_ring("cobot_bolt", count=6, ring_radius=0.145, z=0.034, bolt_radius=0.008, bolt_height=0.010, mat=pal["graphite"], parent=root, col=col)
    create_ring_disc("cobot_ring", inner_radius=0.22, outer_radius=0.245, location=(0, 0, 0.003), segments=36, mat=pal["sage_teal"], parent=root, col=col)

    # J1
    j1 = make_empty("arm-J1", location=(0, 0, 0.142), parent=root, col=col, size=0.07)
    create_cylinder(
        "cobot_j1_drum", radius=0.082, depth=0.095, location=(0, 0, 0.048),
        vertices=32, bevel=0.010, mat=pal["pearl_white"], parent=j1, col=col,
    )
    create_torus("cobot_j1_accent", major_radius=0.082, minor_radius=0.006, location=(0, 0, 0.012), major_segments=32, minor_segments=8, mat=pal["sage_teal"], parent=j1, col=col)

    # J2
    j2 = make_empty("arm-J2", location=(0, 0, 0.098), parent=j1, col=col, size=0.065)
    create_cylinder(
        "cobot_j2_cap", radius=0.064, depth=0.145, location=(0, -0.052, 0),
        rotation=(math.pi / 2, 0, 0), vertices=32, bevel=0.010, segments=3,
        mat=pal["sage_teal"], parent=j2, col=col,
    )
    create_cylinder(
        "cobot_j2_collar", radius=0.048, depth=0.045, location=(0.0, -0.108, 0.0),
        rotation=(math.pi / 2, 0, 0), vertices=28, bevel=0.004,
        mat=pal["warm_silver"], parent=j2, col=col,
    )
    create_cylinder(
        "cobot_upper_tube", radius=0.041, depth=0.33, location=(0.032, -0.112, 0.184),
        rotation=(0, 0.175, 0), vertices=28, bevel=0.004, mat=pal["pearl_white"], parent=j2, col=col,
    )

    # J3
    j3 = make_empty("arm-J3", location=(0.064, -0.112, 0.368), parent=j2, col=col, size=0.06)
    create_cylinder(
        "cobot_j3_cap", radius=0.054, depth=0.125, location=(0, 0.030, 0),
        rotation=(math.pi / 2, 0, 0), vertices=32, bevel=0.010, segments=3,
        mat=pal["sage_teal"], parent=j3, col=col,
    )
    create_cylinder(
        "cobot_j3_collar", radius=0.040, depth=0.040, location=(0, 0.072, 0),
        rotation=(math.pi / 2, 0, 0), vertices=28, bevel=0.004,
        mat=pal["warm_silver"], parent=j3, col=col,
    )

    # J4
    j4 = make_empty("arm-J4", location=(0, 0.074, 0), parent=j3, col=col, size=0.055)
    create_cylinder(
        "cobot_forearm_tube", radius=0.034, depth=0.24, location=(0.115, 0, 0.092),
        rotation=(0, 0.90, 0), vertices=28, bevel=0.004, mat=pal["pearl_white"], parent=j4, col=col,
    )
    create_cylinder(
        "cobot_j5_cap", radius=0.042, depth=0.088, location=(0.232, 0.0, 0.182),
        rotation=(math.pi / 2, 0, 0), vertices=28, bevel=0.010, segments=3,
        mat=pal["sage_teal"], parent=j4, col=col,
    )

    # J6 soft-touch gripper
    j6 = make_empty("arm-J6", location=(0.232, 0.0, 0.162), parent=j4, col=col, size=0.045)
    _add_parallel_gripper(pal, j6, col, scale=0.92, accent=pal["warm_silver"])

    return [obj for obj in col.objects]


def build_palletizer_arm(col_name: str = "PalletizerArm") -> list[bpy.types.Object]:
    """Heavy-duty box/palletizing robot arm with dual parallelogram stabilizer linkage and vacuum array EOAT."""
    clear_scene()
    pal = get_palette()
    col = ensure_collection(col_name)
    root = make_empty("PalletizerArm_Root", col=col, size=0.12)

    # Heavy bolted floor plate & gusseted pedestal
    create_rounded_box(
        "pal_base_plate", (0.50, 0.50, 0.046), location=(0, 0, 0.023),
        bevel=0.012, segments=3, mat=pal["graphite"], parent=root, col=col,
    )
    create_bolt_ring("pal_bolt", count=8, ring_radius=0.22, z=0.050, bolt_radius=0.013, bolt_height=0.018, mat=pal["chrome"], parent=root, col=col)
    create_cylinder(
        "pal_column", radius=0.195, depth=0.15, location=(0, 0, 0.118),
        radius_top=0.175, vertices=32, bevel=0.010, mat=pal["dark_steel"], parent=root, col=col,
    )
    create_ring_disc("pal_safety", inner_radius=0.33, outer_radius=0.37, location=(0, 0, 0.003), segments=40, mat=pal["safety_amber"], parent=root, col=col)
    _add_controller_cabinet("pal_ctrl", (-0.36, 0.18, 0.0), pal, root, col)

    # J1 massive turret with rear dual-cylinder balancer housing
    j1 = make_empty("arm-J1", location=(0, 0, 0.192), parent=root, col=col, size=0.09)
    create_tapered_prism(
        "pal_turret", bottom_size=(0.30, 0.28), top_size=(0.25, 0.24), height=0.165,
        location=(0, 0, 0.0), bevel=0.024, segments=4, mat=pal["safety_amber"], parent=j1, col=col,
    )
    for sy in (-0.095, 0.095):
        create_cylinder(
            f"pal_balancer_{'L' if sy > 0 else 'R'}", radius=0.046, depth=0.175,
            location=(-0.155, sy, 0.115), rotation=(0, -0.35, 0), vertices=20, bevel=0.006,
            mat=pal["graphite"], parent=j1, col=col,
        )

    # J2 dual parallel lift arm
    j2 = make_empty("arm-J2", location=(0.04, 0, 0.162), parent=j1, col=col, size=0.08)
    _add_servo_cap("pal_j2_servo", (0, 0, 0), radius=0.088, length=0.29, pal=pal, parent=j2, col=col, accent_mat=pal["graphite"])
    for sy in (-0.075, 0.075):
        create_rounded_box(
            f"pal_upper_arm_{'L' if sy > 0 else 'R'}", (0.095, 0.042, 0.44),
            location=(0.032, sy, 0.215), rotation=(0, 0.16, 0), bevel=0.010, segments=3,
            mat=pal["safety_amber"], parent=j2, col=col,
        )
    # Parallel stabilizer rod
    create_cylinder(
        "pal_stabilizer", radius=0.018, depth=0.42, location=(-0.068, 0.0, 0.215),
        rotation=(0, 0.16, 0), vertices=14, mat=pal["chrome"], parent=j2, col=col,
    )

    # J3 elbow
    j3 = make_empty("arm-J3", location=(0.068, 0, 0.428), parent=j2, col=col, size=0.07)
    _add_servo_cap("pal_j3_servo", (0, 0, 0), radius=0.074, length=0.22, pal=pal, parent=j3, col=col, accent_mat=pal["safety_amber"])

    # J4 horizontal boom
    j4 = make_empty("arm-J4", location=(0, 0, 0), parent=j3, col=col, size=0.065)
    create_tapered_prism(
        "pal_boom", bottom_size=(0.115, 0.115), top_size=(0.076, 0.082), height=0.355,
        location=(0.02, 0, 0.0), rotation=(0, 1.24, 0), bevel=0.016, segments=4,
        mat=pal["graphite"], parent=j4, col=col,
    )
    create_rounded_box(
        "pal_boom_badge", (0.024, 0.096, 0.21), location=(0.175, 0, 0.056),
        rotation=(0, 1.24, 0), bevel=0.004, mat=pal["safety_amber"], parent=j4, col=col,
    )

    # J6 wide vacuum-suction carton palletizing EOAT
    j6 = make_empty("arm-J6", location=(0.348, 0, 0.095), parent=j4, col=col, size=0.06)
    create_cylinder(
        "pal_wrist", radius=0.044, depth=0.062, location=(0, 0, -0.028),
        vertices=24, bevel=0.005, mat=pal["titanium"], parent=j6, col=col,
    )
    create_rounded_box(
        "vac_frame", (0.21, 0.16, 0.032), location=(0, 0, -0.074),
        bevel=0.006, segments=3, mat=pal["dark_steel"], parent=j6, col=col,
    )
    create_rounded_box(
        "vac_manifold", (0.17, 0.11, 0.018), location=(0, 0, -0.052),
        bevel=0.004, segments=2, mat=pal["warm_silver"], parent=j6, col=col,
    )
    for sx in (-0.068, 0.0, 0.068):
        for sy in (-0.048, 0.048):
            create_cylinder(
                f"suction_stem_{sx:.2f}_{sy:.2f}", radius=0.009, depth=0.026,
                location=(sx, sy, -0.102), vertices=12, mat=pal["chrome"], parent=j6, col=col,
            )
            create_cylinder(
                f"suction_cup_{sx:.2f}_{sy:.2f}", radius=0.020, depth=0.016,
                location=(sx, sy, -0.120), radius_top=0.011, vertices=16, mat=pal["matte_rubber"],
                parent=j6, col=col,
            )

    return [obj for obj in col.objects]
