# Versao leve para celular: texturas de no maximo 1024 e so as expressoes faciais padrao.
import io, json, struct, sys
from PIL import Image

MAX = 1024
path = sys.argv[1]
raw = open(path, "rb").read()
n = struct.unpack("<I", raw[12:16])[0]
j = json.loads(raw[20:20 + n])
bin_ = raw[28 + n:]
views = j["bufferViews"]
data = [bin_[v.get("byteOffset", 0):v.get("byteOffset", 0) + v["byteLength"]] for v in views]

for im in j["images"]:
    k = im["bufferView"]
    img = Image.open(io.BytesIO(data[k]))
    if max(img.size) > MAX:
        f = MAX / max(img.size)
        out = io.BytesIO()
        img.resize((round(img.width * f), round(img.height * f)), Image.LANCZOS).save(out, "PNG", optimize=True)
        data[k], im["mimeType"] = out.getvalue(), "image/png"

# morph targets: fica so o que as expressoes padrao (piscar, vogais, emocoes) usam
exps = j["extensions"]["VRMC_vrm"]["expressions"]
binds = [b for group in exps.values() for e in group.values() for b in e.get("morphTargetBinds", [])]
for m, mesh in enumerate(j["meshes"]):
    if not any("targets" in p for p in mesh["primitives"]):
        continue
    nodes = {i for i, nd in enumerate(j["nodes"]) if nd.get("mesh") == m}
    keep = sorted({b["index"] for b in binds if b["node"] in nodes})
    new = {old: i for i, old in enumerate(keep)}
    for p in mesh["primitives"]:
        if "targets" in p:
            p["targets"] = [p["targets"][i] for i in keep]
            names = p.get("extras", {}).get("targetNames")
            if names:
                p["extras"]["targetNames"] = [names[i] for i in keep]
            if not keep:
                del p["targets"]
    names = mesh.get("extras", {}).get("targetNames")
    if names:
        mesh["extras"]["targetNames"] = [names[i] for i in keep]
    if "weights" in mesh:
        mesh["weights"] = [mesh["weights"][i] for i in keep]
        if not keep:
            del mesh["weights"]
    for b in binds:
        if b["node"] in nodes:
            b["index"] = new[b["index"]]

# joga fora o que ficou sem uso
acc_refs = []
for mesh in j["meshes"]:
    for p in mesh["primitives"]:
        acc_refs += [(p["attributes"], k) for k in p["attributes"]]
        if "indices" in p:
            acc_refs.append((p, "indices"))
        for t in p.get("targets", []):
            acc_refs += [(t, k) for k in t]
acc_refs += [(s, "inverseBindMatrices") for s in j.get("skins", []) if "inverseBindMatrices" in s]
assert not j.get("animations")
used = sorted({d[k] for d, k in acc_refs})
amap = {old: i for i, old in enumerate(used)}
for d, k in {(id(d), k): (d, k) for d, k in acc_refs}.values():
    d[k] = amap[d[k]]
j["accessors"] = [j["accessors"][i] for i in used]

view_refs = [(im, "bufferView") for im in j["images"]]
for a in j["accessors"]:
    if "bufferView" in a:
        view_refs.append((a, "bufferView"))
    if "sparse" in a:
        view_refs += [(a["sparse"]["indices"], "bufferView"), (a["sparse"]["values"], "bufferView")]
used = sorted({d[k] for d, k in view_refs})
vmap = {old: i for i, old in enumerate(used)}
for d, k in view_refs:
    d[k] = vmap[d[k]]

out, new_views = bytearray(), []
for old in used:
    out += b"\0" * (-len(out) % 4)
    new_views.append({**views[old], "byteOffset": len(out), "byteLength": len(data[old])})
    out += data[old]
out += b"\0" * (-len(out) % 4)
j["bufferViews"], j["buffers"] = new_views, [{"byteLength": len(out)}]
js = json.dumps(j, ensure_ascii=False, separators=(",", ":")).encode()
js += b" " * (-len(js) % 4)
with open(path, "wb") as f:
    f.write(struct.pack("<4sII", b"glTF", 2, 28 + len(js) + len(out)))
    f.write(struct.pack("<I4s", len(js), b"JSON") + js + struct.pack("<I4s", len(out), b"BIN\0") + out)
print("leve: %.1f MB" % ((28 + len(js) + len(out)) / 1e6))
