"""'mansion_nightstand' generator: American 90s nightstand (mesa de cabeceira).
Follows mansion-asset-forge specification:
- Realism: Dark wood, metallic pull handle, beveled edges.
- Interactive parts: Drawer_Front with Drawer interior.
- Dimensions: ~0.6m height, ~0.5m width, ~0.45m depth.
- Optimized for mobile (Godot 4), < 12k triangles.
"""
import math
import bpy
from mathutils import Vector

def bones():
    """Define bone structure for animated parts (drawers/doors)."""
    return [
        ("root", (0, 0, 0), (0, 0, 0.10), None),
        ("drawer_front", (0, -0.15, 0.35), (0, -0.25, 0.35), "root"),
    ]

def build(a, material, part):
    """Build the nightstand geometry using the part helper."""
    # Materials following 90s American mansion style
    wood_mat = material("Wood", "#3B2417", 0.82)      # Dark Oak / Mahogany
    wood_inner = material("WoodInner", "#2A1810", 0.9)  # Darker for inside
    brass_mat = material("Brass", "#C5A059", 0.3)     # Brass/Metal pull handle
    top_mat = material("TopWood", "#4A321F", 0.75)    # Slightly lighter top

    parts = []

    # 1. Main body / cabinet box
    # Height: 0.6m, Width: 0.5m, Depth: 0.45m
    # Center z at 0.3m (base at z=0)
    body = part("MainBody", "cube", (0.5, 0.45, 0.56), (0, 0, 0.28), wood_mat, "", bevel=0.015, subsurf=1)
    parts.append(body)

    # 2. Top surface (slightly wider overhang)
    top = part("TopSlab", "cube", (0.54, 0.48, 0.04), (0, 0, 0.58), top_mat, "", bevel=0.01, subsurf=1)
    parts.append(top)

    # 3. Four legs (classic 90s tapered style)
    leg_sz_x, leg_sz_y, leg_h = 0.04, 0.04, 0.22
    for sx in (1, -1):
        for sy in (1, -1):
            lx = sx * 0.21
            ly = sy * 0.18
            leg = part(f"Leg_{sx}_{sy}", "cyl", (0.04, 0.03, leg_h), (lx, ly, leg_h / 2), wood_mat, "", taper=0.7, bevel=0.005)
            parts.append(leg)

    # 4. Drawer (Drawer_Front) with interior cavity appearance
    # Placed in the upper half
    drawer_w, drawer_d, drawer_h = 0.42, 0.38, 0.22
    drawer_front = part("Drawer_Front", "cube", (drawer_w, 0.03, drawer_h), (0, -0.215, 0.38), wood_mat, "drawer_front", bevel=0.008)
    parts.append(drawer_front)

    # Drawer pull handle (Brass)
    handle = part("Handle_Front", "cube", (0.12, 0.02, 0.025), (0, -0.235, 0.38), brass_mat, "drawer_front", bevel=0.005, subsurf=1)
    parts.append(handle)

    # Lower open shelf or cabinet compartment
    shelf = part("LowerCompartment", "cube", (0.44, 0.41, 0.24), (0, 0, 0.14), wood_inner, "", bevel=0.005)
    parts.append(shelf)

    # Set custom bones or weights if needed
    for obj in parts:
        if "Drawer" in obj.name or "Handle" in obj.name:
            obj["bone"] = "drawer_front"
        else:
            obj["bone"] = ""

    return parts
