# Structural GLB inspection

## Read-only inventory

```bash
python3 scripts/inspect_glb.py asset.glb --self-contained --require-skin --require-animation
```

The dependency-free inspector reads GLB 2.0 binary header and bounded JSON, inventories meshes, skins/joints, animations/channels, resources and extensions, and checks basic index/buffer bounds and requested features. It never loads external URIs or full binary payload. Drop skin/animation requirements for static props. Its pass is not Khronos schema validation, mesh quality, rig functionality, IK, visual appearance, or 3D reconstruction. For complete validation use the separately installed [Khronos validator](https://github.com/KhronosGroup/glTF-Validator). For visual preview open the approved self-contained GLB in your existing local Blender or viewer.
