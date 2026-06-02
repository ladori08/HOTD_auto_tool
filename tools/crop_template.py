from __future__ import annotations

import argparse
from pathlib import Path

import cv2


def main() -> int:
    parser = argparse.ArgumentParser(description="Crop a template from an image.")
    parser.add_argument("--image", required=True)
    parser.add_argument("--region", required=True, help="x,y,w,h")
    parser.add_argument("--out", required=True)
    args = parser.parse_args()

    img = cv2.imread(args.image, cv2.IMREAD_COLOR)
    if img is None:
        raise SystemExit(f"Cannot read image: {args.image}")
    x, y, w, h = [int(v.strip()) for v in args.region.split(",")]
    crop = img[y : y + h, x : x + w]
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    if not cv2.imwrite(str(out), crop):
        raise SystemExit(f"Cannot write: {out}")
    print(out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
