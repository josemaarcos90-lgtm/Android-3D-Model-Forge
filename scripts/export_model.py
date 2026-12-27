"""Export and preview helpers used by generate_model.py (runs inside Blender)."""
import math
import os

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector


def export_glb(path):
    bpy.ops.export_scene.gltf(
        filepath=path,
        export_format="GLB",
        use_selection=False,
        export_yup=True,          # glTF is Y-up; Blender -Y front becomes glTF +Z front
        export_apply=False,       # modifiers are already baked; keep armature skinning live
        export_skins=True,
        export_animations=False,
        export_materials="EXPORT",
    )
    if not os.path.isfile(path) or os.path.getsize(path) == 0:
        raise SystemExit(f"GLB export failed: {path}")
    return os.path.basename(path)


def save_blend(path):
    bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(path), compress=True)
    return os.path.basename(path)


def _look_at(obj, target):
    obj.rotation_euler = (Vector(target) - obj.location).to_track_quat("-Z", "Y").to_euler()


def _setup_scene():
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 48
    scene.cycles.use_denoising = True
    scene.render.resolution_x = 800
    scene.render.resolution_y = 800
    scene.render.image_settings.file_format = "PNG"
    try:
        scene.view_settings.view_transform = "Standard"
    except TypeError:
        pass
    world = bpy.data.worlds.new("World")
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.62, 0.70, 0.80, 1)
    world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.8
    scene.world = world

    sun = bpy.data.objects.new("Key", bpy.data.lights.new("Key", "SUN"))
    sun.data.energy = 3.0
    sun.data.angle = math.radians(8)
    sun.rotation_euler = (math.radians(50), 0, math.radians(-30))
    fill = bpy.data.objects.new("Fill", bpy.data.lights.new("Fill", "AREA"))
    fill.data.energy = 120
    fill.data.size = 2.0
    fill.location = (-2.0, -2.0, 1.6)
    _look_at(fill, (0, 0, 0.7))
    floor_me = bpy.data.meshes.new("Floor")
    floor_me.from_pydata([(-6, -6, 0), (6, -6, 0), (6, 6, 0), (-6, 6, 0)], [], [(0, 1, 2, 3)])
    floor = bpy.data.objects.new("Floor", floor_me)
    fm = bpy.data.materials.new("FloorMat")
    fm.use_nodes = True
    fm.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.75, 0.76, 0.78, 1)
    floor_me.materials.append(fm)
    cam = bpy.data.objects.new("Camera", bpy.data.cameras.new("Camera"))
    cam.data.lens = 50
    for o in (sun, fill, floor, cam):
        scene.collection.objects.link(o)
    scene.camera = cam
    return scene, cam


def _framing(scene, cam, parts):
    """Return the min/max normalised screen coords of every part's bbox corners (0..1 = in frame)."""
    dg = bpy.context.evaluated_depsgraph_get()
    xs, ys = [], []
    for o in parts:
        ev = o.evaluated_get(dg)
        for corner in ev.bound_box:
            p = world_to_camera_view(scene, cam, ev.matrix_world @ Vector(corner))
            xs.append(p.x)
            ys.append(p.y)
    return min(xs), max(xs), min(ys), max(ys)


def _bbox(parts):
    """Compute world-space bounding box of all parts, accounting for drawn pose/extent."""
    pts = [o.matrix_world @ v.co for o in parts for v in o.data.vertices]
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    # Expand by 10% margin on all axes for safety
    size = hi - lo
    margin = size * 0.10
    return lo - margin, hi + margin, (lo + hi) / 2, size


def _compute_camera(parts, scene, cam, view):
    """Set up camera for a view using camera_fit_coords.

    1. Position camera in desired direction
    2. Use _look_at to orient towards object center
    3. Call camera_fit_coords with lens*1.1.25 margin
    4. Apply result with co, _ = cam.camera_fit_coords(dg, coords)
    5. Restore lens
    """
    dg = bpy.context.evaluated_depsgraph_get()

    # Get bounding box for center calculation
    lo, hi, center, size = _bbox(parts)

    # Build coords list: collect vertices, displaced 0.35m in -Y for drawer objects
    # Format: flat list of floats [x0, y0, z0, x1, y1, z1, ...]
    coords = []
    for o in parts:
        ev = o.evaluated_get(dg)
        for v in ev.data.vertices:
            p = ev.matrix_world @ v.co
            # For drawer parts, also add vertices displaced 0.35m in -Y
            # (drawer open position)
            if "Drawer" in o.name:
                p_open = Vector((p.x, p.y - 0.35, p.z))
                # Add both positions
                coords.extend([p.x, p.y, p.z, p_open.x, p_open.y, p_open.z])
            else:
                coords.extend([p.x, p.y, p.z])

    # Store original lens
    orig_lens = cam.data.lens
    # Temporarily increase lens to get 10% margin
    cam.data.lens = orig_lens * 1.25

    # Point camera based on view direction
    if view == "front":
        # Front: from -Y looking at +Y (camera in front)
        cam.location = (0, -2.0, 0.8)
        _look_at(cam, center)
    elif view == "three-quarter":
        # Three-quarter: from right-rear looking left-forward
        cam.location = (1.5, -1.5, 1.0)
        _look_at(cam, center)
    elif view == "back":
        # Back: from +Y looking at -Y (camera behind)
        cam.location = (0, 2.0, 0.8)
        _look_at(cam, center)
    else:
        return None

    bpy.context.view_layer.update()

    # Fit camera to coords - returns (location_vector, ortho_scale)
    co, _ = cam.camera_fit_coords(dg, coords)
    cam.location = co

    # Restore original lens
    cam.data.lens = orig_lens

    return coords


def _fit(scene, cam, parts, direction):
    """Fit camera for mansion_* models using iterative approach.

    direction: tuple (dx, dy, dz) - direction from center to camera
    """
    pts = []
    for o in parts:
        for v in o.data.vertices:
            p = o.matrix_world @ v.co
            pts.append(p)
            if o.name.startswith("Drawer_"):
                pts.append(p + Vector((0, -0.35, 0)))
    center = Vector([(min(c) + max(c)) / 2 for c in zip(*pts)])
    size = Vector([max(c) - min(c) for c in zip(*pts)])
    d = Vector(direction).normalized()
    dist = size.length
    for _ in range(60):
        cam.location = center + d * dist
        _look_at(cam, center)
        bpy.context.view_layer.update()
        ndc = [world_to_camera_view(scene, cam, p) for p in pts]
        if all(0.1 <= c.x <= 0.9 and 0.1 <= c.y <= 0.9 and c.z > 0 for c in ndc):
            return
        dist *= 1.08
    raise SystemExit("could not frame model")


def render_previews(parts, out_dir, slug, model_type=None):
    scene, cam = _setup_scene()

    # Check if this is a mansion_* model type
    is_mansion = model_type and model_type.startswith("mansion_") if model_type else False

    # View directions for mansion models (direction from center to camera)
    mansion_directions = {
        "front": (0, -1.5, 0.2),
        "three-quarter": (1.2, -1.2, 0.3),
        "back": (0, 1.5, 0.2),
    }

    results = []
    for view in ("front", "three-quarter", "back"):
        if is_mansion:
            # Use iterative fit for mansion models
            _fit(scene, cam, parts, mansion_directions[view])
        else:
            # Use camera_fit_coords for other models
            _compute_camera(parts, scene, cam, view)

        bpy.context.view_layer.update()
        x0, x1, y0, y1 = _framing(scene, cam, parts)
        in_frame = x0 > 0.01 and x1 < 0.99 and y0 > 0.01 and y1 < 0.99
        if not in_frame:
            raise SystemExit(f"Preview '{view}' would clip the model: x={x0:.3f}..{x1:.3f} y={y0:.3f}..{y1:.3f}")
        path = os.path.abspath(os.path.join(out_dir, f"{slug}-{view}.png"))
        scene.render.filepath = path
        bpy.ops.render.render(write_still=True)
        if not os.path.isfile(path) or os.path.getsize(path) < 10_000:
            raise SystemExit(f"Preview render failed or is suspiciously small: {path}")
        results.append({"view": view, "file": os.path.basename(path),
                        "frame_extent": [round(v, 3) for v in (x0, x1, y0, y1)]})
    return results