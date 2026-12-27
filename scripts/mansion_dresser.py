"""'mansion_dresser' generator: American 80s dresser (cômoda americana).
Follows mansion-asset-forge specification:
- Realism: Dark wood with brass hardware, beveled edges, worn textures.
- Interactive parts: 5 sliding drawers (Drawer_01-05_Front, Drawer_01-05_Inner).
- Dimensions: 1.2m height, 0.50m width, 0.90m depth.
- Optimized for mobile (Godot 4), < 12k triangles.
- Drawer slide: 0.35m travel, the drawer box stays inside the carcass when open.
- Bordered top (moldura), turned legs, brass handles, beveled edges.
"""
import math
import bmesh
import bpy

# Metres. Front of the dresser faces -Y.
H, W, D = 1.20, 0.50, 0.90
PANEL = 0.025          # carcass panel thickness
LEG_H = 0.22
FRONT_T = 0.03         # drawer front thickness
DRAWER_H, GAP = 0.165, 0.015
BOX_DEPTH = 0.40       # longer than the travel, so the box never leaves the carcass
SLIDE = 0.35
FRONT_Y = -D / 2 + FRONT_T / 2
# Drawer_01 is the top one
DRAWER_Z = [LEG_H + 0.03 + DRAWER_H / 2 + (4 - i) * (DRAWER_H + GAP) for i in range(5)]


def bones():
    """One bone per drawer; head = closed position, tail = 0.35 m open (-Y)."""
    y = -D / 2 + FRONT_T
    return [("root", (0, 0, 0), (0, 0, 0.10), None)] + [
        (f"drawer_{i:02d}", (0, y, z), (0, y - SLIDE, z), "root")
        for i, z in enumerate(DRAWER_Z, 1)
    ]


def _join(objs, name):
    """Merge several parts (same material and bone) into one mesh object."""
    bm = bmesh.new()
    for o in objs:
        bm.from_mesh(o.data)
    first = objs[0]
    bm.to_mesh(first.data)
    bm.free()
    for o in objs[1:]:
        me = o.data
        bpy.data.objects.remove(o)
        bpy.data.meshes.remove(me)
    first.name = name
    first.data.name = name
    return first


def build(a, material, part):
    """Hollow carcass on four turned legs with five overlay drawers."""
    wood = material("Wood", "#5D4037", 0.85)
    wood_inner = material("WoodInner", "#4A321F", 0.9)
    brass = material("Brass", "#C5A059", 0.25)
    top = material("TopWood", "#3E2723", 0.75)

    def box(name, size, loc, mat, bone="", bevel=0.003):
        return part(name, "cube", size, loc, mat, bone, bevel=bevel)

    case_top = 1.18
    case_h = case_top - LEG_H
    case_z = LEG_H + case_h / 2
    case_d = D - FRONT_T              # carcass starts behind the drawer fronts
    case_y = FRONT_T / 2

    body = [box(f"_side_{s}", (PANEL, case_d, case_h), (s * (W - PANEL) / 2, case_y, case_z), wood)
            for s in (-1, 1)]
    body.append(box("_case_top", (W - 2 * PANEL, case_d, PANEL), (0, case_y, case_top - PANEL / 2), wood))
    parts = [_join(body, "MainBody")]
    parts.append(box("BackWall", (W - 2 * PANEL, PANEL, case_h),
                     (0, D / 2 - PANEL / 2, case_z), wood_inner))
    parts.append(box("BottomShelf", (W - 2 * PANEL, case_d - PANEL, PANEL),
                     (0, case_y - PANEL / 2, LEG_H + PANEL / 2), wood_inner))

    rim = 0.05
    parts.append(box("TopInner", (W - 2 * rim, D - 2 * rim, 0.015), (0, 0, case_top + 0.0075), top))
    for name, y in (("TopFrontBorder", -D / 2 + rim / 2), ("TopBackBorder", D / 2 - rim / 2)):
        parts.append(box(name, (W, rim, H - case_top), (0, y, (H + case_top) / 2), top))
    for name, x in (("TopLeftBorder", -W / 2 + rim / 2), ("TopRightBorder", W / 2 - rim / 2)):
        parts.append(box(name, (rim, D - 2 * rim, H - case_top), (x, 0, (H + case_top) / 2), top))

    for sx in (1, -1):
        for sy in (1, -1):
            parts.append(part(f"Leg_{sx}_{sy}", "cyl", (0.05, 0.05, LEG_H),
                              (sx * (W / 2 - 0.035), sy * (D / 2 - 0.035), LEG_H / 2),
                              wood, "", taper=1.3, bevel=0.003, segments=8))

    wall, box_w, box_h = 0.012, W - 2 * PANEL - 0.012, 0.12
    back_of_front = -D / 2 + FRONT_T
    mid_y = back_of_front + BOX_DEPTH / 2
    for i, z in enumerate(DRAWER_Z, 1):
        bone = f"drawer_{i:02d}"
        parts.append(box(f"Drawer_{i:02d}_Front", (W - 0.01, FRONT_T, DRAWER_H),
                         (0, FRONT_Y, z), wood, bone, bevel=0.006))
        low = z - DRAWER_H / 2 + 0.02
        tray = [box(f"_bottom_{i}", (box_w, BOX_DEPTH, wall), (0, mid_y, low + wall / 2),
                    wood_inner, bone, bevel=0.0)]
        tray += [box(f"_wall_{i}_{s}", (wall, BOX_DEPTH, box_h),
                     (s * (box_w - wall) / 2, mid_y, low + box_h / 2), wood_inner, bone, bevel=0.0)
                 for s in (-1, 1)]
        tray.append(box(f"_rear_{i}", (box_w - 2 * wall, wall, box_h),
                        (0, back_of_front + BOX_DEPTH - wall / 2, low + box_h / 2),
                        wood_inner, bone, bevel=0.0))
        parts.append(_join(tray, f"Drawer_{i:02d}_Inner"))
        parts.append(box(f"Handle_{i:02d}", (0.14, 0.015, 0.025),
                         (0, -D / 2 - 0.0075, z), brass, bone))
        parts.append(box(f"Drawer_{i:02d}_Bevel", (W - 0.07, 0.006, 0.01),
                         (0, -D / 2 - 0.003, z - DRAWER_H / 2 + 0.02), top, bone, bevel=0.002))
    return parts
