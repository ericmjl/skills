# /// script
# requires-python = ">=3.11"
# dependencies = ["trimesh>=4,<5", "scipy"]
# ///
"""Render a Gridfinity Rebuilt bin in millimetres."""
import argparse
from pathlib import Path
import shutil
import subprocess
import tempfile

import numpy as np
import trimesh


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("rows", "columns", "height"):
        parser.add_argument(name, type=int)
    args = parser.parse_args()
    rows, columns, height = args.rows, args.columns, args.height
    if not (1 <= rows <= 30 and 1 <= columns <= 30 and 2 <= height <= 42):
        parser.error("Use 1–30 rows and columns and 2–42 height units.")
    exe = shutil.which("openscad") or "/Applications/OpenSCAD.app/Contents/MacOS/OpenSCAD"
    if not Path(exe).is_file():
        parser.error("Install OpenSCAD or put openscad on PATH.")
    model = Path(__file__).resolve().parents[1] / "assets/gridfinity-rebuilt-bins.scad"
    output = Path.cwd() / f"gridfinity-{rows}x{columns}x{height}u.stl"
    settings = [
        f"gridy={rows}", f"gridx={columns}", f"gridz={height}",
        "gridz_define=0", "style_lip=0", "d_wall=0.95", "divx=1", "divy=1",
        "scoop=0", "style_tab=5", "refined_holes=true", "only_corners=false",
        "REFINED_HOLE_RADIUS=2.93", "MAGNET_HEIGHT=2.1", "enable_thumbscrew=false",
        "crush_ribs=false", "chamfer_holes=false",
    ]
    with tempfile.TemporaryDirectory(dir=output.parent) as folder:
        target = Path(folder) / output.name
        command = [exe, "--export-format", "binstl", "-o", str(target)]
        for setting in settings:
            command.extend(["-D", setting])
        subprocess.run([*command, str(model)], check=True)
        mesh = trimesh.load_mesh(target)
        expected = [42 * columns - 0.5, 42 * rows - 0.5, 7 * height + 3.55]
        if not mesh.is_volume or mesh.body_count != 1:
            parser.error("Expected a single closed solid. No STL saved.")
        if not np.allclose(mesh.extents, expected, atol=0.1):
            parser.error(f"Unexpected dimensions {mesh.extents}. No STL saved.")
        if output.exists() and output.read_bytes() != target.read_bytes():
            parser.error(f"{output} already exists. Run from a different directory.")
        target.replace(output)
        print(f"{output} — X/Y/Z {mesh.extents.round(2)} mm")


if __name__ == "__main__":
    main()
