"""'mansion_dresser' generator: American 80s dresser (cômoda americana).
Follows mansion-asset-forge specification:
- Realism: Dark wood with brass hardware, beveled edges, worn textures.
- Interactive parts: 5 sliding drawers (Drawer_01-05_Front, Drawer_01-05_Inner).
- Dimensions: 1.2m height, 0.50m width, 0.90m depth.
- Optimized for mobile (Godot 4), < 12k triangles.
- Drawer slide: 0.35m travel, stops before crossing the carcaça.
- Bordered top (moldura), turned legs, brass handles, beveled edges.
"""
import math
import bpy
from mathutils import Vector

def bones():
    """Define bone structure for animated drawer parts with 0.35m slide travel.

    Bones are positioned at the center of each drawer, with Z pointing up.
    Drawers slide along Y axis (towards/away from the front).
    Bone head is at initial (closed) position, tail points to open position.
    """
    slide_dist = 0.35  # 0.35m slide travel
    # Bones positioned at center of each drawer in stacked arrangement
    drawer_y = -0.175  # Center Y position for drawers (front half of dresser)

    return [
        ("root", (0, 0, 0), (0, 0, 0.10), None),
        ("drawer_01", (0, drawer_y, 0.25), (0, drawer_y - slide_dist, 0.25), "root"),
        ("drawer_02", (0, drawer_y, 0.18), (0, drawer_y - slide_dist, 0.18), "root"),
        ("drawer_03", (0, drawer_y, 0.11), (0, drawer_y - slide_dist, 0.11), "root"),
        ("drawer_04", (0, drawer_y, 0.04), (0, drawer_y - slide_dist, 0.04), "root"),
        ("drawer_05", (0, drawer_y, 0.03), (0, drawer_y - slide_dist, 0.03), "root"),
    ]

def build(a, material, part):
    """Build the dresser geometry using the part helper.

    Dimensions: 1.20m (H) × 0.50m (W) × 0.90m (D)

    Design:
    - Classic 80s American dresser with turned legs
    - 5 horizontal drawers stacked vertically (front-faced, sliding forward 0.35m)
    - Bordered top (moldura)
    - Dark wood with brass handles
    - 0.35m drawer slide travel, stops before crossing the frame
    """
    # Materials - following 80s American mansion style with ORM textures
    wood_mat = material("Wood", "#5D4037", 0.85)      # Dark Walnut / Mahogany
    wood_inner = material("WoodInner", "#4A321F", 0.9)  # Darker interior
    brass_mat = material("Brass", "#C5A059", 0.25)    # Polished brass handles
    top_mat = material("TopWood", "#3E2723", 0.75)     # Darker top with border

    parts = []

    H, W, D = 1.20, 0.50, 0.90  # Overall: height, width, depth
    frame_thick = 0.05  # Frame thickness
    drawer_h = 0.08     # Each drawer height ~8cm
    drawer_gap = 0.015  # Gap between drawers
    slide_dist = 0.35   # 0.35m slide travel

    # Drawer depth calculation: need space for 0.35m slide + frame thickness
    # Drawer sits ~0.12m deep inside, plus 0.35m slide = ~0.47m total depth needed
    # With 0.90m total depth, we have room
    drawer_depth = 0.12  # Depth of drawer front (inside the frame)
    drawer_y_center = -D/2 + frame_thick + drawer_depth  # Y center of drawer in closed position

    # 1. Main body / cabinet box (outer frame)
    body = part("MainBody", "cube", (W, D, H), (0, 0, H/2), wood_mat, "",
                bevel=0.01, subsurf=1)
    parts.append(body)

    # 2. Top surface with border (tampo moldurado)
    # Inner top: slightly smaller than outer for border effect
    top_inner = part("TopInner", "cube", (W - 2*frame_thick, D - 2*frame_thick, 0.04),
                     (0, 0, H - 0.04), top_mat, "", bevel=0.008, subsurf=1)
    parts.append(top_inner)

    # Top border - 4 sides (frame)
    border_h = 0.025  # Border height
    # Front/back borders
    front_border = part("TopFrontBorder", "cube", (W - 2*frame_thick, frame_thick, border_h),
                        (0, -D/2 + frame_thick/2, H - border_h), top_mat, "", bevel=0.003)
    back_border = part("TopBackBorder", "cube", (W - 2*frame_thick, frame_thick, border_h),
                       (0, D/2 - frame_thick/2, H - border_h), top_mat, "", bevel=0.003)
    parts.extend([front_border, back_border])

    # Left/right borders
    left_border = part("TopLeftBorder", "cube", (frame_thick, D - 2*frame_thick, border_h),
                       (-W/2 + frame_thick/2, 0, H - border_h), top_mat, "", bevel=0.003)
    right_border = part("TopRightBorder", "cube", (frame_thick, D - 2*frame_thick, border_h),
                        (W/2 - frame_thick/2, 0, H - border_h), top_mat, "", bevel=0.003)
    parts.extend([left_border, right_border])

    # 3. Turned legs (pés torneados) - classic 80s style
    # Reduced segments from 16 to 8 to lower triangle count
    leg_sz_x, leg_sz_y, leg_h = 0.04, 0.03, 0.22
    for sx in (1, -1):
        for sy in (1, -1):
            lx = sx * (W/2 - 0.035)
            ly = sy * (D/2 - 0.035)
            leg = part(f"Leg_{sx}_{sy}", "cyl", (leg_sz_x, leg_sz_y, leg_h),
                       (lx, ly, leg_h/2), wood_mat, "", taper=0.85, bevel=0.003, segments=8)
            parts.append(leg)

    # 4. Five drawers - arranged vertically
    # Drawer position: stacked in the front-right area (left side stacked vertically)
    # Each drawer slides 0.35m forward (negative Y direction)
    # Drawer front width (matches frame interior, slightly proud)
    drawer_front_w = W - 2*frame_thick - 0.06

    # Calculate drawer Z positions - stacked vertically near the front
    total_drawer_area = 5 * drawer_h + 4 * drawer_gap
    start_z = H - 0.10  # Start near top
    end_z = 0.20        # Leave room at bottom for base

    drawer_positions = []
    for i in range(5):
        z_pos = start_z - i * (drawer_h + drawer_gap)
        drawer_positions.append(z_pos)

    # 5. Five drawers with fronts, interiors, and handles
    for i, z_pos in enumerate(drawer_positions, 1):
        # Drawer front (visible part, proud slightly from the frame)
        drawer_front = part(f"Drawer_{i:02d}_Front", "cube",
                           (drawer_front_w, drawer_depth, drawer_h),
                           (0, drawer_y_center, z_pos),
                           wood_mat, f"drawer_{i:02d}", bevel=0.004)
        parts.append(drawer_front)

        # Drawer inner (cavity)
        drawer_inner = part(f"Drawer_{i:02d}_Inner", "cube",
                             (drawer_front_w - 0.015, drawer_depth - 0.01, drawer_h - 0.008),
                             (0, drawer_y_center - 0.003, z_pos + 0.004),
                             wood_inner, f"drawer_{i:02d}", bevel=0.002)
        parts.append(drawer_inner)

        # Brass handle (central on each drawer front, extends outward)
        # Reduced segments and removed subsurf to keep triangle count low
        handle = part(f"Handle_{i:02d}", "cube",
                      (0.07, 0.015, 0.025),
                      (0, drawer_y_center + 0.03, z_pos),
                      brass_mat, f"drawer_{i:02d}", bevel=0.003)
        parts.append(handle)

        # Beveled edge on drawer front bottom
        bevel_part = part(f"Drawer_{i:02d}_Bevel", "cube",
                         (drawer_front_w - 0.02, frame_thick, 0.006),
                         (0, drawer_y_center - drawer_depth/2 + frame_thick/2, z_pos - 0.003),
                         wood_mat, f"drawer_{i:02d}")
        parts.append(bevel_part)

    # 6. Frame details - back wall with cutout for drawer fronts
    back_wall = part("BackWall", "cube",
                     (W/2 - frame_thick, frame_thick + 0.02, H - 0.06),
                     (0, D/2 - frame_thick/2, 0.03),
                     wood_inner, "", bevel=0.003)
    parts.append(back_wall)

    # Bottom shelf (open storage)
    bottom_shelf = part("BottomShelf", "cube",
                        (W - 2*frame_thick, D - 2*frame_thick - 0.08, frame_thick),
                        (0, 0, frame_thick),
                        wood_inner, "", bevel=0.002)
    parts.append(bottom_shelf)

    # Set bone assignments for sliding drawers
    for i in range(1, 6):
        bone_name = f"drawer_{i:02d}"
        for obj in parts:
            if f"Drawer_{i:02d}_" in obj.name or f"Handle_{i:02d}" in obj.name:
                obj["bone"] = bone_name
            else:
                obj["bone"] = ""

    return parts