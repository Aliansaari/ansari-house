# Ansari House

Concept house designs for a 20 × 25 ft plot (stilt parking + 2 floors + roof), joined to the existing house behind it through doors in the stair lobby.

**Live site:** https://aliansaari.github.io/ansari-house/

| File | What it is |
|---|---|
| `index.html` | Start page linking both designs |
| `ansari-house.html` | Latest design: 3 bedrooms, each with an attached bath; 3D model, cutaway plans, evening lighting |
| `jaali-house.html` | Earlier design: 2 bedrooms + study, jaali and louver front |

## How the 3D model works

Each page is a single HTML file. The 3D house is built in code with [three.js](https://threejs.org) (r128, loaded from a CDN), so there are no separate model files.

- **House layout** (rooms, walls, doors, windows, furniture) is the `FLOORS` list near the top of the first `<script>` block. Units are feet; `x` runs left to right facing the house from the road, `y` runs from the road (0) to the back wall (25).
- **Floor heights** are set by `H` (3.0 m floor to floor) and `G0` (stilt floor level).
- **Front elevation features** (stone column, window frames, balcony frame, lights) are in the "front elevation features" block of the second `<script>`.
- The 2D plans, code-check table, door/window schedule and area schedule are all calculated from the same `FLOORS` data, so changing a room updates everything.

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
