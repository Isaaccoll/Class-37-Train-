# BR Class 37 – OpenGL

A BR Class 37 (English Electric Type 3) running round a looped test track, written in Python with pygame (window and input) and PyOpenGL (fixed-function OpenGL 2.x). Everything is generated in code: no model or texture files are needed.

## Quick start

Requires Python 3.8+ and a GPU/driver with OpenGL 2.x.

    pip install -r requirements.txt
    python class37.py

On Windows you can double-click `run.bat`, which installs the requirements and starts the program. Extra arguments are passed through, e.g. `run.bat --speed 50`.

## Controls

| Input | Action |
|---|---|
| Up / Down (or W / S) | Target speed +/- 5 mph (maximum 80 mph) |
| Space | Stop / resume |
| 1 | Orbit camera (drag with left mouse button to rotate, wheel to zoom) |
| 2 | Platform camera |
| 3 | Chase camera |
| 4 | Nose camera |
| 5 | Lineside camera on the curve |
| H | Show / hide on-screen text |
| P | Save a screenshot (`class37_YYYYMMDD_HHMMSS.png`) |
| F11 | Toggle fullscreen |
| Esc | Quit |

## Command-line options

| Option | Default | Meaning |
|---|---|---|
| `--width`, `--height` | 1280, 720 | Window size |
| `--speed MPH` | 30 | Initial target speed |
| `--number "37 025"` | `37 227` | Running number shown on the body sides |
| `--camera 1-5` | 1 | Starting camera |
| `--frames N`, `--shot FILE` | off | Render N frames, save a screenshot and exit (for testing, works headless) |

## What is modelled

- **Locomotive:** Co-Co layout, 18.74 m over buffers, 3.9 m high, BR blue with yellow ends. It has a nose door, two windscreens, side louvres, cab doors and steps, a double-arrow logo and running number, roof fan grilles and exhaust stack, buffers, drawhook and buffer beam, and lamps (white at the leading end, red at the trailing end).
- **Running gear:** both bogies are placed on the track independently (bogie centres 11 m apart), so the body swings across the curves. The six wheels turn at the correct rate for the speed, with a little body bob and roll.
- **Track:** standard gauge (1435 mm) rails, sleepers and ballast around a loop of two 90 m straights joined by 45 m-radius curves.
- **Scene:** a platform with canopy and a "VULCAN FOUNDRY" name board, trees, hills, sky with sun and clouds, distance fog, and exhaust smoke that thickens when accelerating.

## Customising

All dimensions are in metres, with the origin at the railhead and +Y up. Constants near the top of `class37.py` control the layout (`L_STRAIGHT`, `RADIUS`, `BOGIE_HALF`, `AXLES`) and the colours (`BLUE`, `YELLOW`, `ROOF`, and so on). The locomotive is built in `build_body()`, `build_end()` and `build_side()`.

## Troubleshooting

- **`NullFunctionError` for a `glu...` function (Linux):** install the GLU library, e.g. `sudo apt install libglu1-mesa`.
- **Black window or no multisampling:** the program falls back to no anti-aliasing if multisampling is unavailable; update your graphics driver if the window stays black.
- **Slow on integrated/software rendering:** drop the window size with `--width 960 --height 540`.
