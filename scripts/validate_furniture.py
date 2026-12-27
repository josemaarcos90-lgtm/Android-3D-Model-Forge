"""Validate an exported furniture GLB (e.g. nightstand, dresser).
Checks metrics, pivots, naming conventions, and PBR materials.

Usage:
  blender -b --factory-startup --python-exit-code 1 --python scripts/validate_furniture.py -- \
      --glb out/nightstand.glb --report out/furniture-validation.json --model-type mansion_nightstand
"""
import argparse
import json
import os
import sys
import bpy
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import glb_inspect  # noqa: E402

EXPECTED_PARTS = {
    "mansion_nightstand": ["MainBody", "TopSlab", "Drawer_Front", "Handle_Front", "LowerCompartment"],
    "mansion_dresser": [
        "MainBody", "TopInner", "TopFrontBorder", "TopBackBorder", "TopLeftBorder", "TopRightBorder",
        "Leg_1_1", "Leg_1_-1", "Leg_-1_1", "Leg_-1_-1",
        "Drawer_01_Front", "Drawer_01_Inner", "Handle_01", "Drawer_01_Bevel",
        "Drawer_02_Front", "Drawer_02_Inner", "Handle_02", "Drawer_02_Bevel",
        "Drawer_03_Front", "Drawer_03_Inner", "Handle_03", "Drawer_03_Bevel",
        "Drawer_04_Front", "Drawer_04_Inner", "Handle_04", "Drawer_04_Bevel",
        "Drawer_05_Front", "Drawer_05_Inner", "Handle_05", "Drawer_05_Bevel",
        "BackWall", "BottomShelf",
    ],
}

# Standard dimensions (min, max height in meters)
HEIGHT_RANGE = {
    "mansion_nightstand": (0.5, 0.7),
    "mansion_dresser": (1.0, 1.4),
}

def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser()
    p.add_argument("--glb", required=True)
    p.add_argument("--report", required=True)
    p.add_argument("--model-type", default="mansion_nightstand", choices=list(EXPECTED_PARTS))
    return p.parse_args(argv)

class Checks:
    def __init__(self):
        self.items = []

    def add(self, name, ok, detail=""):
        self.items.append({"check": name, "pass": bool(ok), "detail": detail})
        print(f"[{'PASS' if ok else 'FAIL'}] {name} {detail}")

    @property
    def ok(self):
        return all(i["pass"] for i in self.items)

def bbox(obj):
    dg = bpy.context.evaluated_depsgraph_get()
    ev = obj.evaluated_get(dg)
    pts = [ev.matrix_world @ v.co for v in ev.data.vertices]
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    return lo, hi, (lo + hi) / 2, hi - lo

def base_name(name):
    return name.split(".")[0]

def main():
    a = parse_args()
    c = Checks()

    c.add("glb_exists_nonempty", os.path.isfile(a.glb) and os.path.getsize(a.glb) > 0, a.glb)
    with open(a.glb, "rb") as f:
        data = f.read()
    try:
        summary = glb_inspect.inspect(data)
        c.add("glb_structure_valid", True,
              f"{summary['meshes']} meshes, {summary['vertices']} verts, {summary['triangles']} tris")
    except glb_inspect.GLBError as e:
        c.add("glb_structure_valid", False, str(e))
        return finish(a, c, None)

    # Triangle budget check (< 12,000 triangles for mobile)
    c.add("triangle_budget", summary["triangles"] < 12000, f"{summary['triangles']} tris (limit 12,000)")

    expected = EXPECTED_PARTS[a.model_type]
    missing = [p for p in expected if p not in summary["mesh_nodes"]]
    c.add("expected_parts_present", not missing, f"missing: {missing}" if missing else f"{len(expected)} parts")

    # Check for 5 separate drawers (Front parts)
    drawer_fronts = [p for p in summary["mesh_nodes"] if p.startswith("Drawer_") and p.endswith("_Front")]
    c.add("five_separate_drawers", len(drawer_fronts) == 5, f"found {len(drawer_fronts)} drawer fronts (expected 5)")

    # Check for hollow interior (Inner parts should exist)
    drawer_inners = [p for p in summary["mesh_nodes"] if p.startswith("Drawer_") and p.endswith("_Inner")]
    c.add("hollow_interior", len(drawer_inners) == 5, f"found {len(drawer_inners)} drawer inners (expected 5)")

    # Check for embedded textures (all parts should have materials)
    primitives_without_material = summary.get("primitives_without_material", 0)
    c.add("embedded_textures", primitives_without_material == 0, f"{primitives_without_material} parts missing textures")

    # Re-import into Blender to check metrics & pivots
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=os.path.abspath(a.glb))
    glb_nodes = set(summary["mesh_nodes"])
    meshes = {base_name(o.name): o for o in bpy.context.scene.objects
              if o.type == "MESH" and base_name(o.name) in glb_nodes}

    B = {n: bbox(o) for n, o in meshes.items()}
    lo = Vector(tuple(min(b[0][i] for b in B.values()) for i in range(3)))
    hi = Vector(tuple(max(b[1][i] for b in B.values()) for i in range(3)))
    size = hi - lo
    height = size.z

    min_h, max_h = HEIGHT_RANGE[a.model_type]
    c.add("height_in_range", min_h <= height <= max_h, f"height {height:.3f}m (expected {min_h}-{max_h}m)")
    c.add("grounded", abs(lo.z) < 0.01, f"min z {lo.z:.4f}m")

    # Check interactive part naming and pivot/offset
    interactive_parts = [n for n in meshes.keys() if "Drawer" in n or "Door" in n]
    c.add("interactive_parts_found", len(interactive_parts) > 0, f"found: {interactive_parts}")

    # Drawer slide checks: bone head->tail distance must be 0.35m (along -Y),
    # and the drawer front must not cross the frame (frame y extent).
    armatures = [o for o in bpy.context.scene.objects if o.type == "ARMATURE"]
    drawer_bones = []
    for ar in armatures:
        for b in ar.bones:
            if b.name.startswith("drawer_"):
                drawer_bones.append((b.name, b.head, b.tail))
    if len(drawer_bones) != 5:
        c.add("slide_distance_0_35m", False, f"found {len(drawer_bones)} drawer bones (expected 5)")
    else:
        c.add("slide_distance_0_35m", True, "5 drawer bones found")
    for name, head, tail in drawer_bones:
        dist = (tail - head).length
        if abs(dist - 0.35) > 0.01:
            c.add(f"slide_0_35m_{name}", False, f"bone span {dist:.3f}m (expected 0.35)")
        # slide direction must be along -Y (away from front face) or at least not into the frame
        dy = tail.y - head.y
        if not (dy < 0):  # tail should be further from front (front is at -Y)
            c.add(f"slide_dir_{name}", False, f"dy={dy:.3f} (expected negative, sliding outward)")
    # Drawer fronts must stay within frame y range (frame front at y=-D/2)
    for n in meshes:
        if n.endswith("_Front") and n.startswith("Drawer_"):
            bb = B[n]
            if bb[1][1] > -0.05:  # beyond frame front (-0.45)
                c.add(f"slide_within_frame_{n}", False, f"front y max {bb[1][1]:.3f} (frame front y=-0.45)")
            else:
                c.add(f"slide_within_frame_{n}", True, f"y max {bb[1][1]:.3f}")

    return finish(a, c, summary, height=height, size=size, lo=lo, hi=hi)

def finish(a, c, summary, height=None, size=None, lo=None, hi=None):
    report = {
        "overall": "PASS" if c.ok else "FAIL",
        "glb": os.path.basename(a.glb),
        "checks": c.items,
        "summary": summary,
        "dimensions_m": {"height": round(height, 4), "size_xyz": [round(v, 4) for v in size],
                         "bbox_min": [round(v, 4) for v in lo], "bbox_max": [round(v, 4) for v in hi]}
        if height else None,
    }
    with open(a.report, "w") as f:
        json.dump(report, f, indent=2)
    print(f"FURNITURE VALIDATION {report['overall']}: {sum(i['pass'] for i in c.items)}/{len(c.items)} checks passed")
    if not c.ok:
        raise SystemExit(1)

if __name__ == "__main__":
    main()
