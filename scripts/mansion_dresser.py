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
import numpy as np

# Metres. Front of the dresser faces -Y.
H, W, D = 1.20, 0.90, 0.50
PANEL = 0.025          # carcass panel thickness
LEG_H = 0.10
OVERHANG = 0.02        # the top sticks out past the carcass
CASE_W = W - 2 * OVERHANG
FRONT_T = 0.03         # drawer front thickness
DRAWER_H, GAP = 0.198, 0.012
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


def _wood_texture(mat, hex_color, seed):
    """Procedural wood grain, packed into the GLB."""
    size = 1024
    rng = np.random.default_rng(seed)
    t = np.linspace(0, 1, size, endpoint=False)
    u, v = np.meshgrid(t, t)

    def streaks(cells, coord):
        """Seamless 1D value noise across the grain."""
        values = rng.random(cells)
        x = (coord % 1.0) * cells
        i = x.astype(int) % cells
        f = x - np.floor(x)
        f = f * f * (3 - 2 * f)
        return values[i] * (1 - f) + values[(i + 1) % cells] * f - 0.5

    # almost straight grain: a very gentle drift along the board
    drift = v + 0.006 * np.sin(2 * np.pi * (u + rng.random())) + 0.003 * np.sin(4 * np.pi * (u + rng.random()))
    pores = np.repeat(rng.random((size, size // 32)), 32, axis=1) - 0.5
    shade = 1.0 + 0.30 * streaks(12, drift) + 0.22 * streaks(48, drift) + 0.14 * streaks(160, drift) + 0.08 * pores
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
    """Box-project UVs in metres so the grain runs horizontally with a constant scale."""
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
    """Hollow carcass on four turned legs with five overlay drawers."""
    wood = material("Wood", "#5D4037", 0.85)
    wood_inner = material("WoodInner", "#4A321F", 0.9)
    brass = material("Brass", "#8F6F36", 0.38)    # aged brass
    top = material("TopWood", "#3E2723", 0.75)

    _wood_texture(wood, "#5E3822", 1)
    _wood_texture(wood_inner, "#7A5636", 2)
    _wood_texture(top, "#44261A", 3)
    brass.node_tree.nodes["Principled BSDF"].inputs["Metallic"].default_value = 1.0

    def box(name, size, loc, mat, bone="", bevel=0.003):
        return part(name, "cube", size, loc, mat, bone, bevel=bevel)

    case_top = 1.18
    case_h = case_top - LEG_H
    case_z = LEG_H + case_h / 2
    case_d = D - FRONT_T              # carcass starts behind the drawer fronts
    case_y = FRONT_T / 2

    body = [box(f"_side_{s}", (PANEL, case_d, case_h), (s * (CASE_W - PANEL) / 2, case_y, case_z), wood)
            for s in (-1, 1)]
    body.append(box("_case_top", (CASE_W - 2 * PANEL, case_d, PANEL), (0, case_y, case_top - PANEL / 2), wood))
    # rails between the drawers and a skirt, set back behind the drawer fronts
    rail_y = -D / 2 + FRONT_T + 0.01
    body.append(box("_skirt", (CASE_W - 2 * PANEL, 0.02, 0.03), (0, rail_y, LEG_H + 0.015), wood))
    body.append(box("_rail_top", (CASE_W - 2 * PANEL, 0.02, 0.03), (0, rail_y, case_top - 0.015), wood))
    parts = [_join(body, "MainBody")]
    parts.append(box("BackWall", (CASE_W - 2 * PANEL, PANEL, case_h),
                     (0, D / 2 - PANEL / 2, case_z), wood_inner))
    parts.append(box("BottomShelf", (CASE_W - 2 * PANEL, case_d - PANEL, PANEL),
                     (0, case_y - PANEL / 2, LEG_H + PANEL / 2), wood_inner))

    rim = 0.05
    parts.append(box("TopInner", (W - 2 * rim, D - 2 * rim, 0.015), (0, 0, case_top + 0.0075), top))
    for name, y in (("TopFrontBorder", -D / 2 + rim / 2), ("TopBackBorder", D / 2 - rim / 2)):
        parts.append(box(name, (W, rim, H - case_top), (0, y, (H + case_top) / 2), top))
    for name, x in (("TopLeftBorder", -W / 2 + rim / 2), ("TopRightBorder", W / 2 - rim / 2)):
        parts.append(box(name, (rim, D - 2 * rim, H - case_top), (x, 0, (H + case_top) / 2), top))

    for sx in (1, -1):
        for sy in (1, -1):
            parts.append(part(f"Leg_{sx}_{sy}", "cyl", (0.045, 0.045, LEG_H),
                              (sx * (CASE_W / 2 - 0.045), sy * (D / 2 - 0.07), LEG_H / 2),
                              wood, "", taper=1.5, bevel=0.003, segments=16))

    wall, box_w, box_h = 0.012, CASE_W - 2 * PANEL - 0.012, 0.12
    back_of_front = -D / 2 + FRONT_T
    mid_y = back_of_front + BOX_DEPTH / 2
    for i, z in enumerate(DRAWER_Z, 1):
        bone = f"drawer_{i:02d}"
        parts.append(box(f"Drawer_{i:02d}_Front", (CASE_W - 0.006, FRONT_T, DRAWER_H),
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
        # classic drop handle: two round backplates and a curved bail hanging from them
        def rod(name, size, loc, rot, segments=10):
            return part(name, "cyl", size, loc, brass, bone, rot=rot, segments=segments)

        pulls = []
        for sx in (-1, 1):
            x, hz, rx, rz = sx * 0.22, z + 0.012, 0.05, 0.034
            for side in (-1, 1):
                px = x + side * rx
                pulls.append(rod(f"_plate_{i}_{sx}_{side}", (0.03, 0.03, 0.007),
                                 (px, -D / 2 - 0.0035, hz), (90, 0, 0), 20))
                pulls.append(rod(f"_pin_{i}_{sx}_{side}", (0.011, 0.011, 0.016),
                                 (px, -D / 2 - 0.012, hz), (90, 0, 0)))
            arc = [(x - rx * math.cos(math.pi * n / 10), hz - rz * math.sin(math.pi * n / 10)) for n in range(11)]
            for n, ((x0, z0), (x1, z1)) in enumerate(zip(arc, arc[1:])):
                length = math.hypot(x1 - x0, z1 - z0)
                pulls.append(rod(f"_bail_{i}_{sx}_{n}", (0.009, 0.009, length + 0.004),
                                 ((x0 + x1) / 2, -D / 2 - 0.018, (z0 + z1) / 2),
                                 (0, math.degrees(math.atan2(x1 - x0, z1 - z0)), 0)))
        parts.append(_join(pulls, f"Handle_{i:02d}"))
        mw, mh, t = CASE_W - 0.07, DRAWER_H - 0.05, 0.012
        frame = [box(f"_mh_{i}_{s}", (mw, 0.008, t), (0, -D / 2 - 0.004, z + s * (mh - t) / 2), top, bone, bevel=0.0)
                 for s in (-1, 1)]
        frame += [box(f"_mv_{i}_{s}", (t, 0.008, mh - 2 * t), (s * (mw - t) / 2, -D / 2 - 0.004, z), top, bone, bevel=0.0)
                  for s in (-1, 1)]
        parts.append(_join(frame, f"Drawer_{i:02d}_Bevel"))
    for obj in parts:
        _box_uv(obj)
    return parts
