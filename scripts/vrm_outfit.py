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
g["materials"].append({"name": "K_metal_link", "doubleSided": True, "pbrMetallicRoughness": {
    "baseColorFactor": [0.55, 0.55, 0.6, 1], "roughnessFactor": 0.3, "metallicFactor": 1.0}})
STEEL_ = len(g["materials"]) - 1
triangle((0, neck_y - 0.028, front([body], 0, neck_y - 0.028) + 0.014), 0.036, body)
z_ = front([body], 0, neck_y - 0.008) + 0.016
for dx in (-0.0035, 0.0035):
    strip(STEEL_, [(dx, neck_y + 0.008, z_), (dx, neck_y - 0.019, z_)], [(0, 0, 1)] * 2, [(1, 0, 0)] * 2, 0.0022, skin_from=body)
for y_ in (neck_y + 0.008, neck_y - 0.019):
    strip(STEEL_, [(-0.0045, y_, z_), (0.0045, y_, z_)], [(0, 0, 1)] * 2, [(0, 1, 0)] * 2, 0.0025, skin_from=body)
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

# ---- second pass: volume, trims, hardware, materials ----
def mat_(name, colour, rough, metal=0.0):
    g["materials"].append({"name": name, "doubleSided": True, "pbrMetallicRoughness": {
        "baseColorFactor": [*colour, 1], "roughnessFactor": rough, "metallicFactor": metal}})
    return len(g["materials"]) - 1


RIB = mat_("K_fabric_rib", (0.014, 0.012, 0.016), 0.95)
STEEL = mat_("K_metal", (0.55, 0.55, 0.6), 0.25, 1.0)
CRIMSON = mat_("K_fabric_red", (0.3, 0.004, 0.016), 0.8)


def welded(sf):
    tris = sf["idx"].reshape(-1, 3)
    tris = tris[(tris[:, 0] != tris[:, 1]) & (tris[:, 1] != tris[:, 2])]
    used = np.unique(tris)
    ids = np.zeros(len(sf["pos"]), int)
    ids[used] = np.unique(sf["pos"][used].round(4), axis=0, return_inverse=True)[1].ravel()
    return tris, ids


def piping(sf, mat, r, keep=lambda p: True):
    """A thin tube along the open edges of a garment, so hems and openings get thickness."""
    tris, ids = welded(sf)
    edges = {}
    for t in tris:
        for a_, b_ in ((t[0], t[1]), (t[1], t[2]), (t[2], t[0])):
            edges.setdefault(tuple(sorted((ids[a_], ids[b_]))), []).append((a_, b_))
    for pairs in edges.values():
        if len(pairs) != 1:
            continue
        ends = list(pairs[0])
        p0, p1 = sf["pos"][ends]
        d = p1 - p0
        length = np.linalg.norm(d)
        if length < 1e-5 or not keep((p0 + p1) / 2):
            continue
        d /= length
        u = np.cross(d, (0, 1, 0) if abs(d[1]) < 0.9 else (1, 0, 0))
        u /= np.linalg.norm(u)
        v_ = np.cross(d, u)
        ring = [u * np.cos(t) * r + v_ * np.sin(t) * r for t in np.linspace(0, 2 * np.pi, 6, endpoint=False)]
        verts = np.array([p0 - d * r * 0.5 + o for o in ring] + [p1 + d * r * 0.5 + o for o in ring])
        pick = [ends[0]] * 6 + [ends[1]] * 6
        faces = []
        for c in range(6):
            e = (c + 1) % 6
            faces += [(c, e, 6 + e), (c, 6 + e, 6 + c)]
        emit(mat, verts, faces, sf["j"][pick], sf["w"][pick])


# gentle folds in the jacket: elbows and the lower body of the coat
p = tops["pos"]
used = np.unique(tops["idx"])
axis_y = 1.23
for i in used:
    x, y, z = p[i]
    if abs(x) > 0.19:
        radial = np.array((0, y - axis_y, z))
        amount = 0.006 * np.sin(abs(x) * 95 + np.arctan2(z, y - axis_y) * 2) * np.exp(-((abs(x) - 0.34) / 0.11) ** 2)
    elif y < 1.08:
        radial = np.array((x, 0, z))
        amount = 0.005 * np.sin(np.arctan2(x, z) * 11 + y * 18) * np.clip((1.08 - y) / 0.2, 0, 1)
    else:
        continue
    p[i] += radial / (np.linalg.norm(radial) + 1e-9) * amount
write(tops["prim"]["attributes"]["POSITION"], p)


# ribbed cuffs
jp = p[used]
for side in (-1, 1):
    for x in (0.487, 0.503, 0.519):
        near = jp[np.abs(jp[:, 0] - side * x) < 0.02]
        if not len(near):
            continue
        cy, cz = near[:, 1].mean(), near[:, 2].mean()
        rad = np.percentile(np.hypot(near[:, 1] - cy, near[:, 2] - cz), 70)
        t = np.linspace(0, 2 * np.pi, 28, endpoint=False)
        out = np.stack([np.zeros(28), np.cos(t), np.sin(t)], 1)
        line = np.array((side * x, cy, cz)) + out * rad
        strip(RIB, line, out, np.tile((1, 0, 0), (28, 1)), 0.01, skin_from=tops, closed=True)

# knitted welt at the top of each stocking
for leg in ("leftUpperLeg", "rightUpperLeg"):
    band(RIB, [body], 0.605, 0.018, cx=world(human[leg])[0], limit=0.085, gap=-0.0035)


# buckles and cross stitches on the hanging straps
def bound(x, h, yz_pts):
    pts = np.array(yz_pts)
    i = int(np.clip(round((pts[0, 1] - h) / (pts[0, 1] - pts[-1, 1]) * 4), 0, 4))
    z = np.interp(-h, -pts[:, 1], pts[:, 2])
    chain = new_joints[:5] if x > 0 else new_joints[5:10]
    return z, (np.tile([chain[i], hips, hips, hips], (2, 1)), np.tile([1.0, 0, 0, 0], (2, 1)))


for x, length in ((0.045, 0.42), (-0.115, 0.30)):
    top = np.array((x, waist, front([skirt], x, waist) + 0.014))
    tip = max(front([skirt], x, h) for h in np.linspace(waist - length, waist, 9)) + 0.022
    pts = [top + (np.array((x, waist - length, tip)) - top) * i / 4 for i in range(5)]
    pts[1][2] = max(pts[1][2], front([skirt], x, pts[1][1]) + 0.016)

    def bar(a_, b_, width, mat):
        za, bind = bound(x, (a_[1] + b_[1]) / 2, pts)
        d = np.subtract(b_, a_)
        line = [(a_[0], a_[1], za + 0.006), (b_[0], b_[1], za + 0.006)]
        strip(mat, line, [(0, 0, 1)] * 2, [(-d[1], d[0], 0)] * 2, width, bind=bind)

    for h in (waist - length * 0.18, waist - length + 0.012):
        for dy in (-0.012, 0.012):
            bar((x - 0.017, h + dy), (x + 0.017, h + dy), 0.005, STEEL)
        for dx in (-0.015, 0.015):
            bar((x + dx, h - 0.012), (x + dx, h + 0.012), 0.005, STEEL)
    for h in np.linspace(waist - length * 0.4, waist - length * 0.82, 4):
        bar((x - 0.006, h - 0.007), (x + 0.006, h + 0.007), 0.0028, STEEL)
        bar((x - 0.006, h + 0.007), (x + 0.006, h - 0.007), 0.0028, STEEL)

# hair: individual locks with their own length and volume; drop the stubs of the old ties
rng = np.random.default_rng(7)
for name, sf in surf.items():
    if "HAIR" not in name:
        continue
    tris, ids = welded(sf)
    root = np.arange(ids.max() + 1)

    def find(a_):
        while root[a_] != a_:
            root[a_] = root[root[a_]]
            a_ = root[a_]
        return a_

    for t in ids[tris]:
        a_ = find(t[0])
        root[find(t[1])] = a_
        root[find(t[2])] = a_
    label = np.array([find(ids[t[0]]) for t in tris])
    pos_ = read(sf["prim"]["attributes"]["POSITION"])
    all_tris = sf["idx"].reshape(-1, 3)
    for lab in np.unique(label):
        v_ = np.unique(tris[label == lab])
        q = pos_[v_]
        if np.abs(q[:, 0]).max() > 0.105 and q[:, 1].min() > 1.40 and np.ptp(q[:, 1]) < 0.14:
            all_tris[np.isin(all_tris, v_).any(1)] = 0
            continue
        fall = np.clip((1.36 - q[:, 1]) / 0.3, 0, 1)
        spread, stretch = rng.uniform(-0.05, 0.11), rng.uniform(-0.07, 0.09)
        q[:, 0] *= 1 + spread * fall
        q[:, 2] *= 1 + spread * 0.6 * fall
        q[:, 1] -= np.clip(1.36 - q[:, 1], 0, None) * stretch
        pos_[v_] = q
    write(sf["prim"]["attributes"]["POSITION"], pos_)
    write(sf["prim"]["indices"], all_tris.reshape(-1, 1))

# materials: each surface gets its own response to light; skin and face stay anime
for m in g["materials"]:
    look = next((v for k, v in {"Tops": 0.88, "Bottoms": 0.75, "Shoes": 0.35, "HAIR_0": 0.48}.items()
                 if k in m["name"]), None)
    if look:
        for e in ("VRMC_materials_mtoon", "KHR_materials_unlit"):
            m.get("extensions", {}).pop(e, None)
        m.pop("emissiveFactor", None)
        m.pop("emissiveTexture", None)
        pbr = m.setdefault("pbrMetallicRoughness", {})
        pbr["roughnessFactor"], pbr["metallicFactor"] = look, 0.0
        pbr.pop("metallicRoughnessTexture", None)

# soles become rubber
shoes = part("Shoes")
tris = shoes["idx"].reshape(-1, 3)
sole = shoes["pos"][tris, 1].max(1) < 0.052
if sole.any() and not sole.all():
    rubber = json.loads(json.dumps(g["materials"][shoes["prim"]["material"]]))
    rubber["name"] = "K_rubber"
    rubber["pbrMetallicRoughness"]["roughnessFactor"] = 0.97
    g["materials"].append(rubber)
    mesh = next(m for m in g["meshes"] if shoes["prim"] in m["primitives"])
    mesh["primitives"].append({"attributes": shoes["prim"]["attributes"], "mode": 4,
                               "material": len(g["materials"]) - 1,
                               "indices": add(tris[sole].reshape(-1, 1), 5125, "SCALAR")})
    shoes["prim"]["indices"] = add(tris[~sole].reshape(-1, 1), 5125, "SCALAR")

# face: slightly lowered lids and a firmer brow, baked from the model's own blend shapes
for mesh in g["meshes"]:
    names = mesh.get("extras", {}).get("targetNames") or mesh["primitives"][0].get("extras", {}).get("targetNames")
    if not names:
        continue
    wanted = {i: w for i, nm in enumerate(names) for key, w in
              (("EYE_Angry", 0.3), ("EYE_Close", 0.07), ("BRW_Angry", 0.15)) if nm.endswith(key)}
    done = set()
    for prim in mesh["primitives"]:
        key = prim["attributes"]["POSITION"]
        if key in done or not wanted:
            continue
        done.add(key)
        q = read(key)
        for i, w in wanted.items():
            q += w * read(prim["targets"][i]["POSITION"])
        write(key, q)
    if wanted:
        print("face shapes:", [names[i] for i in wanted])

# ---- art pass: fabric relief, zipper, thinner locks, uneven fringe ----
import io
from PIL import Image, ImageFilter


def noise(size, cells, rng_):
    small = Image.fromarray((rng_.random((cells[1], cells[0])) * 255).astype("u1"))
    return np.array(small.resize((size, size), Image.BICUBIC), float) / 255 - 0.5


def normal_map(height, strength):
    gy, gx = np.gradient(height)
    n_ = np.dstack([-gx * strength, gy * strength, np.ones_like(gx)])
    n_ /= np.linalg.norm(n_, axis=2)[..., None]
    out = io.BytesIO()
    Image.fromarray(((n_ * 0.5 + 0.5) * 255).astype("u1")).save(out, "PNG")
    png = out.getvalue()
    blob.extend(b"\0" * (-len(blob) % 4))
    g["bufferViews"].append({"buffer": 0, "byteOffset": len(blob), "byteLength": len(png)})
    blob.extend(png)
    g["images"].append({"bufferView": len(g["bufferViews"]) - 1, "mimeType": "image/png"})
    g["textures"].append({"source": len(g["images"]) - 1})
    return {"index": len(g["textures"]) - 1}


r2 = np.random.default_rng(11)
size = 1024
yy, xx = np.mgrid[0:size, 0:size]
weave = np.sin(xx * 1.6) * np.sin(yy * 1.6) * 0.18
wrinkles = noise(size, (22, 9), r2) * 7 + noise(size, (60, 34), r2) * 2.2
def grooves(image_index):
    view = g["bufferViews"][g["images"][image_index]["bufferView"]]
    png = bytes(blob[view["byteOffset"]:view["byteOffset"] + view["byteLength"]])
    alpha = Image.open(io.BytesIO(png)).convert("RGBA").getchannel("A").resize((size, size))
    cut = alpha.point(lambda v: 255 if v > 128 else 0)
    near = cut.filter(ImageFilter.MinFilter(13))
    line = np.array(near, float) - np.array(near.filter(ImageFilter.MinFilter(5)), float)
    return -np.array(Image.fromarray(line.clip(0, 255).astype("u1")).filter(ImageFilter.GaussianBlur(1.2)), float) / 40


cloth_image = g["textures"][g["materials"][tops["prim"]["material"]]["pbrMetallicRoughness"]["baseColorTexture"]["index"]]
relief = {"Tops": normal_map(wrinkles + weave * 1.4 + grooves(cloth_image["source"]), 0.9),
          "Bottoms": normal_map(noise(size, (70, 8), r2) * 3 + weave, 0.9),
          "Shoes": normal_map(noise(size, (260, 260), r2) * 0.45 + noise(size, (40, 40), r2) * 0.8, 1.0)}
for m in g["materials"]:
    for key, tex in relief.items():
        if key in m["name"] or (key == "Shoes" and m["name"] == "K_rubber"):
            m["normalTexture"] = dict(tex)
    if "HAIR_0" in m["name"]:
        m["pbrMetallicRoughness"]["roughnessFactor"] = 0.68
        m.setdefault("extensions", {})["KHR_materials_specular"] = {"specularFactor": 0.35}
        g.setdefault("extensionsUsed", []).append("KHR_materials_specular")
g["extensionsUsed"] = sorted(set(g["extensionsUsed"]))

# hair: extra thin locks floating over the back, and an uneven fringe
added = 0
for name, sf in list(surf.items()):
    if "HAIR" not in name:
        continue
    prim = sf["prim"]
    att = {k: read(v) for k, v in prim["attributes"].items()}
    all_tris = read(prim["indices"]).reshape(-1, 3).astype(int)
    ribbon = "HAIR_06" in name
    stubs = ribbon | (np.abs(att["POSITION"][all_tris][..., 0]).min(1) > 0.09) & (att["POSITION"][all_tris][..., 1].min(1) > 1.455)
    all_tris[stubs] = 0
    sf2 = {"idx": all_tris.ravel(), "pos": att["POSITION"]}
    tris, ids = welded(sf2)
    root = np.arange(ids.max() + 1)

    def top_of(a_):
        while root[a_] != a_:
            root[a_] = root[root[a_]]
            a_ = root[a_]
        return a_

    for t in ids[tris]:
        a_ = top_of(t[0])
        root[top_of(t[1])] = a_
        root[top_of(t[2])] = a_
    label = np.array([top_of(ids[t[0]]) for t in tris])
    extra = {k: [] for k in att}
    new_tris, base_count = [], len(att["POSITION"])
    pos_ = att["POSITION"].copy()
    for lab in np.unique(label):
        mine = tris[label == lab]
        v_ = np.unique(mine)
        q = pos_[v_].copy()
        if np.abs(q[:, 0]).max() > 0.13 and q[:, 1].min() > 1.2 and q[:, 1].max() > 1.46 and q[:, 2].max() < 0:
            all_tris[np.isin(all_tris, v_).any(1)] = 0  # leftover of the old tie
            continue
        if q[:, 1].min() < 1.2 and q[:, 2].mean() < 0:  # pointed tips on the long locks
            low = q[:, 1].min()
            t_ = np.clip((low + 0.16 - q[:, 1]) / 0.16, 0, 1)
            height = np.linspace(low, q[:, 1].max(), 10)
            which = np.abs(q[:, 1][:, None] - height[None]).argmin(1)
            got = [i for i in range(10) if (which == i).any()]
            for axis in (0, 2):
                mid_ = np.interp(q[:, 1], height[got], [q[which == i, axis].mean() for i in got])
                q[:, axis] = mid_ + (q[:, axis] - mid_) * (1 - 0.6 * t_)
            pos_[v_] = q
        if q[:, 1].min() > 1.36 and q[:, 2].mean() > 0.04:  # fringe
            fall = np.clip((q[:, 1].max() - q[:, 1]) / (np.ptp(q[:, 1]) + 1e-6), 0, 1)
            q[:, 1] += r2.uniform(-0.016, 0.009) * fall ** 2
            q[:, 0] += r2.uniform(-0.006, 0.006) * fall ** 2
            pos_[v_] = q
        elif q[:, 1].min() < 1.2 and q[:, 2].mean() < 0 and r2.random() < 0.7:  # long back locks
            # narrow each lock around a smooth centre line (interpolated, so no steps)
            levels = np.linspace(q[:, 1].min(), q[:, 1].max(), 8)
            band_of = np.abs(q[:, 1][:, None] - levels[None]).argmin(1)
            have = [b_ for b_ in range(8) if (band_of == b_).any()]
            thin = q.copy()
            for axis in (0, 2):
                centre = np.interp(q[:, 1], levels[have], [q[band_of == b_, axis].mean() for b_ in have])
                thin[:, axis] = centre + (q[:, axis] - centre) * 0.35
            fall = np.clip((1.36 - thin[:, 1]) / 0.3, 0, 1)
            thin[:, 0] += r2.uniform(-0.028, 0.028) * fall
            thin[:, 2] -= r2.uniform(0.008, 0.022) * fall
            thin[:, 1] += np.clip(1.36 - thin[:, 1], 0, None) * r2.uniform(-0.04, 0.16)
            remap = {old_: base_count + i for i, old_ in enumerate(v_)}
            base_count += len(v_)
            for k in att:
                extra[k].append(thin if k == "POSITION" else att[k][v_])
            new_tris += [[remap[i] for i in t] for t in mine]
            added += 1
    merged = {k: np.concatenate([pos_ if k == "POSITION" else att[k]] + extra[k]) for k in att}
    for k, values in merged.items():
        a_ = g["accessors"][prim["attributes"][k]]
        ctype, kind = a_["componentType"], a_["type"]
        prim["attributes"][k] = add(values, ctype, kind, k == "POSITION")
        if "normalized" in a_:
            g["accessors"][-1]["normalized"] = a_["normalized"]
    full = np.concatenate([all_tris, np.array(new_tris, int).reshape(-1, 3)])
    prim["indices"] = add(full.reshape(-1, 1), 5125, "SCALAR")
print("extra locks:", added)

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
