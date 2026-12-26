# Model report: Nightstand

**Validation: PASS** — 7/7 checks passed

| Property | Value |
|---|---|
| Generator | `mansion_nightstand` v0.2.0 |
| Blender | 4.2.3 LTS |
| Pose | T-pose (verified) |
| Height | 0.5999 m |
| Size (x, y, z) | [0.5398, 0.4848, 0.5999] m |
| Mesh parts | 9 |
| Vertices / triangles (GLB) | 2118 / 4200 |
| Materials | Brass, TopWood, Wood, WoodInner |
| Rig | 2 bones, blended distance weights skinning |
| GLB size | 108 KB |

## Checks

- ✅ `glb_exists_nonempty` out/nightstand.glb
- ✅ `glb_structure_valid` 9 meshes, 2118 verts, 4200 tris
- ✅ `triangle_budget` 4200 tris (limit 12,000)
- ✅ `expected_parts_present` 5 parts
- ✅ `height_in_range` height 0.600m (expected 0.5-0.7m)
- ✅ `grounded` min z 0.0000m
- ✅ `interactive_parts_found` found: ['Drawer_Front']
