"""Repaint the base VRM textures as Katsumi. Geometry, bones and spring physics stay untouched."""
import io
import json
import struct
import sys

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont, ImageOps

src, dst = sys.argv[1], sys.argv[2]
data = open(src, "rb").read()
n = struct.unpack("<I", data[12:16])[0]
gltf = json.loads(data[20:20 + n])
blob = data[28 + n:]
views = [blob[v.get("byteOffset", 0):v.get("byteOffset", 0) + v["byteLength"]] for v in gltf["bufferViews"]]

RED, DARK, BLACK = (200, 20, 40), (90, 8, 20), (22, 20, 24)


def load(i):
    return Image.open(io.BytesIO(views[gltf["images"][i]["bufferView"]])).convert("RGBA")


def save(i, img):
    out = io.BytesIO()
    img.save(out, "PNG")
    views[gltf["images"][i]["bufferView"]] = out.getvalue()
    gltf["images"][i]["mimeType"] = "image/png"


def tone(img, low, high):
    """Map luminance onto a two-colour ramp, keeping alpha."""
    rgb = ImageOps.colorize(ImageOps.autocontrast(img.convert("L")), low, high).convert("RGBA")
    rgb.putalpha(img.getchannel("A"))
    return rgb


def where(img, test):
    mask = Image.new("L", img.size)
    mask.putdata([255 if test(*p) else 0 for p in img.getdata()])
    return mask


def pale(img):
    skin = where(img, lambda r, g, b, a: r > 90 and r > g + 18 and g >= b - 4 and r - b < 130 and b > 55)
    lut = [min(255, int(v * k)) for k in (1.22, 1.40, 1.52) for v in range(256)]
    light = img.convert("RGB").point(lut).convert("RGBA")
    light.putalpha(img.getchannel("A"))
    return Image.composite(light, img, skin)


# hair: black, crimson towards the tips
for i in (15, 18):
    hair = load(i)
    w, h = hair.size
    fade = Image.new("L", (1, h))
    fade.putdata([int(255 * min(1, max(0, (y / h - 0.34) / 0.45))) for y in range(h)])
    mixed = Image.composite(tone(hair, (45, 4, 14), (225, 28, 55)), tone(hair, (8, 7, 10), (70, 58, 68)), fade.resize((w, h)))
    save(i, mixed)
save(24, tone(load(24), (10, 8, 12), (60, 40, 48)))                    # coloured streaks
save(26, Image.new("RGBA", load(26).size, (0, 0, 0, 0)))  # ribbons off
save(20, tone(load(20), DARK, (235, 40, 60)))          # hair clips
save(22, tone(load(22), BLACK, (150, 30, 45)))
save(3, tone(load(3), (30, 0, 6), (255, 45, 60)))      # eyes
save(8, tone(load(8), (10, 8, 12), (45, 35, 42)))      # brows

face = load(5)
scalp = where(face, lambda r, g, b, a: b > r and r < 90)
save(5, Image.composite(Image.new("RGBA", face.size, (20, 16, 22, 255)), pale(face), scalp))

body = load(10)
w, h = body.size
body = pale(body)
stripes = where(body, lambda r, g, b, a: (r > 170 and b > 120 and g < 110) or (b > 150 and r > 120 and g < 90))
body = Image.composite(Image.new("RGBA", body.size, RED + (255,)), body, stripes)
legs = Image.new("L", body.size)
draw = ImageDraw.Draw(legs)
for x0, x1 in ((0, 0.245), (0.755, 1)):
    draw.rectangle([int(x0 * w), int(0.62 * h), int(x1 * w), h], fill=255)
stocking = Image.new("RGBA", body.size, (30, 26, 32, 255))
stocking = ImageChops.multiply(stocking, Image.new("RGBA", body.size, (255, 255, 255, 255)))
legs = ImageChops.multiply(legs, body.getchannel("A"))
body = Image.composite(stocking, body, legs)
purple = where(body, lambda r, g, b, a: b > r + 8 and r < 90)
save(10, Image.composite(Image.new("RGBA", body.size, (20, 16, 22, 255)), body, purple))

save(13, tone(load(13).point(lambda v: v), (10, 9, 12), (58, 50, 58)))  # jacket
skirt = tone(load(14), (8, 7, 10), (52, 46, 54))
alpha = skirt.getchannel("A")
box = alpha.getbbox()
band = Image.new("L", skirt.size)
top, bottom = box[1], box[3]
ImageDraw.Draw(band).rectangle([0, int(bottom - (bottom - top) * 0.2), skirt.width, int(bottom - (bottom - top) * 0.13)], fill=255)
save(14, Image.composite(Image.new("RGBA", skirt.size, RED + (255,)), skirt, ImageChops.multiply(band, alpha)))

shoes = load(12)
cyan = where(shoes, lambda r, g, b, a: b > r + 60 and g > r + 50)
white = where(shoes, lambda r, g, b, a: min(r, g, b) > 150)
shoes = Image.composite(Image.new("RGBA", shoes.size, RED + (255,)), shoes, cyan)
save(12, Image.composite(tone(shoes, (90, 6, 18), (190, 22, 42)), tone(shoes, (8, 7, 10), (55, 50, 58)), white))

# ---- art pass: eyes, lashes, hair grain, stitching ----
rng = np.random.default_rng(3)
for i in (15, 18):
    hair = np.array(load(i)).astype(float)
    h, w = hair.shape[:2]
    grain = np.array(Image.fromarray((rng.random((1, w // 3)) * 255).astype("u1")).resize((w, 1), Image.BICUBIC),
                     float)[0] / 255
    fine = np.array(Image.fromarray((rng.random((1, w)) * 255).astype("u1")), float)[0] / 255
    hair[..., :3] *= (0.72 + 0.42 * grain + 0.18 * fine)[None, :, None]
    save(i, Image.fromarray(hair.clip(0, 255).astype("u1")))

lash = load(9)
alpha = lash.getchannel("A")
dark_lash = Image.new("RGBA", lash.size, (16, 8, 12, 255))
thick = alpha.filter(ImageFilter.MaxFilter(3))
dark_lash.putalpha(thick)
dark_lash.alpha_composite(Image.blend(lash, Image.new("RGBA", lash.size, (0, 0, 0, 0)), 0.35))
save(9, dark_lash)

iris = load(3)
px = np.array(iris).astype(float)
box_ = alpha_box = iris.getchannel("A").getbbox()
ramp = np.clip((np.arange(px.shape[0]) - box_[1]) / max(1, box_[3] - box_[1]), 0, 1)[:, None, None]
px[..., :3] *= 0.45 + 0.75 * ramp
save(3, Image.fromarray(px.clip(0, 255).astype("u1")))

for i in (13, 14):
    cloth = load(i)
    mask = cloth.getchannel("A").point(lambda v: 255 if v > 128 else 0)
    k = max(5, cloth.width // 150) | 1
    inner = mask.filter(ImageFilter.MinFilter(k))
    line = ImageChops.subtract(inner, inner.filter(ImageFilter.MinFilter(3)))
    yy, xx = np.mgrid[0:cloth.height, 0:cloth.width]
    dash = Image.fromarray((((xx + yy) // max(3, cloth.width // 300)) % 2 * 255).astype("u1"))
    line = ImageChops.multiply(line, dash)
    save(i, Image.composite(Image.new("RGBA", cloth.size, (112, 100, 112, 255)), cloth, line))

# face: brows and mouth line a touch firmer
brow = load(8)
thick = brow.getchannel("A").filter(ImageFilter.MaxFilter(3))
brow = Image.new("RGBA", brow.size, (26, 14, 20, 255))
brow.putalpha(thick)
save(8, brow)
skin_ = np.array(load(5)).astype(float)
h_, w_ = skin_.shape[:2]
lips = (skin_[..., 0] - skin_[..., 1] > 70) & (skin_[..., 0] < 235)
lips[: int(h_ * 0.65)] = False
lips[int(h_ * 0.85):] = False
lips[:, : int(w_ * 0.35)] = False
lips[:, int(w_ * 0.65):] = False
skin_[lips, :3] *= (0.86, 0.68, 0.72)
save(5, Image.fromarray(skin_.clip(0, 255).astype("u1")))

# ---- prints, projected in 3D so they land right whatever the UV layout ----
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
CREAM = (235, 228, 225)


def accessor(i):
    a = gltf["accessors"][i]
    view = gltf["bufferViews"][a["bufferView"]]
    dtype = np.dtype({5126: "<f4", 5125: "<u4", 5123: "<u2"}[a["componentType"]])
    cols = {"SCALAR": 1, "VEC2": 2, "VEC3": 3}[a["type"]]
    size = cols * dtype.itemsize
    stride = view.get("byteStride") or size
    raw = np.frombuffer(views[a["bufferView"]], np.uint8, offset=a.get("byteOffset", 0))
    rows = np.arange(a["count"])[:, None] * stride + np.arange(size)
    return np.frombuffer(raw[rows].tobytes(), dtype).reshape(a["count"], cols)


def project(image_index, material_part, art, center, right, up, size, normal, only=None):
    """Paint `art` on the surface as seen from `normal`; glTF axes: +Y up, +Z front."""
    tex = np.array(load(image_index))
    h, w = tex.shape[:2]
    art = np.array(art)
    center, right, up, normal = (np.array(v, float) for v in (center, right, up, normal))
    for mesh in gltf["meshes"]:
        for prim in mesh["primitives"]:
            if material_part not in gltf["materials"][prim["material"]]["name"]:
                continue
            att = prim["attributes"]
            pos, nor, uv = (accessor(att[k]) for k in ("POSITION", "NORMAL", "TEXCOORD_0"))
            for tri in accessor(prim["indices"]).reshape(-1, 3):
                rel = pos[tri] - center
                if np.abs(rel @ right).min() > size[0] or np.abs(rel @ up).min() > size[1]:
                    continue
                if (nor[tri] @ normal).max() < 0.15 or np.abs(rel @ normal).min() > 0.25:
                    continue
                t = uv[tri] * (w, h)
                x0, y0 = np.floor(t.min(0)).astype(int).clip(0)
                x1, y1 = np.ceil(t.max(0)).astype(int) + 1
                gx, gy = np.meshgrid(np.arange(x0, min(x1, w)) + 0.5, np.arange(y0, min(y1, h)) + 0.5)
                e1, e2 = t[1] - t[0], t[2] - t[0]
                det = e1[0] * e2[1] - e1[1] * e2[0]
                if abs(det) < 1e-9 or not gx.size:
                    continue
                dx, dy = gx - t[0][0], gy - t[0][1]
                b1 = (dx * e2[1] - dy * e2[0]) / det
                b2 = (dy * e1[0] - dx * e1[1]) / det
                inside = (b1 >= -0.02) & (b2 >= -0.02) & (b1 + b2 <= 1.02)
                point = rel[0] + b1[..., None] * (rel[1] - rel[0]) + b2[..., None] * (rel[2] - rel[0])
                u = point @ right / size[0] + 0.5
                v = 0.5 - point @ up / size[1]
                inside &= (u >= 0) & (u < 1) & (v >= 0) & (v < 1)
                if not inside.any():
                    continue
                sample = art[(v[inside] * art.shape[0]).astype(int), (u[inside] * art.shape[1]).astype(int)]
                px, py = gx[inside].astype(int), gy[inside].astype(int)
                alpha = sample[:, 3:4] / 255.0
                if only is not None:
                    alpha = alpha * only(tex[py, px, :3].astype(int))[:, None]
                tex[py, px, :3] = (sample[:, :3] * alpha + tex[py, px, :3] * (1 - alpha)).astype(np.uint8)
    save(image_index, Image.fromarray(tex))


def canvas(w, h):
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    return img, ImageDraw.Draw(img)


def words(draw, box, lines):
    """Fit each (text, colour) line into an equal slice of the box."""
    x0, y0, x1, y1 = box
    step = (y1 - y0) / len(lines)
    for k, (text, colour) in enumerate(lines):
        font = ImageFont.truetype(FONT, int(step))
        l, t, r, b = font.getbbox(text)
        font = ImageFont.truetype(FONT, int(step * min(1, (x1 - x0) * 0.95 / (r - l))))
        draw.text(((x0 + x1) / 2, y0 + step * (k + 0.5)), text, font=font, fill=colour, anchor="mm",
                  stroke_width=3, stroke_fill=(10, 5, 8))


def triangle(draw, cx, cy, side, width):
    for scale in (1, 0.45):
        s = side * scale
        pts = [(cx, cy - s * 0.58), (cx + s / 2, cy + s * 0.29), (cx - s / 2, cy + s * 0.29)]
        draw.line(pts + pts[:2], fill=RED, width=width, joint="curve")


# sharper prints: give the surfaces that carry them twice the texels
for i in (10, 13):
    big = load(i)
    save(i, big.resize((big.width * 2, big.height * 2), Image.LANCZOS))

# crop top: erase the old print and the chest stickers, keeping fabric and skin colours
texels = np.array(load(10))[..., :3].reshape(-1, 3).astype(int)
dark = texels[(texels.max(1) < 60) & (texels.min(1) > 15)]
skin = texels[(texels[:, 0] > 235) & (texels[:, 1] > 195) & (texels[:, 1] < 235)]
fabric = tuple(int(v) for v in np.median(dark, 0)) + (255,)
top = np.array(load(10))
c = top[..., :3].astype(int)
cloth = (c.max(2) < 60) & (c.min(2) > 15)
cloth[top.shape[0] // 2:] = False
top[cloth, :3] = fabric[:3]
save(10, Image.fromarray(top))
project(10, "Body", Image.new("RGBA", (8, 8), fabric), (0, 1.156, 0.08), (1, 0, 0), (0, 1, 0), (0.2, 0.074), (0, 0, 1))
project(10, "Body", Image.new("RGBA", (8, 8), tuple(int(v) for v in np.median(skin, 0)) + (255,)),
        (0.035, 1.215, 0.06), (1, 0, 0), (0, 1, 0), (0.07, 0.05), (0, 0, 1),
        only=lambda c: (c[:, 0] - c[:, 1] > 90) | (c.max(1) < 70) & (c[:, 0] > c[:, 2]))
art, draw = canvas(640, 170)
words(draw, (0, 0, 640, 170), [("KATSUMI", RED)])
project(10, "Body", art, (0, 1.163, 0.08), (1, 0, 0), (0, 1, 0), (0.118, 0.031), (0, 0, 1))

# left sleeve (T-pose: text "up" points to the shoulder): the logo cut from her character sheet
art = Image.open("assets/vrm/logo_turbina.png").convert("RGBA")
project(13, "Tops", art, (0.31, 1.248, 0.035), (0, 0.707, -0.707), (-1, 0, 0), (0.084, 0.132), (0, 0.707, 0.707))

# back of the jacket
art, draw = canvas(600, 640)
triangle(draw, 300, 300, 420, 34)
words(draw, (0, 450, 600, 600), [("KATSUMI", RED)])
project(13, "Tops", art, (0, 1.03, -0.1), (-1, 0, 0), (0, 1, 0), (0.22, 0.235), (0, 0, -1))

# the ornament that hung from the removed ribbon would float: collapse its triangles
for mesh in gltf["meshes"]:
    for prim in mesh["primitives"]:
        if "HAIR_03" not in gltf["materials"][prim["material"]]["name"]:
            continue
        a = gltf["accessors"][prim["indices"]]
        view = a["bufferView"]
        dtype = {5125: "<u4", 5123: "<u2"}[a["componentType"]]
        pos = accessor(prim["attributes"]["POSITION"])
        raw = bytearray(views[view])
        idx = np.frombuffer(raw, dtype, a["count"], a.get("byteOffset", 0)).reshape(-1, 3)
        centre = pos[idx].mean(1)
        idx[(centre[:, 0] < -0.07) & (centre[:, 1] > 1.47)] = idx[0, 0]
        views[view] = bytes(raw)

# eyes: no sparkle stars, just one small catch light
spark = load(4)
mask = Image.new("L", spark.size, 0)
w4, h4 = spark.size
for cx in (0.315, 0.815):
    ImageDraw.Draw(mask).ellipse((w4 * (cx - 0.035), h4 * 0.225, w4 * (cx + 0.035), h4 * 0.29), fill=255)
spark.putalpha(ImageChops.multiply(spark.getchannel("A"), mask))
save(4, spark)

# a soft shadow on the forehead, so the fringe sits on the face
shade = np.zeros((64, 64, 4), "u1")
shade[..., :3] = (150, 88, 92)
shade[..., 3] = (np.clip(1 - np.arange(64) / 63, 0, 1) * 110).astype("u1")[:, None]
project(5, "Face_00_SKIN", Image.fromarray(shade), (0, 1.437, 0.08), (1, 0, 0), (0, 1, 0), (0.13, 0.032), (0, 0, 1))

# hair clips: the star becomes her triangle, the other stars go away
clips = load(20)
draw = ImageDraw.Draw(clips)
draw.rectangle((0, 260, 512, 700), fill=(0, 0, 0, 0))
draw.polygon([(88, 362), (170, 545), (6, 545)], outline=(235, 35, 55), width=24)
save(20, clips)
pins = load(22)
blue = where(pins, lambda r, g, b, a: b > r + 50)
save(22, Image.composite(Image.new("RGBA", pins.size, (0, 0, 0, 0)), pins, blue))

gltf["extensions"]["VRMC_vrm"]["meta"]["name"] = "Katsumi"
body_bytes = bytearray()
for view, chunk in zip(gltf["bufferViews"], views):
    view["byteOffset"], view["byteLength"] = len(body_bytes), len(chunk)
    body_bytes += chunk + b"\0" * (-len(chunk) % 4)
gltf["buffers"][0]["byteLength"] = len(body_bytes)
text = json.dumps(gltf, ensure_ascii=False, separators=(",", ":")).encode()
text += b" " * (-len(text) % 4)
with open(dst, "wb") as f:
    f.write(struct.pack("<4sII", b"glTF", 2, 28 + len(text) + len(body_bytes)))
    f.write(struct.pack("<I4s", len(text), b"JSON") + text)
    f.write(struct.pack("<I4s", len(body_bytes), b"BIN\0") + body_bytes)
print("saved", dst)
