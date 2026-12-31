"""Reshape the repainted VRM: straight hair, off-shoulder jacket, straps, collar, hanging ribbons
with spring bones, and PBR materials for clothes and hair. Edits the GLB in place."""
import json
import struct
import sys

import numpy as np

path = sys.argv[1]
data = open(path, "rb").read()
n = struct.unpack("<I", data[12:16])[0]
g = json.loads(data[20:20 + n])
blob = bytearray(data[28 + n:28 + n + g["buffers"][0]["byteLength"]])
DTYPE = {5121: "u1", 5123: "<u2", 5125: "<u4", 5126: "<f4"}
COLS = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}


def view_of(i):
    a = g["accessors"][i]
    v = g["bufferViews"][a["bufferView"]]
    d = np.dtype(DTYPE[a["componentType"]])
    cols = COLS[a["type"]]
    start = v.get("byteOffset", 0) + a.get("byteOffset", 0)
    stride = v.get("byteStride") or cols * d.itemsize
    rows = start + np.arange(a["count"])[:, None] * stride + np.arange(cols * d.itemsize)
    return rows, d, cols


def read(i):
    rows, d, cols = view_of(i)
    return np.frombuffer(np.frombuffer(bytes(blob), "u1")[rows].tobytes(), d).reshape(-1, cols).copy()


def write(i, values):
    rows, d, _ = view_of(i)
    raw = np.frombuffer(np.ascontiguousarray(values, d).tobytes(), "u1").reshape(rows.shape)
    buf = np.frombuffer(blob, "u1")
    buf[rows] = raw
    del buf
    a = g["accessors"][i]
    if "min" in a:
        a["min"], a["max"] = values.min(0).tolist(), values.max(0).tolist()


def add(values, ctype, kind, bounds=False):
    values = np.ascontiguousarray(values, DTYPE[ctype])
    blob.extend(b"\0" * (-len(blob) % 4))
    g["bufferViews"].append({"buffer": 0, "byteOffset": len(blob), "byteLength": values.nbytes})
    blob.extend(values.tobytes())
    acc = {"bufferView": len(g["bufferViews"]) - 1, "componentType": ctype, "count": len(values), "type": kind}
    if bounds:
        acc["min"], acc["max"] = values.min(0).tolist(), values.max(0).tolist()
    g["accessors"].append(acc)
    return len(g["accessors"]) - 1


nodes = g["nodes"]
parent = {c: i for i, nd in enumerate(nodes) for c in nd.get("children", [])}


def world(i):
    p = np.zeros(3)
    while i is not None:
        p += nodes[i].get("translation", [0, 0, 0])
        i = parent.get(i)
    return p


human = {k: v["node"] for k, v in g["extensions"]["VRMC_vrm"]["humanoid"]["humanBones"].items()}

# ---- skinned surfaces, joints expressed as node indices ----
surf = {}
skin_of = {}
for nd in nodes:
    if "mesh" not in nd:
        continue
    for prim in g["meshes"][nd["mesh"]]["primitives"]:
        name = g["materials"][prim["material"]]["name"]
        att = prim["attributes"]
        idx = read(prim["indices"]).ravel().astype(int)
        joints = np.array(g["skins"][nd["skin"]]["joints"])[read(att["JOINTS_0"]).astype(int)]
        surf[name] = {"prim": prim, "idx": idx, "pos": read(att["POSITION"]), "j": joints,
                      "w": read(att["WEIGHTS_0"])}
        skin_of[name] = nd["skin"]


def part(key):
    return next(v for k, v in surf.items() if key in k)


body, tops, skirt = part("Body_00_SKIN"), part("Tops"), part("Bottoms")


def nearest(source, points):
    used = np.unique(source["idx"])
    p = source["pos"][used]
    pick = np.array([used[((p - q) ** 2).sum(1).argmin()] for q in points])
    return source["j"][pick], source["w"][pick]


# ---- materials ----
def material(name, colour, rough, metal=0.0):
    g["materials"].append({"name": name, "doubleSided": True, "pbrMetallicRoughness": {
        "baseColorFactor": [*colour, 1], "roughnessFactor": rough, "metallicFactor": metal}})
    return len(g["materials"]) - 1


LEATHER = material("K_leather", (0.008, 0.007, 0.009), 0.32)
RED = material("K_red", (0.42, 0.004, 0.018), 0.38)
METAL = material("K_metal", (0.5, 0.5, 0.54), 0.28, 1.0)
# ---- twin tails off: the two high side chains and everything skinned to them ----
# the tail bones are whichever ones hold the hair that sticks out high at the sides
from collections import Counter
votes = Counter()
for name, sf in surf.items():
    if "HAIR" in name:
        used = np.unique(sf["idx"])
        p = sf["pos"][used]
        out = used[(np.abs(p[:, 0]) > 0.14) & (p[:, 1] > 1.30)]
        votes.update(sf["j"][out, sf["w"][out].argmax(1)].tolist())
drop = {j for j, c in votes.items() if c >= 8 and str(nodes[j].get("name")).startswith("J_Sec_Hair")}
# the short stubs where the tails were tied
drop |= {i for i, nd in enumerate(nodes) if nd.get("name") in ("J_Sec_Hair1_07", "J_Sec_Hair1_08")}
for x in list(drop):
    stack = [x]
    while stack:
        y = stack.pop()
        drop.add(y)
        stack += nodes[y].get("children", [])
print(sorted((nodes[j]["name"], votes.get(j, 0)) for j in drop))
for name, s in surf.items():
    if "HAIR" not in name:
        continue
    tris = s["idx"].reshape(-1, 3)
    on_tail = (np.isin(s["j"], list(drop)) * s["w"]).sum(1)
    tris[on_tail[tris].max(1) > 0.3] = tris[on_tail[tris].max(1) > 0.3][:, :1]
    write(s["prim"]["indices"], tris.reshape(-1, 1))
print("tail bones:", len(drop))

# ---- new pieces ----
pieces = {}


def emit(mat, verts, faces, joints, weights):
    """Flat-shaded triangles; joints are node indices."""
    bag = pieces.setdefault(mat, [[], [], [], []])
    for f in faces:
        p = verts[list(f)]
        nor = np.cross(p[1] - p[0], p[2] - p[0])
        nor /= np.linalg.norm(nor) + 1e-12
        bag[0].extend(p)
        bag[1].extend([nor] * 3)
        bag[2].extend(joints[list(f)])
        bag[3].extend(weights[list(f)])


def strip(mat, line, out, side, width, skin_from=None, bind=None, closed=False):
    """A thick ribbon along `line`; `out` is the outward direction and `side` the width direction."""
    line, out, side = (np.asarray(v, float) for v in (line, out, side))
    side = side / np.linalg.norm(side, axis=1)[:, None] * width / 2
    lift = out / np.linalg.norm(out, axis=1)[:, None] * 0.004
    corners = np.stack([line - side + lift, line + side + lift, line + side, line - side], 1)
    verts = corners.reshape(-1, 3)
    if bind is None:
        j, w = nearest(skin_from, line)
    else:
        j, w = bind
    j, w = np.repeat(j, 4, 0), np.repeat(w, 4, 0)
    faces = []
    for k in range(len(line) if closed else len(line) - 1):
        a, b = 4 * k, 4 * ((k + 1) % len(line))
        for c in range(4):
            d = (c + 1) % 4
            faces += [(a + c, a + d, b + d), (a + c, b + d, b + c)]
    emit(mat, verts, faces, j, w)


def box(mat, c, size, source):
    c = np.array(c, float)
    v = c + np.array([[x, y, z] for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)]) * np.array(size) / 2
    quads = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    faces = [t for q in quads for t in ((q[0], q[1], q[2]), (q[0], q[2], q[3]))]
    j, w = nearest(source, [c])
    emit(mat, v, faces, np.repeat(j, 8, 0), np.repeat(w, 8, 0))


def radius(sources, y, cx, angle, limit):
    """Outermost distance from the vertical axis at (cx, 0) near height y."""
    p = np.concatenate([s["pos"][np.unique(s["idx"])] for s in sources])
    d = p - (cx, y, 0)
    r = np.hypot(d[:, 0], d[:, 2])
    diff = np.angle(np.exp(1j * (np.arctan2(d[:, 0], d[:, 2]) - angle)))
    near = (np.abs(d[:, 1]) < 0.02) & (r < limit) & (np.abs(diff) < 0.25)
    return r[near].max() if near.any() else np.nan


def band(mat, sources, y, width, cx=0.0, limit=0.2, gap=0.005, tilt=0.0):
    angles = np.linspace(-np.pi, np.pi, 48, endpoint=False)
    ys = y + tilt * np.sin(angles)
    r = np.array([radius(sources, h, cx, a, limit) for a, h in zip(angles, ys)])
    r[np.isnan(r)] = np.nanmedian(r)
    r = np.maximum(r, (np.roll(r, 1) + np.roll(r, -1)) / 2) + gap
    out = np.stack([np.sin(angles), np.zeros(48), np.cos(angles)], 1)
    line = np.stack([cx + r * out[:, 0], ys, r * out[:, 2]], 1)
    strip(mat, line, out, np.tile((0, 1, 0), (48, 1)), width, skin_from=sources[0], closed=True)
    return line[24]  # front point


def front(sources, x, y):
    p = np.concatenate([s["pos"][np.unique(s["idx"])] for s in sources])
    near = (np.abs(p[:, 0] - x) < 0.016) & (np.abs(p[:, 1] - y) < 0.016)
    return p[near, 2].max() if near.any() else 0.07


def chest_strap(mat, a, b, width):
    t = np.linspace(0, 1, 16)[:, None]
    line = np.array(a) * (1 - t) + np.array(b) * t
    z = np.array([front([body], x, y) for x, y in line]) + 0.007
    pts = np.column_stack([line, z])
    d = np.array(b) - np.array(a)
    side = np.tile((-d[1], d[0], 0), (16, 1))
    strip(mat, pts, np.tile((0, 0, 1), (16, 1)), side, width, skin_from=body)


def triangle(c, s, source):
    cx, cy, cz = c
    pts = np.array([(cx - s / 2, cy + s * 0.3, cz), (cx + s / 2, cy + s * 0.3, cz), (cx, cy - s * 0.57, cz)])
    for k in range(3):
        a, b = pts[k], pts[(k + 1) % 3]
        d = b - a
        strip(RED, [a, b], [(0, 0, 1)] * 2, [(-d[1], d[0], 0)] * 2, s * 0.17, skin_from=source)


neck_y = world(human["neck"])[1]
triangle((0, neck_y - 0.028, front([body], 0, neck_y - 0.028) + 0.014), 0.036, body)
waist = 0.975
triangle((-0.07, waist - 0.035, front([skirt], -0.07, waist - 0.035) + 0.012), 0.038, skirt)

# ---- hanging ribbons with their own spring bones ----
spring = g["extensions"]["VRMC_springBone"]
groups = sorted({c for s in spring["springs"] if "Skirt" in str(s.get("name")) for c in s.get("colliderGroups", [])})
hips = human["hips"]
new_joints = []
for k, (x, length, mat, width) in enumerate(((0.045, 0.42, RED, 0.022), (-0.115, 0.30, RED, 0.014))):
    top = np.array((x, waist, front([skirt], x, waist) + 0.014))
    tip_z = max(front([skirt], x, h) for h in np.linspace(waist - length, waist, 9)) + 0.022
    chain, prev = [], hips
    points = [top + (np.array((x, waist - length, tip_z)) - top) * i / 4 for i in range(5)]
    points[1][2] = max(points[1][2], front([skirt], x, points[1][1]) + 0.016)
    for i, pt in enumerate(points):
        nodes.append({"name": f"K_ribbon{k}_{i}", "translation": (pt - world(prev)).tolist()})
        me = len(nodes) - 1
        nodes[prev].setdefault("children", []).append(me)
        parent[me] = prev
        chain.append(me)
        prev = me
    new_joints += chain
    for i in range(4):
        j = np.array([[chain[i], hips, hips, hips], [chain[i + 1], hips, hips, hips]])
        w = np.array([[1, 0, 0, 0], [1, 0, 0, 0]], float)
        strip(mat, points[i:i + 2], [(0, 0, 1)] * 2, [(1, 0, 0)] * 2, width, bind=(j, w))
    spring["springs"].append({"name": f"Ribbon{k}", "colliderGroups": groups, "joints": [
        {"node": c, "hitRadius": 0.015, "stiffness": 0.8, "gravityPower": 0.15, "gravityDir": [0, -1, 0],
         "dragForce": 0.5} for c in chain]})

# ---- one extra skin and mesh for everything new ----
base = g["skins"][skin_of[next(k for k in surf if "Body_00_SKIN" in k)]]
joints = list(base["joints"])
ibm = list(read(base["inverseBindMatrices"]))
for node in sorted({int(j) for bag in pieces.values() for j in np.ravel(bag[2])} | set(new_joints)):
    if node not in joints:
        m = np.eye(4)
        m[:3, 3] = -world(node)
        joints.append(node)
        ibm.append(m.T.ravel())
g["skins"].append({"joints": joints, "inverseBindMatrices": add(ibm, 5126, "MAT4")})
lookup = {node: i for i, node in enumerate(joints)}
prims = []
for mat, (v, nor, j, w) in pieces.items():
    j = np.vectorize(lookup.get)(np.array(j))
    w = np.array(w, float)
    j[w == 0] = 0
    prims.append({"material": mat, "mode": 4, "indices": add(np.arange(len(v))[:, None], 5125, "SCALAR"),
                  "attributes": {"POSITION": add(v, 5126, "VEC3", True), "NORMAL": add(nor, 5126, "VEC3"),
                                 "JOINTS_0": add(j, 5123, "VEC4"), "WEIGHTS_0": add(w, 5126, "VEC4")}})
g["meshes"].append({"name": "K_outfit", "primitives": prims})
nodes.append({"name": "K_outfit", "mesh": len(g["meshes"]) - 1, "skin": len(g["skins"]) - 1})
g["scenes"][g.get("scene", 0)]["nodes"].append(len(nodes) - 1)

g["buffers"][0]["byteLength"] = len(blob)
blob.extend(b"\0" * (-len(blob) % 4))
text = json.dumps(g, ensure_ascii=False, separators=(",", ":")).encode()
text += b" " * (-len(text) % 4)
with open(path, "wb") as f:
    f.write(struct.pack("<4sII", b"glTF", 2, 28 + len(text) + len(blob)))
    f.write(struct.pack("<I4s", len(text), b"JSON") + text)
    f.write(struct.pack("<I4s", len(blob), b"BIN\0") + blob)
print("outfit saved; triangles added:", sum(len(v[0]) // 3 for v in pieces.values()))
