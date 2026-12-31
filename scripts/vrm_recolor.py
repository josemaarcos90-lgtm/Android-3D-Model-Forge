"""Repaint the base VRM textures as Katsumi. Geometry, bones and spring physics stay untouched."""
import io
import json
import struct
import sys

from PIL import Image, ImageChops, ImageDraw, ImageOps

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
    fade.putdata([int(255 * min(1, max(0, (y / h - 0.45) / 0.4))) for y in range(h)])
    mixed = Image.composite(tone(hair, (25, 4, 10), (150, 18, 40)), tone(hair, (8, 7, 10), (70, 58, 68)), fade.resize((w, h)))
    save(i, mixed)
save(24, tone(load(24), DARK, RED))                    # coloured streaks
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
save(10, Image.composite(stocking, body, legs))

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
save(12, Image.composite(tone(shoes, BLACK, (70, 62, 70)), shoes, white))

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
