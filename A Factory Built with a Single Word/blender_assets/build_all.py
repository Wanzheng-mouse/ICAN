"""Master headless Blender build script: exports all .glb templates & studio PNG previews.

Usage:
  blender --background --python blender_assets/build_all.py
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import bpy  # noqa: E402

from common import compute_bounds, export_glb, render_studio_preview  # noqa: E402
from build_agvs import build_heavy_agv, build_pallet_amr, build_tote_amr  # noqa: E402
from build_arms import build_cobot_arm, build_industrial_arm, build_palletizer_arm  # noqa: E402
from build_props import build_charger, build_station  # noqa: E402


REPO_ROOT = SCRIPT_DIR.parent
OUT_DIR = REPO_ROOT / "apps" / "web" / "public" / "models"
PREVIEW_DIR = OUT_DIR / "previews"


ASSETS = [
    ("tote_amr", build_tote_amr, (1.35, -1.65, 0.85)),
    ("pallet_amr", build_pallet_amr, (1.45, -1.55, 0.90)),
    ("heavy_agv", build_heavy_agv, (1.35, -1.65, 0.90)),
    ("robot_arm", build_industrial_arm, (1.35, -1.60, 0.72)),
    ("robot_arm_cobot", build_cobot_arm, (1.25, -1.65, 0.70)),
    ("robot_arm_palletizer", build_palletizer_arm, (1.35, -1.65, 0.78)),
    ("charger", build_charger, (-1.45, -1.55, 0.75)),
    ("station", build_station, (1.25, -1.65, 0.88)),
]


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    PREVIEW_DIR.mkdir(parents=True, exist_ok=True)
    manifest = {}

    for name, builder, cam_dir in ASSETS:
        print(f"[build_all] Building {name} ...")
        objs = builder()
        mesh_objs = [o for o in objs if o.type == 'MESH']
        mn, mx = compute_bounds(mesh_objs)
        size = mx - mn
        tris = sum(sum(max(0, len(p.vertices) - 2) for p in o.data.polygons) for o in mesh_objs)
        nodes = sorted(o.name for o in objs if o.type == 'EMPTY' and (o.name.startswith('arm-') or o.name.endswith('_Root')))
        glb_path = OUT_DIR / f"{name}.glb"
        preview_path = PREVIEW_DIR / f"{name}.png"

        export_glb(str(glb_path), objs)
        render_studio_preview(str(preview_path), mesh_objs, resolution=(960, 720), cam_dir=cam_dir, samples=16)

        size_bytes = os.path.getsize(glb_path)
        manifest[name] = {
            "glb": f"/models/{name}.glb",
            "preview": f"/models/previews/{name}.png",
            "bytes": size_bytes,
            "triangles": tris,
            "bounds_blender_m": [round(size.x, 3), round(size.y, 3), round(size.z, 3)],
            "rig_nodes": nodes,
        }
        print(f"[build_all]   -> {glb_path.name} ({size_bytes // 1024} KB, {tris} tris, nodes={nodes})")

    manifest_path = OUT_DIR / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[build_all] Wrote manifest: {manifest_path}")


if __name__ == "__main__":
    main()
