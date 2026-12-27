"""'mansion_wardrobe' generator: American 90s wardrobe (guarda-roupa).
Follows mansion-asset-forge specification:
- Realism: Dark wood, brass hardware, beveled edges.
- Interactive parts: Two doors (Door_L, Door_R) and two drawers (Drawer_01, Drawer_02).
- Dimensions: 2.1m height, 1.2m width, 0.6m depth.
- Optimized for mobile (Godot 4), < 12k triangles.
"""
import math
import bmesh
import bpy
import numpy as np

# Metres. Front faces -Y.
H, W, D = 2.10, 1.20, 0.60
PANEL = 0.03
LEG_H = 0.10
DOOR_W = (W - 2 * PANEL) / 2
DOOR_H = 1.40
DRAWER_H = 0.25
DRAWER_W = W - 2 * PANEL

def bones():
    """Bones for doors (rotation) and drawers (translation)."""
    return [
        ("root", (0, 0, 0), (0, 0, 0.10), None),
        ("door_l", (-W/2 + PANEL, -D/2, 1.8), (-W/2 + PANEL, -D/2, 1.9), "root"),
        ("door_r", (W/2 - PANEL, -D/2, 1.8), (W/2 - PANEL, -D/2, 1.9), "root"),
        ("drawer_01", (0, -D/2 + PANEL, 0.35), (0, -D/2 - 0.3, 0.35), "root"),
        ("drawer_02", (0, -D/2 + PANEL, 0.10), (0, -D/2 - 0.3, 0.10), "root"),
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
    drift = v + 0.006 * np.sin(2 * np.pi * (u + rng.random()))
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
    wood = material("Wood", "#4E342E", 0.8)
    wood_inner = material("WoodInner", "#3E2723", 0.9)
    brass = material("Brass", "#BCAAA4", 0.4)
    brass.node_tree.nodes["Principled BSDF"].inputs["Metallic"].default_value = 1.0

    _wood_texture(wood, "#4E342E", 10)
    _wood_texture(wood_inner, "#3E2723", 11)

    def box(name, size, loc, mat, bone="", bevel=0.005):
        return part(name, "cube", size, loc, mat, bone, bevel=bevel)

    parts = []
    # Main Carcass
    parts.append(box("MainBody", (W, D, H), (0, 0, H/2), wood))
    # Interior hollow (just a visual representation)
    parts.append(box("Interior", (W-2*PANEL, D-PANEL, H-2*PANEL), (0, PANEL/2, H/2), wood_inner))

    # Doors
    parts.append(box("Door_L", (DOOR_W, PANEL, DOOR_H), (-DOOR_W/2, -D/2 + PANEL/2, H - DOOR_H/2 - PANEL), wood, "door_l"))
    parts.append(box("Door_R", (DOOR_W, PANEL, DOOR_H), (DOOR_W/2, -D/2 + PANEL/2, H - DOOR_H/2 - PANEL), wood, "door_r"))

    # Drawers
    for i in range(1, 3):
        z = 0.1 + (i-1) * 0.3 + 0.125
        bone = f"drawer_{i:02d}"
        parts.append(box(f"Drawer_{i:02d}_Front", (W - 0.02, PANEL, 0.25), (0, -D/2 + PANEL/2, z), wood, bone))
        parts.append(box(f"Drawer_{i:02d}_Inner", (W - 0.1, D - 0.1, 0.2), (0, 0, z), wood_inner, bone))

    # Hardware
    parts.append(box("Handle_L", (0.02, 0.04, 0.15), (-0.1, -D/2 - 0.01, H - DOOR_H/2), brass, "door_l"))
    parts.append(box("Handle_R", (0.02, 0.04, 0.15), (0.1, -D/2 - 0.01, H - DOOR_H/2), brass, "door_r"))

    for obj in parts:
        _box_uv(obj)
    return parts
