"""Animate the exported VRM, let the add-on simulate the spring bones, render the frames and
report how much each spring group actually moved."""
import json
import math
import os
import sys

here = os.path.dirname(os.path.abspath(__file__))
source = open(os.path.join(here, "vrm_inspect.py"), encoding="utf-8").read()
exec(source.split("# relaxed pose for the previews only")[0])  # import + toon preview materials

import bpy
from mathutils import Quaternion, Vector

FRAMES = 144
scene = bpy.context.scene
scene.render.fps = 24
human = ext.vrm1.humanoid.human_bones


def pbone(key):
    return arm.pose.bones[getattr(human, key).node.bone_name]


def turn(pb, *rots):
    """Rotate a bone about world axes (rest pose frame)."""
    rest = pb.bone.matrix_local.to_quaternion()
    q = Quaternion()
    for axis, deg in rots:
        q = Quaternion(axis, math.radians(deg)) @ q
    pb.rotation_mode = "QUATERNION"
    pb.rotation_quaternion = rest.inverted() @ q @ rest


def window(f, a, b, ramp=8):
    return max(0.0, min(1.0, (f - a) / ramp, (b - f) / ramp))


X, Y, Z = (1, 0, 0), (0, 1, 0), (0, 0, 1)


def pose(f):
    walk = window(f, 8, 52)
    look = window(f, 52, 80)
    spin = window(f, 80, 108)
    wave = window(f, 108, 140)
    step = math.sin(f / 24 * 2 * math.pi * 1.2)
    for side, s in (("left", 1), ("right", -1)):
        down = 76
        up = wave if side == "right" else 0
        turn(pbone(f"{side}_upper_arm"), (Y, s * (down - 125 * up)), (X, s * step * 24 * walk))
        turn(pbone(f"{side}_lower_arm"), (Y, s * (-40 * up + 35 * up * math.sin(f / 3))))
        turn(pbone(f"{side}_upper_leg"), (X, -s * step * 30 * walk))
        turn(pbone(f"{side}_lower_leg"), (X, max(0.0, s * math.cos(f / 24 * 2 * math.pi * 1.2)) * 45 * walk))
    turn(pbone("head"), (Z, 40 * look * math.sin((f - 52) / 28 * 2 * math.pi)),
         (X, 18 * look * math.sin((f - 52) / 14 * 2 * math.pi)))
    turn(pbone("hips"), (Z, 70 * spin * math.sin((f - 80) / 28 * 2 * math.pi)))


animated = [pbone(k) for k in ["head", "hips"] + [f"{s}_{p}" for s in ("left", "right")
                                                   for p in ("upper_arm", "lower_arm", "upper_leg", "lower_leg")]]
for f in range(1, FRAMES + 1):
    pose(f)
    for pb in animated:
        pb.keyframe_insert("rotation_quaternion", frame=f)

keys = [o.data.shape_keys for o in meshes if o.data.shape_keys]
tracks = {"Fcl_EYE_Close": [(20, 24, 28), (60, 64, 68), (118, 122, 126)],
          "Fcl_MTH_A": [(30, 36, 42)], "Fcl_MTH_I": [(42, 48, 54)], "Fcl_MTH_U": [(54, 60, 66)],
          "Fcl_ALL_Joy": [(108, 118, 140)]}
found = []
for sk in keys:
    for suffix, spans in tracks.items():
        for kb in sk.key_blocks:
            if not kb.name.endswith(suffix):
                continue
            found.append(suffix)
            for a, mid, b in spans:
                for frame, value in ((a, 0), (mid, 1), (b, 0)):
                    kb.value = value
                    kb.keyframe_insert("value", frame=frame)

ext.spring_bone1.enable_animation = True

for name, energy, rx, rz in (("key", 2.4, 50, 35), ("fill", 1.5, 70, -55), ("rim", 1.2, 60, 180)):
    sun = bpy.data.objects.new(name, bpy.data.lights.new(name, "SUN"))
    sun.data.energy = energy
    sun.rotation_euler = (math.radians(rx), 0, math.radians(rz))
    scene.collection.objects.link(sun)
scene.render.engine = "CYCLES"
scene.cycles.samples = 10
scene.cycles.transparent_max_bounces = 32
scene.view_settings.view_transform = "Standard"
scene.render.resolution_x, scene.render.resolution_y = 540, 960
scene.world = bpy.data.worlds.new("w")
scene.world.use_nodes = True
scene.world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.18, 0.18, 0.18, 1)
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
scene.collection.objects.link(cam)
scene.camera = cam
cam.data.type = "ORTHO"
cam.data.ortho_scale = 1.95
mid = Vector((0, 0, 0.83))
cam.location = mid + Vector((2.0, -5, 0.2))
cam.rotation_euler = (mid - cam.location).to_track_quat("-Z", "Y").to_euler()

groups = {}
for spring in ext.spring_bone1.springs:
    for joint in spring.joints:
        groups.setdefault(joint.node.bone_name, spring.vrm_name)
peak = {}
os.makedirs(os.path.join(out, "frames"), exist_ok=True)
for f in range(1, FRAMES + 1):
    scene.frame_set(f)
    bpy.context.view_layer.update()
    for bone, group in groups.items():
        pb = arm.pose.bones[bone]
        q = pb.matrix_basis.to_quaternion()
        angle = math.degrees(2 * math.acos(min(1.0, abs(q.w))))
        peak[group] = max(peak.get(group, 0.0), angle)
    if f % 2:
        scene.render.filepath = os.path.abspath(os.path.join(out, "frames", f"{(f + 1) // 2:04d}.png"))
        bpy.ops.render.render(write_still=True)
report = {"max_bone_swing_degrees": {k: round(v, 1) for k, v in sorted(peak.items())},
          "face_shapes_tested": sorted(set(found))}
json.dump(report, open(os.path.join(out, "anim.json"), "w"), indent=1)
print("ANIM", json.dumps(report))
