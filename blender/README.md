# Ansari House: Blender renders

`build_house.py` builds the whole house (plan in feet, heights in metres) and renders one view.

```
blender -b -P build_house.py -- --view front --engine cycles --res 1200x1600 --samples 128 --out ../renders/front.png
```

| Option | What it does |
|---|---|
| `--view` | `front`, `front_evening`, `street`, `aerial`, `living`, `bedroom`, `cut_stilt`, `cut_first`, `cut_second` |
| `--engine` | `cycles` (photo-real, slower) or `eevee` (fast preview) |
| `--samples` | Cycles samples (128 outside, 192 inside is a good balance on CPU) |
| `--car path` | Put your own car model (.glb, .gltf, .fbx or .obj, real-world size) in the parking instead of the built-in car |
| `--exposure`, `--hdri`, `--hdri-rot` | Brightness, sky brightness and sky rotation |
| `--save file.blend` | Also save the scene so you can open it in Blender |

## Assets

`assets/` holds free CC0 assets from [Poly Haven](https://polyhaven.com) (no attribution needed):

- Models (glTF, 1k): lounge chair, arm chair, dining chairs, round coffee table, wooden TV cabinet, ceiling fans, pendant lamp, side tables, plants, vase, picture frame, cushions
- Textures (2k): plaster, grey plaster, stacked stone, marble floor, laminate floor, anti-skid tiles, oak and walnut veneer, deck wood, granite, asphalt, pavers, concrete, linen
- Skies (HDRI, 2k): partly cloudy day and dusk

`assets/car/CarConcept.glb` is the car in the parking: "Car Concept" from the [Khronos glTF Sample Assets](https://github.com/KhronosGroup/glTF-Sample-Assets/tree/main/Models/CarConcept), licensed [CC-BY 4.0](https://creativecommons.org/licenses/by/4.0/) (based on a public-domain model by Unity Fan). Use `--car path` for a different car, or `--car none` for the simple built-in one.

If `assets/` is missing, the script falls back to its simple built-in shapes and materials.
