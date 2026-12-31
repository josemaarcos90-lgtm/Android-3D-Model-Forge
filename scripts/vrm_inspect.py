"""Import a .vrm in Blender, report its contents and render front/side/back previews."""
import json
import math
import os
import sys

import addon_utils
import bpy
from mathutils import Vector

args = sys.argv[sys.argv.index("--") + 1:]
src, out = args[0], args[1]
os.makedirs(out, exist_ok=True)
addon_utils.enable("bl_ext.user_default.vrm", default_set=True, handle_error=None)
bpy.ops.wm.read_homefile(use_empty=True)
if not hasattr(bpy.ops.import_scene, "vrm"):
    sys.exit("VRM add-on not loaded")
if not os.path.isfile(src):
    print("VRM add-on OK; no input file yet:", src)
    sys.exit(0)

bpy.ops.import_scene.vrm(filepath=os.path.abspath(src))
arm = next(o for o in bpy.data.objects if o.type == "ARMATURE")
meshes = [o for o in bpy.data.objects if o.type == "MESH" and o.find_armature() == arm]
ext = arm.data.vrm_addon_extension
report = {
    "spec_version": ext.spec_version,
    "bones": [b.name for b in arm.data.bones],
    "meshes": [{
        "name": o.name,
        "vertices": len(o.data.vertices),
        "materials": [m.name for m in o.data.materials if m],
        "shape_keys": [k.name for k in o.data.shape_keys.key_blocks] if o.data.shape_keys else [],
    } for o in meshes],
    "spring_groups_vrm0": [
        {"comment": g.comment, "roots": [b.bone_name for b in g.bones]}
        for g in ext.vrm0.secondary_animation.bone_groups],
    "springs_vrm1": [
        {"name": s.vrm_name, "joints": [j.node.bone_name for j in s.joints]}
        for s in ext.spring_bone1.springs],
}
with open(os.path.join(out, "report.json"), "w", encoding="utf-8") as f:
    json.dump(report, f, ensure_ascii=False, indent=1)

# MToon does not render well headless: preview with the base texture only.
for mat in bpy.data.materials:
    tex = None
    try:
        if not mat.vrm_addon_extension.mtoon1.extensions.vrmc_materials_mtoon.enabled:
            continue
        tex = mat.vrm_addon_extension.mtoon1.pbr_metallic_roughness.base_color_texture.index.source
    except AttributeError:
        pass
    if not tex:
        continue
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    img = nt.nodes.new("ShaderNodeTexImage")
    img.image = tex
    emit = nt.nodes.new("ShaderNodeEmission")
    clear = nt.nodes.new("ShaderNodeBsdfTransparent")
    mix = nt.nodes.new("ShaderNodeMixShader")
    end = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(img.outputs["Color"], emit.inputs["Color"])
    nt.links.new(img.outputs["Alpha"], mix.inputs["Fac"])
    nt.links.new(clear.outputs[0], mix.inputs[1])
    nt.links.new(emit.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], end.inputs["Surface"])

# relaxed pose for the previews only, so the silhouette can be judged
from mathutils import Matrix
for bone, sign in (("leftUpperArm", 1), ("rightUpperArm", -1)):
    human = ext.vrm1.humanoid.human_bones
    name = getattr(human, "left_upper_arm" if sign > 0 else "right_upper_arm").node.bone_name
    pb = arm.pose.bones[name]
    head = pb.head.copy()
    direction = (pb.tail - pb.head).normalized()
    side = 1 if pb.head.x > 0 else -1
    target = Vector((side * 0.27, 0, -0.96)).normalized()
    turn = direction.rotation_difference(target).to_matrix().to_4x4()
    pb.matrix = Matrix.Translation(head) @ turn @ Matrix.Translation(-head) @ pb.matrix
    bpy.context.view_layer.update()
dg = bpy.context.evaluated_depsgraph_get()
pts = [o.matrix_world @ Vector(c) for o in meshes for c in o.bound_box]
lo = Vector([min(p[i] for p in pts) for i in range(3)])
hi = Vector([max(p[i] for p in pts) for i in range(3)])
mid = (lo + hi) / 2
scene = bpy.context.scene
scene.render.engine = "CYCLES"
scene.cycles.samples = 40
scene.cycles.transparent_max_bounces = 32
scene.view_settings.view_transform = "Standard"
scene.render.resolution_x, scene.render.resolution_y = 720, 1280
scene.world = bpy.data.worlds.new("w")
scene.world.use_nodes = True
scene.world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.18, 0.18, 0.18, 1)
for name, energy, rx, rz in (("key", 2.4, 50, 35), ("fill", 1.5, 70, -55), ("rim", 2.0, 60, 180)):
    sun = bpy.data.objects.new(name, bpy.data.lights.new(name, "SUN"))
    sun.data.energy = energy
    sun.data.angle = 0.2
    base_z = 0 if ext.spec_version.startswith("1") else 180
    sun.rotation_euler = (math.radians(rx), 0, math.radians(rz + base_z))
    scene.collection.objects.link(sun)
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
scene.collection.objects.link(cam)
scene.camera = cam
cam.data.type = "ORTHO"
cam.data.ortho_scale = max(hi.z - lo.z, (hi.x - lo.x) * 16 / 9) * 1.08
front = -1 if ext.spec_version.startswith("1") else 1  # VRM 0.x faces the other way
for name, deg in (("front", 0), ("quarter", 35), ("side", 90), ("back", 180)):
    a = math.radians(deg)
    cam.location = mid + Vector((math.sin(a) * 5, front * math.cos(a) * 5, 0))
    cam.rotation_euler = (mid - cam.location).to_track_quat("-Z", "Y").to_euler()
    scene.render.filepath = os.path.abspath(os.path.join(out, name + ".png"))
    bpy.ops.render.render(write_still=True)

# close-ups to check the prints
scene.render.resolution_x, scene.render.resolution_y = 720, 720
cam.data.ortho_scale = 0.75
cam.data.ortho_scale = 0.42
head = Vector((0, 0, lo.z + 1.47))
cam.location = head + Vector((0.9, front * 5, 0))
cam.rotation_euler = (head - cam.location).to_track_quat("-Z", "Y").to_euler()
scene.render.filepath = os.path.abspath(os.path.join(out, "head.png"))
bpy.ops.render.render(write_still=True)
cam.data.ortho_scale = 0.75
chest = Vector((0, 0, lo.z + 1.28))
for name, dist in (("torso", 5), ("torso_back", -5)):
    cam.location = chest + Vector((0, front * dist, 0))
    cam.rotation_euler = (chest - cam.location).to_track_quat("-Z", "Y").to_euler()
    if name == "torso_back":
        import bmesh
        for o in meshes:
            bm = bmesh.new()
            bm.from_mesh(o.data)
            hair = [f for f in bm.faces if "HAIR" in o.data.materials[f.material_index].name.upper()]
            bmesh.ops.delete(bm, geom=hair, context="FACES")
            bm.to_mesh(o.data)
            bm.free()
    scene.render.filepath = os.path.abspath(os.path.join(out, name + ".png"))
    bpy.ops.render.render(write_still=True)
