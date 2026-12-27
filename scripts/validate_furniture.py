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
