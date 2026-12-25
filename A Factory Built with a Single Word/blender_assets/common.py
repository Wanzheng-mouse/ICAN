"""Shared Blender 4.x/5.x modeling, PBR material, glTF export, and preview render helpers."""

from __future__ import annotations

import math
import os
import sys
from pathlib import Path
from typing import Iterable, Optional, Sequence, Tuple

import bpy
import bmesh
from mathutils import Euler, Matrix, Vector


# ---------------------------------------------------------------------------
# Scene & collection utilities
# ---------------------------------------------------------------------------

def clear_scene() -> None:
    """Reset scene to a clean empty state."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = 'METRIC'
    scene.unit_settings.scale_length = 1.0


def ensure_collection(name: str, parent: Optional[bpy.types.Collection] = None) -> bpy.types.Collection:
    col = bpy.data.collections.get(name)
    if col is None:
        col = bpy.data.collections.new(name)
        target = parent if parent is not None else bpy.context.scene.collection
        target.children.link(col)
    return col


def link_to_collection(obj: bpy.types.Object, col: bpy.types.Collection) -> bpy.types.Object:
    for existing in list(obj.users_collection):
        existing.objects.unlink(obj)
    col.objects.link(obj)
    return obj


def make_empty(
    name: str,
    location: Tuple[float, float, float] = (0.0, 0.0, 0.0),
    parent: Optional[bpy.types.Object] = None,
    col: Optional[bpy.types.Collection] = None,
    size: float = 0.08,
) -> bpy.types.Object:
    obj = bpy.data.objects.new(name, None)
    obj.empty_display_type = 'ARROWS'
    obj.empty_display_size = size
    obj.location = location
    if col is not None:
        col.objects.link(obj)
    else:
        bpy.context.scene.collection.objects.link(obj)
    if parent is not None:
        obj.parent = parent
    return obj


def set_parent(child: bpy.types.Object, parent: bpy.types.Object) -> None:
    child.parent = parent


# ---------------------------------------------------------------------------
# Material library (Principled BSDF — Blender 4.x / 5.x compatible)
# ---------------------------------------------------------------------------

def _set_bsdf_input(bsdf: bpy.types.ShaderNode, names: Sequence[str], value) -> None:
    for name in names:
        sock = bsdf.inputs.get(name)
        if sock is not None:
            sock.default_value = value
            return


def make_pbr_mat(
    name: str,
    color: Tuple[float, float, float],
    metallic: float = 0.0,
    roughness: float = 0.4,
    coat: float = 0.0,
    coat_roughness: float = 0.12,
    emission: Optional[Tuple[float, float, float]] = None,
    emission_strength: float = 0.0,
    alpha: float = 1.0,
) -> bpy.types.Material:
    existing = bpy.data.materials.get(name)
    if existing is not None:
        return existing

    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    if bsdf is None:
        bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")

    _set_bsdf_input(bsdf, ["Base Color"], (color[0], color[1], color[2], alpha))
    _set_bsdf_input(bsdf, ["Metallic"], metallic)
    _set_bsdf_input(bsdf, ["Roughness"], roughness)
    _set_bsdf_input(bsdf, ["Coat Weight", "Clearcoat"], coat)
    _set_bsdf_input(bsdf, ["Coat Roughness", "Clearcoat Roughness"], coat_roughness)
    _set_bsdf_input(bsdf, ["Alpha"], alpha)

    if emission is not None and emission_strength > 0.0:
        _set_bsdf_input(bsdf, ["Emission Color", "Emission"], (emission[0], emission[1], emission[2], 1.0))
        _set_bsdf_input(bsdf, ["Emission Strength"], emission_strength)

    if alpha < 0.999:
        if hasattr(mat, "blend_method"):
            mat.blend_method = 'BLEND'
        mat.use_backface_culling = False

    return mat


def get_palette() -> dict[str, bpy.types.Material]:
    """Curated industrial PBR material palette aligned with warm-studio & high-end robotics aesthetics."""
    return {
        # Painted / anodized shells
        "pearl_white": make_pbr_mat("Mat_PearlWhite", (0.87, 0.85, 0.81), metallic=0.14, roughness=0.26, coat=0.45, coat_roughness=0.1),
        "warm_silver": make_pbr_mat("Mat_WarmSilver", (0.64, 0.62, 0.59), metallic=0.68, roughness=0.28, coat=0.15),
        "titanium": make_pbr_mat("Mat_Titanium", (0.36, 0.35, 0.34), metallic=0.82, roughness=0.30),
        "graphite": make_pbr_mat("Mat_Graphite", (0.11, 0.115, 0.125), metallic=0.45, roughness=0.42),
        "charcoal": make_pbr_mat("Mat_Charcoal", (0.055, 0.058, 0.065), metallic=0.25, roughness=0.52),
        "matte_rubber": make_pbr_mat("Mat_Rubber", (0.032, 0.032, 0.036), metallic=0.0, roughness=0.86),
        "chrome": make_pbr_mat("Mat_Chrome", (0.84, 0.84, 0.86), metallic=0.98, roughness=0.12),
        "brushed_steel": make_pbr_mat("Mat_BrushedSteel", (0.58, 0.59, 0.61), metallic=0.92, roughness=0.28),
        "dark_steel": make_pbr_mat("Mat_DarkSteel", (0.20, 0.21, 0.23), metallic=0.86, roughness=0.36),
        # Brand / robotics accents
        "terracotta": make_pbr_mat("Mat_Terracotta", (0.68, 0.33, 0.16), metallic=0.28, roughness=0.26, coat=0.55, coat_roughness=0.09),
        "ind_orange": make_pbr_mat("Mat_IndOrange", (0.88, 0.31, 0.06), metallic=0.24, roughness=0.25, coat=0.65, coat_roughness=0.08),
        "safety_amber": make_pbr_mat("Mat_SafetyAmber", (0.88, 0.58, 0.08), metallic=0.18, roughness=0.30, coat=0.40),
        "sage_teal": make_pbr_mat("Mat_SageTeal", (0.18, 0.44, 0.40), metallic=0.30, roughness=0.30, coat=0.35),
        "copper": make_pbr_mat("Mat_Copper", (0.76, 0.45, 0.24), metallic=0.90, roughness=0.26),
        "brass": make_pbr_mat("Mat_Brass", (0.82, 0.64, 0.26), metallic=0.92, roughness=0.24),
        # Optics / glass / screens
        "visor_glass": make_pbr_mat("Mat_VisorGlass", (0.02, 0.025, 0.032), metallic=0.12, roughness=0.06, coat=0.95, coat_roughness=0.03),
        "lens_dark": make_pbr_mat("Mat_LensDark", (0.015, 0.035, 0.055), metallic=0.2, roughness=0.04, coat=1.0, coat_roughness=0.02),
        "screen_glow": make_pbr_mat("Mat_ScreenGlow", (0.06, 0.14, 0.18), metallic=0.0, roughness=0.12, emission=(0.24, 0.68, 0.72), emission_strength=2.2),
        # Emissive indicators
        "led_status": make_pbr_mat("Mat_LedStatus", (0.16, 0.78, 0.46), metallic=0.0, roughness=0.18, emission=(0.18, 0.85, 0.48), emission_strength=3.0),
        "led_ring": make_pbr_mat("Mat_LedRing", (0.16, 0.78, 0.46), metallic=0.0, roughness=0.18, emission=(0.18, 0.85, 0.48), emission_strength=2.6),
        "led_amber": make_pbr_mat("Mat_LedAmber", (0.95, 0.62, 0.10), metallic=0.0, roughness=0.18, emission=(0.98, 0.64, 0.12), emission_strength=2.8),
        "led_warm_white": make_pbr_mat("Mat_LedWarmWhite", (0.98, 0.94, 0.86), metallic=0.0, roughness=0.15, emission=(1.0, 0.93, 0.80), emission_strength=2.4),
        "floor_glow": make_pbr_mat("Mat_FloorGlow", (0.16, 0.78, 0.46), metallic=0.0, roughness=0.4, emission=(0.18, 0.85, 0.48), emission_strength=1.5, alpha=0.28),
        "wood_deck": make_pbr_mat("Mat_WoodDeck", (0.58, 0.43, 0.27), metallic=0.0, roughness=0.72),
    }


def assign_mat(obj: bpy.types.Object, mat: bpy.types.Material) -> bpy.types.Object:
    if obj.data is None:
        return obj
    if len(obj.data.materials) == 0:
        obj.data.materials.append(mat)
    else:
        obj.data.materials[0] = mat
    return obj


# ---------------------------------------------------------------------------
# Smooth shading & bevel helpers (Blender 4.x / 5.x safe)
# ---------------------------------------------------------------------------

def shade_smooth(obj: bpy.types.Object, angle_deg: float = 38.0) -> None:
    if obj.type != 'MESH' or obj.data is None:
        return
    mesh = obj.data
    n = len(mesh.polygons)
    if n > 0:
        mesh.polygons.foreach_set("use_smooth", [True] * n)
    mesh.update()
    # Keep flat industrial faces crisp while keeping curved bevels silky smooth
    if len(mesh.polygons) > 6 and obj.modifiers.get("SharpEdges") is None:
        mod = obj.modifiers.new(name="SharpEdges", type='EDGE_SPLIT')
        mod.use_edge_angle = True
        mod.split_angle = math.radians(angle_deg)
        mod.use_edge_sharp = False
        apply_modifiers(obj)


def add_bevel(obj: bpy.types.Object, width: float = 0.008, segments: int = 3, angle_deg: float = 30.0) -> None:
    mod = obj.modifiers.new(name="Bevel", type='BEVEL')
    mod.width = width
    mod.segments = segments
    mod.limit_method = 'ANGLE'
    mod.angle_limit = math.radians(angle_deg)
    mod.harden_normals = False


def apply_modifiers(obj: bpy.types.Object) -> None:
    bpy.ops.object.select_all(action='DESELECT')
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    for mod in list(obj.modifiers):
        try:
            bpy.ops.object.modifier_apply(modifier=mod.name)
        except Exception:
            pass


def finalize_mesh(
    obj: bpy.types.Object,
    mat: bpy.types.Material,
    bevel: float = 0.0,
    segments: int = 3,
    parent: Optional[bpy.types.Object] = None,
    col: Optional[bpy.types.Collection] = None,
    smooth: bool = True,
) -> bpy.types.Object:
    if col is not None:
        link_to_collection(obj, col)
    assign_mat(obj, mat)
    if bevel > 0.0:
        add_bevel(obj, width=bevel, segments=segments)
        apply_modifiers(obj)
    if smooth:
        shade_smooth(obj)
    if parent is not None:
        obj.parent = parent
    return obj


# ---------------------------------------------------------------------------
# Primitive builders using bmesh (clean topology, exact dimensions)
# ---------------------------------------------------------------------------

def create_rounded_box(
    name: str,
    size: Tuple[float, float, float],
    location: Tuple[float, float, float] = (0.0, 0.0, 0.0),
    rotation: Tuple[float, float, float] = (0.0, 0.0, 0.0),
    bevel: float = 0.015,
    segments: int = 4,
    mat: Optional[bpy.types.Material] = None,
    parent: Optional[bpy.types.Object] = None,
    col: Optional[bpy.types.Collection] = None,
) -> bpy.types.Object:
    mesh = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=size, verts=bm.verts)
    if bevel > 0.0:
        bmesh.ops.bevel(
            bm,
            geom=list(bm.edges),
            offset=bevel,
            segments=segments,
            affect='EDGES',
            clamp_overlap=True,
        )
    bm.to_mesh(mesh)
    bm.free()

    obj = bpy.data.objects.new(name, mesh)
    obj.location = location
    obj.rotation_euler = rotation
    if col is not None:
        col.objects.link(obj)
    else:
        bpy.context.scene.collection.objects.link(obj)
    if mat is not None:
        assign_mat(obj, mat)
    shade_smooth(obj)
    if parent is not None:
        obj.parent = parent
    return obj


def create_tapered_prism(
    name: str,
    bottom_size: Tuple[float, float],
    top_size: Tuple[float, float],
    height: float,
    location: Tuple[float, float, float] = (0.0, 0.0, 0.0),
    rotation: Tuple[float, float, float] = (0.0, 0.0, 0.0),
    bevel: float = 0.012,
    segments: int = 3,
    top_offset: Tuple[float, float] = (0.0, 0.0),
    mat: Optional[bpy.types.Material] = None,
    parent: Optional[bpy.types.Object] = None,
    col: Optional[bpy.types.Collection] = None,
) -> bpy.types.Object:
    """Create a chamfered/tapered industrial housing prism centered on XY, extending 0..height on Z."""
    bx, by = bottom_size[0] / 2.0, bottom_size[1] / 2.0
    tx, ty = top_size[0] / 2.0, top_size[1] / 2.0
    ox, oy = top_offset
    verts = [
        (-bx, -by, 0.0), (bx, -by, 0.0), (bx, by, 0.0), (-bx, by, 0.0),
        (-tx + ox, -ty + oy, height), (tx + ox, -ty + oy, height),
        (tx + ox, ty + oy, height), (-tx + ox, ty + oy, height),
    ]
    faces = [
        (0, 3, 2, 1), (4, 5, 6, 7),
        (0, 1, 5, 4), (1, 2, 6, 5),
        (2, 3, 7, 6), (3, 0, 4, 7),
    ]
    mesh = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bm_verts = [bm.verts.new(v) for v in verts]
    for f in faces:
        bm.faces.new([bm_verts[i] for i in f])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    if bevel > 0.0:
        bmesh.ops.bevel(
            bm,
            geom=list(bm.edges),
            offset=bevel,
            segments=segments,
            affect='EDGES',
            clamp_overlap=True,
        )
    bm.to_mesh(mesh)
    bm.free()

    obj = bpy.data.objects.new(name, mesh)
    obj.location = location
    obj.rotation_euler = rotation
    if col is not None:
        col.objects.link(obj)
    else:
        bpy.context.scene.collection.objects.link(obj)
    if mat is not None:
        assign_mat(obj, mat)
    shade_smooth(obj)
    if parent is not None:
        obj.parent = parent
    return obj


def create_cylinder(
    name: str,
    radius: float,
    depth: float,
    location: Tuple[float, float, float] = (0.0, 0.0, 0.0),
    rotation: Tuple[float, float, float] = (0.0, 0.0, 0.0),
    vertices: int = 32,
    radius_top: Optional[float] = None,
    bevel: float = 0.0,
    segments: int = 2,
    mat: Optional[bpy.types.Material] = None,
    parent: Optional[bpy.types.Object] = None,
    col: Optional[bpy.types.Collection] = None,
) -> bpy.types.Object:
    r1 = radius
    r2 = radius if radius_top is None else radius_top
    mesh = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_cone(
        bm,
        cap_ends=True,
        cap_tris=False,
        segments=vertices,
        radius1=r1,
        radius2=r2,
        depth=depth,
    )
    if bevel > 0.0:
        cap_edges = [e for e in bm.edges if len(e.link_faces) == 2 and abs(e.link_faces[0].normal.dot(e.link_faces[1].normal)) < 0.7]
        if cap_edges:
            bmesh.ops.bevel(bm, geom=cap_edges, offset=bevel, segments=segments, affect='EDGES', clamp_overlap=True)
    bm.to_mesh(mesh)
    bm.free()

    obj = bpy.data.objects.new(name, mesh)
    obj.location = location
    obj.rotation_euler = rotation
    if col is not None:
        col.objects.link(obj)
    else:
        bpy.context.scene.collection.objects.link(obj)
    if mat is not None:
        assign_mat(obj, mat)
    shade_smooth(obj)
    if parent is not None:
        obj.parent = parent
    return obj


def create_torus(
    name: str,
    major_radius: float,
    minor_radius: float,
    location: Tuple[float, float, float] = (0.0, 0.0, 0.0),
    rotation: Tuple[float, float, float] = (0.0, 0.0, 0.0),
    major_segments: int = 40,
    minor_segments: int = 12,
    mat: Optional[bpy.types.Material] = None,
    parent: Optional[bpy.types.Object] = None,
    col: Optional[bpy.types.Collection] = None,
) -> bpy.types.Object:
    bpy.ops.mesh.primitive_torus_add(
        major_radius=major_radius,
        minor_radius=minor_radius,
        major_segments=major_segments,
        minor_segments=minor_segments,
        location=location,
        rotation=rotation,
    )
    obj = bpy.context.active_object
    obj.name = name
    return finalize_mesh(obj, mat, parent=parent, col=col, smooth=True)


def create_ring_disc(
    name: str,
    inner_radius: float,
    outer_radius: float,
    location: Tuple[float, float, float] = (0.0, 0.0, 0.0),
    segments: int = 40,
    mat: Optional[bpy.types.Material] = None,
    parent: Optional[bpy.types.Object] = None,
    col: Optional[bpy.types.Collection] = None,
) -> bpy.types.Object:
    mesh = bpy.data.meshes.new(name)
    bm = bmesh.new()
    inner_v = []
    outer_v = []
    for i in range(segments):
        a = (i / segments) * math.tau
        inner_v.append(bm.verts.new((math.cos(a) * inner_radius, math.sin(a) * inner_radius, 0.0)))
        outer_v.append(bm.verts.new((math.cos(a) * outer_radius, math.sin(a) * outer_radius, 0.0)))
    for i in range(segments):
        ni = (i + 1) % segments
        bm.faces.new((inner_v[i], outer_v[i], outer_v[ni], inner_v[ni]))
    bm.to_mesh(mesh)
    bm.free()

    obj = bpy.data.objects.new(name, mesh)
    obj.location = location
    if col is not None:
        col.objects.link(obj)
    else:
        bpy.context.scene.collection.objects.link(obj)
    if mat is not None:
        assign_mat(obj, mat)
    shade_smooth(obj)
    if parent is not None:
        obj.parent = parent
    return obj


def create_tube_curve(
    name: str,
    points: Sequence[Tuple[float, float, float]],
    radius: float = 0.008,
    bevel_res: int = 6,
    mat: Optional[bpy.types.Material] = None,
    parent: Optional[bpy.types.Object] = None,
    col: Optional[bpy.types.Collection] = None,
) -> bpy.types.Object:
    """Create a smooth industrial cable/hydraulic conduit following control points."""
    curve_data = bpy.data.curves.new(name=name + "_Curve", type='CURVE')
    curve_data.dimensions = '3D'
    curve_data.bevel_depth = radius
    curve_data.bevel_resolution = bevel_res
    curve_data.resolution_u = 16

    spline = curve_data.splines.new('NURBS')
    spline.points.add(len(points) - 1)
    for i, (x, y, z) in enumerate(points):
        spline.points[i].co = (x, y, z, 1.0)
    spline.use_endpoint_u = True

    curve_obj = bpy.data.objects.new(name, curve_data)
    if col is not None:
        col.objects.link(curve_obj)
    else:
        bpy.context.scene.collection.objects.link(curve_obj)

    bpy.ops.object.select_all(action='DESELECT')
    curve_obj.select_set(True)
    bpy.context.view_layer.objects.active = curve_obj
    bpy.ops.object.convert(target='MESH')
    mesh_obj = bpy.context.active_object
    mesh_obj.name = name
    return finalize_mesh(mesh_obj, mat, parent=parent, col=col, smooth=True)


def create_bolt_ring(
    name_prefix: str,
    count: int,
    ring_radius: float,
    z: float,
    bolt_radius: float = 0.008,
    bolt_height: float = 0.014,
    mat: Optional[bpy.types.Material] = None,
    parent: Optional[bpy.types.Object] = None,
    col: Optional[bpy.types.Collection] = None,
) -> None:
    for i in range(count):
        a = (i / count) * math.tau
        create_cylinder(
            f"{name_prefix}_{i:02d}",
            radius=bolt_radius,
            depth=bolt_height,
            location=(math.cos(a) * ring_radius, math.sin(a) * ring_radius, z),
            vertices=6,
            bevel=bolt_radius * 0.16,
            segments=1,
            mat=mat,
            parent=parent,
            col=col,
        )


def create_wheel(
    name: str,
    radius: float,
    width: float,
    location: Tuple[float, float, float],
    pal: dict[str, bpy.types.Material],
    parent: Optional[bpy.types.Object] = None,
    col: Optional[bpy.types.Collection] = None,
    mecanum: bool = False,
) -> bpy.types.Object:
    """Detailed industrial wheel with rubber tire, chamfered alloy rim, hubcap, and optional mecanum rollers."""
    grp = make_empty(name, location=location, parent=parent, col=col, size=0.03)
    # Tire along Y axis (Three.js Z axis after export)
    create_cylinder(
        f"{name}_tire",
        radius=radius,
        depth=width,
        rotation=(math.pi / 2, 0.0, 0.0),
        vertices=28,
        bevel=width * 0.12,
        segments=2,
        mat=pal["matte_rubber"],
        parent=grp,
        col=col,
    )
    # Alloy rim
    create_cylinder(
        f"{name}_rim",
        radius=radius * 0.64,
        depth=width * 1.06,
        rotation=(math.pi / 2, 0.0, 0.0),
        vertices=20,
        bevel=radius * 0.04,
        segments=2,
        mat=pal["warm_silver"],
        parent=grp,
        col=col,
    )
    # Center hub cap
    create_cylinder(
        f"{name}_hub",
        radius=radius * 0.28,
        depth=width * 1.18,
        rotation=(math.pi / 2, 0.0, 0.0),
        vertices=12,
        bevel=radius * 0.03,
        segments=1,
        mat=pal["terracotta"],
        parent=grp,
        col=col,
    )
    if mecanum:
        rollers = 10
        for i in range(rollers):
            a = (i / rollers) * math.tau
            rx = math.cos(a) * (radius * 0.94)
            rz = math.sin(a) * (radius * 0.94)
            create_cylinder(
                f"{name}_roller_{i:02d}",
                radius=radius * 0.17,
                depth=width * 0.92,
                location=(rx, 0.0, rz),
                rotation=(math.pi / 4, a + math.pi / 2, math.pi / 4),
                vertices=10,
                mat=pal["dark_steel"],
                parent=grp,
                col=col,
            )
    return grp


# ---------------------------------------------------------------------------
# glTF export
# ---------------------------------------------------------------------------

def export_glb(filepath: str, objects: Optional[Iterable[bpy.types.Object]] = None) -> None:
    Path(filepath).parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.object.select_all(action='DESELECT')
    if objects is not None:
        for obj in objects:
            obj.select_set(True)
        use_selection = True
    else:
        use_selection = False

    bpy.ops.export_scene.gltf(
        filepath=filepath,
        export_format='GLB',
        use_selection=use_selection,
        export_yup=True,
        export_apply=False,
        export_texcoords=True,
        export_normals=True,
        export_materials='EXPORT',
        export_cameras=False,
        export_lights=False,
    )


# ---------------------------------------------------------------------------
# Studio preview rendering (warm studio look, crisp silhouettes)
# ---------------------------------------------------------------------------

def compute_bounds(objs: Iterable[bpy.types.Object]) -> Tuple[Vector, Vector]:
    bpy.context.view_layer.update()
    pts = []
    for obj in objs:
        if obj.type != 'MESH':
            continue
        for corner in obj.bound_box:
            pts.append(obj.matrix_world @ Vector(corner))
    if not pts:
        return Vector((-0.5, -0.5, 0.0)), Vector((0.5, 0.5, 1.0))
    mn = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    mx = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    return mn, mx


def render_studio_preview(
    output_path: str,
    focus_objects: Iterable[bpy.types.Object],
    resolution: Tuple[int, int] = (960, 720),
    cam_dir: Tuple[float, float, float] = (1.35, -1.55, 0.92),
    samples: int = 24,
) -> None:
    """Render a clean warm-studio 3/4 preview image using EEVEE."""
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    scene = bpy.context.scene

    # Select an available engine cleanly across Blender 4.x / 5.x
    available = {e.identifier for e in scene.render.bl_rna.properties['engine'].enum_items}
    if 'BLENDER_EEVEE_NEXT' in available:
        scene.render.engine = 'BLENDER_EEVEE_NEXT'
    elif 'BLENDER_EEVEE' in available:
        scene.render.engine = 'BLENDER_EEVEE'
    else:
        scene.render.engine = 'CYCLES'
        scene.cycles.samples = samples

    if hasattr(scene, 'eevee') and hasattr(scene.eevee, 'taa_render_samples'):
        scene.eevee.taa_render_samples = samples

    scene.render.resolution_x = resolution[0]
    scene.render.resolution_y = resolution[1]
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    scene.render.filepath = output_path
    scene.render.film_transparent = False

    # Tone mapping
    scene.view_settings.view_transform = 'AgX' if 'AgX' in {i.identifier for i in scene.view_settings.bl_rna.properties['view_transform'].enum_items} else 'Filmic'
    try:
        scene.view_settings.look = 'AgX - Medium High Contrast' if scene.view_settings.view_transform == 'AgX' else 'None'
    except Exception:
        pass
    scene.view_settings.exposure = -0.15

    # Warm soft studio world
    world = bpy.data.worlds.new("StudioWorld")
    scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    bg = nt.nodes.get("Background")
    if bg is not None:
        bg.inputs[0].default_value = (0.76, 0.72, 0.67, 1.0)
        bg.inputs[1].default_value = 0.44

    focus_list = list(focus_objects)
    mn, mx = compute_bounds(focus_list)
    center = (mn + mx) * 0.5
    extent = mx - mn
    radius = max(extent.x, extent.y, extent.z, 0.35) * 0.75

    # Studio backdrop floor
    studio_col = ensure_collection("_Studio")
    floor_mat = make_pbr_mat("Mat_StudioFloor", (0.72, 0.68, 0.63), metallic=0.0, roughness=0.82)
    bpy.ops.mesh.primitive_plane_add(size=max(radius * 18.0, 12.0), location=(center.x, center.y, mn.z - 0.001))
    floor = bpy.context.active_object
    floor.name = "_StudioFloor"
    finalize_mesh(floor, floor_mat, col=studio_col, smooth=False)

    # Three-point warm-key / cool-fill / crisp-rim lighting
    def add_area(name, loc, energy, size, color):
        ldata = bpy.data.lights.new(name=name, type='AREA')
        ldata.energy = energy
        ldata.size = size
        ldata.color = color
        lobj = bpy.data.objects.new(name=name, object_data=ldata)
        lobj.location = loc
        direction = center - lobj.location
        lobj.rotation_euler = direction.to_track_quat('-Z', 'Y').to_euler()
        studio_col.objects.link(lobj)

    d = max(radius * 4.5, 2.2)
    add_area("_Key", (center.x + d * 0.85, center.y - d * 0.95, center.z + d * 1.15), energy=d * d * 24.0, size=d * 0.9, color=(1.0, 0.95, 0.88))
    add_area("_Fill", (center.x - d * 1.0, center.y - d * 0.55, center.z + d * 0.55), energy=d * d * 9.0, size=d * 1.3, color=(0.86, 0.91, 0.98))
    add_area("_Rim", (center.x - d * 0.4, center.y + d * 1.1, center.z + d * 0.85), energy=d * d * 15.0, size=d * 0.7, color=(1.0, 0.97, 0.92))

    # Camera framed on object bounds
    cam_data = bpy.data.cameras.new("_PreviewCam")
    cam_data.lens = 50.0
    cam_obj = bpy.data.objects.new("_PreviewCam", cam_data)
    vec = Vector(cam_dir).normalized()
    dist = radius * 4.1
    cam_obj.location = center + vec * dist
    cam_obj.rotation_euler = (center - cam_obj.location).to_track_quat('-Z', 'Y').to_euler()
    studio_col.objects.link(cam_obj)
    scene.camera = cam_obj

    bpy.ops.render.render(write_still=True)

    # Clean up studio helpers if needed later
    for obj in list(studio_col.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    bpy.data.collections.remove(studio_col)
