"""Re-proportion the VRM in its rest pose: longer legs, 160 cm. Bones, meshes, morphs and
spring colliders move together, so skinning and physics keep working."""
import json
import struct
import sys

import numpy as np

HEIGHT, LEGS, HEAD = 1.60, 1.07, 0.99

path = sys.argv[1]
data = open(path, "rb").read()
n = struct.unpack("<I", data[12:16])[0]
g = json.loads(data[20:20 + n])
blob = np.frombuffer(bytearray(data[28 + n:28 + n + g["buffers"][0]["byteLength"]]), "u1").copy()
DTYPE = {5121: "u1", 5123: "<u2", 5125: "<u4", 5126: "<f4"}
COLS = {"SCALAR": 1, "VEC3": 3, "VEC4": 4, "MAT4": 16}


def rows(i):
    a = g["accessors"][i]
    v = g["bufferViews"][a["bufferView"]]
    d = np.dtype(DTYPE[a["componentType"]])
    cols = COLS[a["type"]]
    stride = v.get("byteStride") or cols * d.itemsize
    start = v.get("byteOffset", 0) + a.get("byteOffset", 0)
    return start + np.arange(a["count"])[:, None] * stride + np.arange(cols * d.itemsize), d, cols


def read(i):
    r, d, cols = rows(i)
    return np.frombuffer(blob[r].tobytes(), d).reshape(-1, cols).copy()


def write(i, values):
    r, d, _ = rows(i)
    blob[r] = np.frombuffer(np.ascontiguousarray(values, d).tobytes(), "u1").reshape(r.shape)
    a = g["accessors"][i]
    if "min" in a:
        a["min"], a["max"] = values.min(0).tolist(), values.max(0).tolist()


nodes = g["nodes"]
parent = {c: i for i, nd in enumerate(nodes) for c in nd.get("children", [])}


def local(nd):
    x, y, z, w = nd.get("rotation", [0, 0, 0, 1])
    m = np.eye(4)
    m[:3, :3] = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                          [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                          [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]]
                         ) * nd.get("scale", [1, 1, 1])
    m[:3, 3] = nd.get("translation", [0, 0, 0])
    return m


order = []
stack = [i for i in range(len(nodes)) if i not in parent]
while stack:
    i = stack.pop()
    order.append(i)
    stack += nodes[i].get("children", [])
world = {}
for i in order:
    world[i] = world[parent[i]] @ local(nodes[i]) if i in parent else local(nodes[i])
old = np.array([world[i][:3, 3] for i in range(len(nodes))])

human = {k: v["node"] for k, v in g["extensions"]["VRMC_vrm"]["humanoid"]["humanBones"].items()}
scale = np.ones((len(nodes), 3))
legs = {human[f"{s}{p}Leg"] for s in ("left", "right") for p in ("Upper", "Lower")}
for i in order:
    if i == human["head"] or (i in parent and (scale[parent[i]] == HEAD).all()):
        scale[i] = HEAD
    elif i in legs:
        scale[i, 1] = LEGS

new = old.copy()
for i in order:
    if i in parent:
        p = parent[i]
        new[i] = new[p] + scale[p] * (old[i] - old[p])

# surfaces: every vertex follows its bones
done = {}
for nd in [x for x in nodes if "mesh" in x]:
    joints = np.array(g["skins"][nd["skin"]]["joints"])
    for prim in g["meshes"][nd["mesh"]]["primitives"]:
        att = prim["attributes"]
        key = att["POSITION"]
        if key not in done:
            pos = read(key)
            j = joints[read(att["JOINTS_0"]).astype(int)]
            w = read(att["WEIGHTS_0"]).astype(float)
            w /= w.sum(1, keepdims=True)
            moved = sum(w[:, [k]] * (new[j[:, k]] + scale[j[:, k]] * (pos - old[j[:, k]])) for k in range(4))
            done[key] = (moved, sum(w[:, [k]] * scale[j[:, k]] for k in range(4)))

top = max(v[0][:, 1].max() for v in done.values())
floor = min(v[0][:, 1].min() for v in done.values())
# height of the skull, not of the tallest ornament
skin = next(p for m in g["meshes"] for p in m["primitives"] if "Body_00_SKIN" in g["materials"][p["material"]]["name"])
skull = done[skin["attributes"]["POSITION"]][0][read(skin["indices"]).ravel().astype(int), 1].max()
k = HEIGHT / (skull - floor)
shift = np.array([0, -floor, 0])

for key, (moved, _) in done.items():
    write(key, ((moved + shift) * k).astype("<f4"))
morphed = set()
for m in g["meshes"]:
    for prim in m["primitives"]:
        for target in prim.get("targets", []):
            t = target.get("POSITION")
            if t is not None and t not in morphed:
                morphed.add(t)
                write(t, (read(t) * done[prim["attributes"]["POSITION"]][1] * k).astype("<f4"))

final = (new + shift) * k
for i in order:
    if i in parent:
        r = world[parent[i]][:3, :3]
        nodes[i]["translation"] = (r.T @ (final[i] - final[parent[i]])).tolist()
    else:
        nodes[i]["translation"] = (old[i] * k).tolist()
for skin_ in g["skins"]:
    ibm = read(skin_["inverseBindMatrices"])
    for x, node in enumerate(skin_["joints"]):
        bind = np.linalg.inv(ibm[x].reshape(4, 4).T)
        bind[:3, 3] = final[node]
        ibm[x] = np.linalg.inv(bind).T.ravel()
    write(skin_["inverseBindMatrices"], ibm)

springs = g["extensions"].get("VRMC_springBone", {})
for c in springs.get("colliders", []):
    r = world[c["node"]][:3, :3]
    for shape in c["shape"].values():
        for field in ("offset", "tail"):
            if field in shape:
                shape[field] = (r.T @ (scale[c["node"]] * (r @ shape[field])) * k).tolist()
        shape["radius"] = shape.get("radius", 0) * k * float(scale[c["node"]][0])
for s in springs.get("springs", []):
    for joint in s["joints"]:
        joint["hitRadius"] = joint.get("hitRadius", 0) * k
ext = g["extensions"]["VRMC_vrm"]
for owner, field in ((ext.get("lookAt", {}), "offsetFromHeadBone"),):
    if field in owner:
        owner[field] = [v * k * HEAD for v in owner[field]]

text = json.dumps(g, ensure_ascii=False, separators=(",", ":")).encode()
text += b" " * (-len(text) % 4)
body = blob.tobytes() + b"\0" * (-len(blob) % 4)
with open(path, "wb") as f:
    f.write(struct.pack("<4sII", b"glTF", 2, 28 + len(text) + len(body)))
    f.write(struct.pack("<I4s", len(text), b"JSON") + text)
    f.write(struct.pack("<I4s", len(body), b"BIN\0") + body)
neck_to_top = HEIGHT  # report
face = next(p for m in g["meshes"] for p in m["primitives"] if "Face_00_SKIN" in g["materials"][p["material"]]["name"])
fy = read(face["attributes"]["POSITION"])[read(face["indices"]).ravel().astype(int), 1]
print(f"height {HEIGHT} m, head {(HEIGHT - fy.min()) * 100:.1f} cm, {HEIGHT / (HEIGHT - fy.min()):.2f} heads")
