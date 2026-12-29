---
name: gridfinity-bin
description: Generate printable STL files for Eric's standard stackable Gridfinity bins from rows, columns and height in 7 mm units. Use for one or several open bins.
license: MIT
---

## Usage

Read triples as rows × columns × height, matching Perplexing Labs. Ask for missing dimensions. Rows run along Y and columns along X. Use whole numbers (1–30 per side, 2–42 high). The bundled model cannot form the standard compartment at 1U. A 6U bin stacks at 42 mm and measures about 45.55 mm including the lip. Clarify whether a height in millimetres is a stacking pitch or an overall clearance before converting.

From the requested output directory (otherwise use a gridfinity folder in the working directory), run once per distinct size, using this skill's absolute path in place of SKILL_DIR.

```sh
uv run SKILL_DIR/scripts/bin.py 1 1 6
```

## Requirements

Use uv and OpenSCAD (tested with macOS OpenSCAD 2021.01).

## What it does

The script checks the closed solid and its dimensions. Return links to the STLs with measured X, Y and Z in mm. For repeated sizes give the slicer quantity. Leave slicing and printer settings to the user.

## How it works

The preset uses a 42 mm grid, regular stacking lip, 0.95 mm walls, one standard compartment, zero scoop and no label tab. Keep Gridfinity Refined slots on every foot, radius 2.93 mm, magnet height parameter 2.1 mm, thumbscrew off. Upstream subtracts 0.1 mm for retention.

The bundled [Gridfinity Rebuilt source](https://github.com/kennetek/gridfinity-rebuilt-openscad/tree/284f018eba0fe9452ef3fa492997726c6a25e57e) includes its MIT license in assets. The [Basic Bin settings](https://gridfinity.perplexinglabs.com/ui/gridfinity-rebuilt/0) use different names for some of the same options.
