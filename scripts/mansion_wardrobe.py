"""'mansion_wardrobe' generator: American 90s Wardrobe (guarda-roupa clássico).
Follows mansion-asset-forge specification:
- Realism: Dark mahogany/oak wood, brass handles, crown moulding, beveled panels.
- Interactive parts: Two doors (Door_L, Door_R) and two sliding drawers (Drawer_01, Drawer_02).
- Dimensions: 2.10m height, 1.20m width, 0.60m depth.
- Optimized for mobile (Godot 4), < 12k triangles.
"""
import math
import bmesh
import bpy
import numpy as np

# Metres. Front of wardrobe faces -Y.
H, W, D = 2.10, 1.20, 0.60
PANEL = 0.03
LEG_H = 0.10
CROWN_H = 0.08
OVERHANG = 0.03
CASE_W = W - 2 * OVERHANG
CASE_D = D - 0.03 # depth behind front face
FRONT_T = 0.035

# Vertical layout:
# Z=0 to LEG_H: Legs and base skirt
# Z=LEG_H to LEG_H + 0.55: 2 Drawers (Drawer 02 at bottom, Drawer 01 above)
# Z=LEG_H + 0.55 to H - CROWN_H: Double doors closet
DOOR_H = (H - CROWN_H) - (LEG_H + 0.55) - 0.01
DOOR_W = (CASE_W - 0.01) / 2
DOOR_Z = LEG_H + 0.55 + DOOR_H / 2

DRAWER_H = 0.25
DRAWER_Z = [LEG_H + 0.38, LEG_H + 0.12] # Drawer 01 (top), Drawer 02 (bottom)
BOX_DEPTH = 0.48
SLIDE = 0.40
FRONT_Y = -D / 2 + FRONT_T / 2


def bones():
    """Bones for doors (pivoted on outer hinges) and drawers (sliding along Y)."""
    hinge_y = -D / 2 + FRONT_T
    return [
        ("root", (0, 0, 0), (0, 0, 0.10), None),
        ("door_l", (-CASE_W / 2, hinge_y, DOOR_Z), (-CASE_W / 2, hinge_y - 0.3, DOOR_Z), "root"),
        ("door_r", (CASE_W / 2, hinge_y, DOOR_Z), (CASE_W / 2, hinge_y - 0.3, DOOR_Z), "root"),
        ("drawer_01", (0, hinge_y, DRAWER_Z[0]), (0, hinge_y - SLIDE, DRAWER_Z[0]), "root"),
        ("drawer_02", (0, hinge_y, DRAWER_Z[1]), (0, hinge_y - SLIDE, DRAWER_Z[1]), "root"),
    ]


def _join(objs, name):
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


def _wood_texture(mat, hex_color, seed):
    size = 1024
    rng = np.random.default_rng(seed)
    t = np.linspace(0, 1, size, endpoint=False)
    u, v = np.meshgrid(t, t)

    def streaks(cells, coord):
        values = rng.random(cells)
        x = (coord % 1.0) * cells
        i = x.astype(int) % cells
        f = x - np.floor(x)
        f = f * f * (3 - 2 * f)
        return values[i] * (1 - f) + values[(i + 1) % cells] * f - 0.5

    drift = v + 0.005 * np.sin(2 * np.pi * (u + rng.random()))
    pores = np.repeat(rng.random((size, size // 32)), 32, axis=1) - 0.5
    shade = 1.0 + 0.30 * streaks(12, drift) + 0.22 * streaks(48, drift) + 0.08 * pores
    base = np.array([int(hex_color[i:i + 2], 16) / 255 for i in (1, 3, 5)])
    rgba = np.ones((size, size, 4), dtype=np.float32)
    rgba[..., :3] = np.clip(base * shade[..., None], 0, 1)
    img = bpy.data.images.new(f"{mat.name}_grain", size, size, alpha=True)
    img.pixels.foreach_set(rgba.ravel())
    img.pack()
    nodes = mat.node_tree.nodes
    tex = nodes.new("ShaderNodeTexImage")
    tex.image = img
    mat.node_tree.links.new(tex.outputs["Color"], nodes["Principled BSDF"].inputs["Base Color"])


def _box_uv(obj):
    me = obj.data
    layer = me.uv_layers.active or me.uv_layers.new(name="UVMap")
    for poly in me.polygons:
        n = poly.normal
        axis = max(range(3), key=lambda i: abs(n[i]))
        for li in poly.loop_indices:
            co = me.vertices[me.loops[li].vertex_index].co
            u, v = (co.y, co.z) if axis == 0 else (co.x, co.z) if axis == 1 else (co.x, co.y)
            layer.data[li].uv = (u / 0.8, v / 0.8)


def build(a, material, part):
    wood = material("Wood", "#4E342E", 0.85)
    wood_inner = material("WoodInner", "#3E2723", 0.9)
    brass = material("Brass", "#8F6F36", 0.38)
    top_wood = material("TopWood", "#3E2723", 0.75)

    _wood_texture(wood, "#4E342E", 10)
    _wood_texture(wood_inner, "#3A231C", 11)
    _wood_texture(top_wood, "#321C16", 12)
    brass.node_tree.nodes["Principled BSDF"].inputs["Metallic"].default_value = 1.0

    def box(name, size, loc, mat, bone="", bevel=0.003):
        return part(name, "cube", size, loc, mat, bone, bevel=bevel)

    case_h = H - LEG_H - CROWN_H
    case_z = LEG_H + case_h / 2
    case_y = FRONT_T / 2

    # Main structure: sides, mid shelf, bottom floor
    body = [
        box(f"_side_{s}", (PANEL, CASE_D, case_h), (s * (CASE_W - PANEL) / 2, case_y, case_z), wood)
        for s in (-1, 1)
    ]
    body.append(box("_case_top", (CASE_W - 2 * PANEL, CASE_D, PANEL), (0, case_y, H - CROWN_H - PANEL / 2), wood))
    body.append(box("_mid_shelf", (CASE_W - 2 * PANEL, CASE_D, PANEL), (0, case_y, LEG_H + 0.53), wood_inner))
    body.append(box("_divider", (PANEL, CASE_D, 0.52), (0, case_y, LEG_H + 0.26), wood_inner))

    # Skirt & Rails
    rail_y = -D / 2 + FRONT_T + 0.01
    body.append(box("_skirt", (CASE_W - 2 * PANEL, 0.02, 0.04), (0, rail_y, LEG_H + 0.02), wood))
    body.append(box("_rail_mid", (CASE_W - 2 * PANEL, 0.02, 0.025), (0, rail_y, LEG_H + 0.26), wood))

    parts = [_join(body, "MainBody")]
    parts.append(box("BackWall", (CASE_W - 2 * PANEL, PANEL, case_h), (0, D / 2 - PANEL / 2, case_z), wood_inner))
    parts.append(box("BottomShelf", (CASE_W - 2 * PANEL, CASE_D - PANEL, PANEL), (0, case_y - PANEL / 2, LEG_H + PANEL / 2), wood_inner))

    # Crown Moulding at Top
    crown = [
        box("_crown_top", (W, D, 0.025), (0, 0, H - 0.0125), top_wood, bevel=0.005),
        box("_crown_mid", (W - 0.02, D - 0.02, 0.03), (0, 0, H - 0.04), top_wood, bevel=0.005),
        box("_crown_bot", (W - 0.04, D - 0.04, 0.025), (0, 0, H - 0.0675), top_wood, bevel=0.005),
    ]
    parts.append(_join(crown, "TopCrown"))

    # Legs
    for sx in (1, -1):
        for sy in (1, -1):
            parts.append(part(f"Leg_{sx}_{sy}", "cyl", (0.05, 0.05, LEG_H),
                              (sx * (CASE_W / 2 - 0.05), sy * (D / 2 - 0.07), LEG_H / 2),
                              wood, "", taper=1.4, bevel=0.003, segments=16))

    # Doors (Door_L, Door_R)
    for s, name, bone in ((-1, "Door_L", "door_l"), (1, "Door_R", "door_r")):
        dx = s * (DOOR_W / 2 + 0.003)
        parts.append(box(name, (DOOR_W, FRONT_T, DOOR_H), (dx, FRONT_Y, DOOR_Z), wood, bone, bevel=0.005))
        # Door frame moulding / recessed panel detail
        mw, mh, t = DOOR_W - 0.06, DOOR_H - 0.08, 0.015
        frame = [
            box(f"_{name}_mh_{i}", (mw, 0.008, t), (dx, -D / 2 - 0.004, DOOR_Z + i * (mh - t) / 2), top_wood, bone)
            for i in (-1, 1)
        ]
        frame += [
            box(f"_{name}_mv_{i}", (t, 0.008, mh - 2 * t), (dx + i * (mw - t) / 2, -D / 2 - 0.004, DOOR_Z), top_wood, bone)
            for i in (-1, 1)
        ]
        parts.append(_join(frame, f"{name}_Bevel"))

        # Tall brass vertical handle on door
        hx = s * 0.05
        handle = [
            part(f"_{name}_h_mount_{i}", "cyl", (0.02, 0.02, 0.01), (hx, -D / 2 - 0.005, DOOR_Z + i * 0.12), brass, bone, rot=(90, 0, 0))
            for i in (-1, 1)
        ]
        handle.append(part(f"_{name}_h_bar", "cyl", (0.012, 0.012, 0.30), (hx, -D / 2 - 0.015, DOOR_Z), brass, bone, segments=12))
        parts.append(_join(handle, f"Handle_{name}"))

    # 2 Drawers at bottom
    wall, box_w, box_h = 0.015, CASE_W - 2 * PANEL - 0.012, 0.18
    back_of_front = -D / 2 + FRONT_T
    mid_y = back_of_front + BOX_DEPTH / 2

    for i, z in enumerate(DRAWER_Z, 1):
        bone = f"drawer_{i:02d}"
        parts.append(box(f"Drawer_{i:02d}_Front", (CASE_W - 0.006, FRONT_T, DRAWER_H),
                         (0, FRONT_Y, z), wood, bone, bevel=0.006))
        low = z - DRAWER_H / 2 + 0.02
        tray = [box(f"_bottom_{i}", (box_w, BOX_DEPTH, wall), (0, mid_y, low + wall / 2), wood_inner, bone)]
        tray += [box(f"_wall_{i}_{s}", (wall, BOX_DEPTH, box_h),
                     (s * (box_w - wall) / 2, mid_y, low + box_h / 2), wood_inner, bone)
                 for s in (-1, 1)]
        tray.append(box(f"_rear_{i}", (box_w - 2 * wall, wall, box_h),
                        (0, back_of_front + BOX_DEPTH - wall / 2, low + box_h / 2), wood_inner, bone))
        parts.append(_join(tray, f"Drawer_{i:02d}_Inner"))

        # Drop handles for drawers
        def rod(rname, rsize, rloc, rrot, segments=10):
            return part(rname, "cyl", rsize, rloc, brass, bone, rot=rrot, segments=segments)

        pulls = []
        for sx in (-1, 1):
            x, hz, rx, rz = sx * 0.25, z, 0.05, 0.034
            for side in (-1, 1):
                px = x + side * rx
                pulls.append(rod(f"_plate_{i}_{sx}_{side}", (0.03, 0.03, 0.007), (px, -D / 2 - 0.0035, hz), (90, 0, 0), 20))
                pulls.append(rod(f"_pin_{i}_{sx}_{side}", (0.011, 0.011, 0.016), (px, -D / 2 - 0.012, hz), (90, 0, 0)))
            arc = [(x - rx * math.cos(math.pi * n / 10), hz - rz * math.sin(math.pi * n / 10)) for n in range(11)]
            for n, ((x0, z0), (x1, z1)) in enumerate(zip(arc, arc[1:])):
                length = math.hypot(x1 - x0, z1 - z0)
                pulls.append(rod(f"_bail_{i}_{sx}_{n}", (0.009, 0.009, length + 0.004),
                                 ((x0 + x1) / 2, -D / 2 - 0.018, (z0 + z1) / 2),
                                 (0, math.degrees(math.atan2(x1 - x0, z1 - z0)), 0)))
        parts.append(_join(pulls, f"Handle_{i:02d}"))

        # Drawer moulding
        mw, mh, t = CASE_W - 0.07, DRAWER_H - 0.04, 0.012
        frame = [box(f"_mh_{i}_{s}", (mw, 0.008, t), (0, -D / 2 - 0.004, z + s * (mh - t) / 2), top_wood, bone) for s in (-1, 1)]
        frame += [box(f"_mv_{i}_{s}", (t, 0.008, mh - 2 * t), (s * (mw - t) / 2, -D / 2 - 0.004, z), top_wood, bone) for s in (-1, 1)]
        parts.append(_join(frame, f"Drawer_{i:02d}_Bevel"))

    for obj in parts:
        _box_uv(obj)
    return parts
