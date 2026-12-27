# Model report: Wardrobe

**Validation: PASS** — 10/10 checks passed

| Property | Value |
|---|---|
| Generator | `mansion_wardrobe` v0.2.0 |
| Blender | 4.2.3 LTS |
| Pose | T-pose (verified) |
| Height | 2.1 m |
| Size (x, y, z) | [1.2, 0.625, 2.1] m |
| Mesh parts | 22 |
| Vertices / triangles (GLB) | 10140 / 11320 |
| Materials | Brass, TopWood, Wood, WoodInner |
| Rig | 5 bones, blended distance weights skinning |
| GLB size | 1081 KB |

## Checks

- ✅ `glb_exists_nonempty` out/wardrobe.glb
- ✅ `glb_structure_valid` 22 meshes, 10140 verts, 11320 tris
- ✅ `triangle_budget` 11320 tris (limit 12,000)
- ✅ `expected_parts_present` 14 parts
- ✅ `separate_drawers` found 2 drawer fronts (expected 2)
- ✅ `hollow_interior` found 2 drawer inners (expected 2)
- ✅ `embedded_textures` 0 parts missing textures
- ✅ `height_in_range` height 2.100m (expected 1.8-2.3m)
- ✅ `grounded` min z 0.0000m
- ✅ `interactive_parts_found` found: ['Door_L', 'Door_L_Bevel', 'Door_R', 'Door_R_Bevel', 'Drawer_01_Bevel', 'Drawer_01_Front', 'Drawer_01_Inner', 'Drawer_02_Bevel', 'Drawer_02_Front', 'Drawer_02_Inner', 'Handle_Door_L', 'Handle_Door_R']
