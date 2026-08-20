#!/usr/bin/env python3
# Provenance: adapted from patterns in nuthatch by Julen Gamboa.
# Source repository: https://github.com/evoclock/nuthatch

"""Wrap the rendered D2 SVG in a self-contained HTML document."""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import shutil
import subprocess


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", default="docs/architecture/graph_kb_demo.d2")
    parser.add_argument("--svg", default="docs/architecture/graph_kb_demo.svg")
    parser.add_argument("--output", default="docs/architecture/graph_kb_demo.html")
    parser.add_argument("--d2-bin", default=os.environ.get("D2_BIN", "d2"))
    args = parser.parse_args()
    source = Path(args.source)
    svg_path = Path(args.svg)
    d2_bin = shutil.which(args.d2_bin)
    if d2_bin:
        subprocess.run(
            [d2_bin, "--layout=elk", str(source), str(svg_path)],
            check=True,
        )
    elif not svg_path.exists():
        raise SystemExit(f"D2 executable not found and SVG does not exist: {svg_path}")
    svg = svg_path.read_text(encoding="utf-8")
    html = f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <title>Public DfE GraphRAG — modules and flows</title>
  <style>html,body{{margin:0;background:#0f141a;min-height:100%;}}body{{display:flex;justify-content:center;align-items:flex-start;padding:18px;box-sizing:border-box;}}svg{{width:100%;height:auto;max-height:calc(100vh - 36px);}}</style>
</head>
<body>
{svg}
</body>
</html>
"""
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(html, encoding="utf-8")
    print(f"Architecture HTML written: {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
