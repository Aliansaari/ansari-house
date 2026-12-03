# Ansari House

Concept house design for a 15 × 30 ft plot (15 ft frontage, 30 ft deep; stilt parking + 2 floors + roof floor), joined to the existing house behind it through doors in the stair lobby.

**Live site:** https://aliansaari.github.io/ansari-house/

| File | What it is |
|---|---|
| `index.html` | Start page linking both designs |
| `tour.html` | Realistic 360° walk-through: Cycles panoramas of each room (`renders/tour/p_*.jpg`) and a 30-frame outside turntable (`t00`–`t29`) |
| `photos.html` | Realistic photos (Blender Cycles renders) of the latest design, outside and every room |
| `ansari-house.html` | Latest design for 15 × 30: 2 bedrooms, private kitchen, stair sky court, link on the left, open roof; 3D model, cutaway plans, evening lighting |
| `jaali-house.html` | Older concept for the earlier (wrong) 20 × 25 size, kept for reference |

## How the 3D model works

Each page is a single HTML file. The 3D house is built in code with [three.js](https://threejs.org) (r128, loaded from a CDN), so there are no separate model files.

- **House layout** (rooms, walls, doors, windows, furniture) is the `FLOORS` list near the top of the first `<script>` block. Units are feet; `x` runs left to right facing the house from the road, `y` runs from the road (0) to the back wall (30). The plot is 15 ft wide (`x` 0 to 15).
- **Floor heights** are set by `H` (3.0 m floor to floor) and `G0` (stilt floor level).
- **Front elevation features** (stone column, window frames, balcony frame, lights) are in the "front elevation features" block of the second `<script>`.
- The 2D plans, code-check table, door/window schedule and area schedule are all calculated from the same `FLOORS` data, so changing a room updates everything.

## How the photos are made

`renders/source/build.py` rebuilds the same house in [Blender](https://www.blender.org) from `renders/source/house.json` (the `FLOORS` data exported from `ansari-house.html` as `window.HOUSE`), adds detailed furniture, the car and materials, and renders each view with Cycles:

```
pip install bpy            # Blender as a Python module
cd renders/source
python3 build.py front living kitchen --res 1440 900 --samples 96   # writes out/<view>.jpg
```

Tour: `python3 build.py p_living p_kitchen --res 2048 1024 --samples 48` renders 360° panoramas; `python3 build.py turn30 --res 1200 750 --samples 40` renders the outside turntable.

Views: front, dusk, car, living, kitchen, master, bed2, bath, stair2, roof, aerial. After changing the plan, export `window.HOUSE` again to `house.json` and re-render.

## Editing from another computer

```
git clone https://github.com/Aliansaari/ansari-house.git
cd ansari-house
```

Open the HTML file in a browser to view it, edit it in any text editor, then:

```
git add .
git commit -m "Describe your change"
git push
```

The live site updates about a minute after each push.

## Before building

This is a concept design. It still needs a soil test, a structural engineer's design, and approval drawings from a licensed architect for local bylaws.
