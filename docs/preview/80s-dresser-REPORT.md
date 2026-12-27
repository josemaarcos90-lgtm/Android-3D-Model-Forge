# Model report: 80s Dresser

**Validation: PASS** — 21/21 checks passed

| Property | Value |
|---|---|
| Generator | `mansion_dresser` v0.2.0 |
| Blender | 4.2.3 LTS |
| Pose | T-pose (verified) |
| Height | 1.2 m |
| Size (x, y, z) | [0.9, 0.5225, 1.2] m |
| Mesh parts | 32 |
| Vertices / triangles (GLB) | 11804 / 10524 |
| Materials | Brass, TopWood, Wood, WoodInner |
| Rig | 6 bones, blended distance weights skinning |
| GLB size | 1540 KB |

## Checks

- ✅ `glb_exists_nonempty` out/80s-dresser.glb
- ✅ `glb_structure_valid` 32 meshes, 11804 verts, 10524 tris
- ✅ `triangle_budget` 10524 tris (limit 12,000)
- ✅ `expected_parts_present` 32 parts
- ✅ `five_separate_drawers` found 5 drawer fronts (expected 5)
- ✅ `hollow_interior` found 5 drawer inners (expected 5)
- ✅ `embedded_textures` 0 parts missing textures
- ✅ `height_in_range` height 1.200m (expected 1.0-1.4m)
- ✅ `grounded` min z 0.0000m
- ✅ `interactive_parts_found` found: ['Drawer_01_Bevel', 'Drawer_01_Front', 'Drawer_01_Inner', 'Drawer_02_Bevel', 'Drawer_02_Front', 'Drawer_02_Inner', 'Drawer_03_Bevel', 'Drawer_03_Front', 'Drawer_03_Inner', 'Drawer_04_Bevel', 'Drawer_04_Front', 'Drawer_04_Inner', 'Drawer_05_Bevel', 'Drawer_05_Front', 'Drawer_05_Inner']
- ✅ `drawer_bones` found 5 (expected 5)
- ✅ `drawer_01_slide_0_35m` 0.050m of the box still inside when open
- ✅ `drawer_01_front_visible` front y -0.250, carcass starts at -0.220
- ✅ `drawer_02_slide_0_35m` 0.050m of the box still inside when open
- ✅ `drawer_02_front_visible` front y -0.250, carcass starts at -0.220
- ✅ `drawer_03_slide_0_35m` 0.050m of the box still inside when open
- ✅ `drawer_03_front_visible` front y -0.250, carcass starts at -0.220
- ✅ `drawer_04_slide_0_35m` 0.050m of the box still inside when open
- ✅ `drawer_04_front_visible` front y -0.250, carcass starts at -0.220
- ✅ `drawer_05_slide_0_35m` 0.050m of the box still inside when open
- ✅ `drawer_05_front_visible` front y -0.250, carcass starts at -0.220
