from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import cv2

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from hotd_bot.config import Region
from hotd_bot.key_reader import KeyReader


def parse_region(raw: str) -> Region:
    parts = [int(p.strip()) for p in raw.split(",")]
    if len(parts) != 4:
        raise argparse.ArgumentTypeError("Region must be x,y,w,h")
    return Region(*parts)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Create digit OCR templates from a screenshot key-count region."
    )
    parser.add_argument("--image", required=True, help="Screenshot path.")
    parser.add_argument("--region", required=True, type=parse_region, help="x,y,w,h crop region in screenshot coordinates.")
    parser.add_argument("--value", required=True, help="Known numeric value shown in the region, e.g. 62.")
    parser.add_argument("--out", default=str(ROOT / "assets" / "digit_templates"), help="Output directory.")
    parser.add_argument("--threshold", type=int, default=160)
    parser.add_argument("--scale", type=int, default=4)
    args = parser.parse_args()

    if not args.value.isdigit():
        raise SystemExit("--value must contain digits only.")

    img = cv2.imread(args.image, cv2.IMREAD_COLOR)
    if img is None:
        raise SystemExit(f"Cannot read image: {args.image}")

    x, y, w, h = args.region.tuple()
    roi = img[y : y + h, x : x + w]
    gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
    _, binary = cv2.threshold(gray, args.threshold, 255, cv2.THRESH_BINARY)
    binary = cv2.resize(binary, None, fx=args.scale, fy=args.scale, interpolation=cv2.INTER_NEAREST)

    contours, _ = cv2.findContours(binary, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    boxes = []
    for c in contours:
        bx, by, bw, bh = cv2.boundingRect(c)
        if bh >= 20 and bw >= 2 and (bw * bh) >= 40:
            boxes.append((bx, by, bw, bh))
    boxes = KeyReader._merge_digit_boxes(sorted(boxes, key=lambda b: b[0]))

    if len(boxes) != len(args.value):
        debug = ROOT / "screenshots" / f"digit_calibration_failed_{int(time.time())}.png"
        debug.parent.mkdir(parents=True, exist_ok=True)
        cv2.imwrite(str(debug), binary)
        raise SystemExit(
            f"Detected {len(boxes)} digit boxes, expected {len(args.value)}. "
            f"Adjust --region/--threshold. Debug: {debug}"
        )

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d_%H%M%S")
    for idx, (digit, box) in enumerate(zip(args.value, boxes), 1):
        bx, by, bw, bh = box
        digit_img = binary[max(0, by - 2) : by + bh + 2, max(0, bx - 2) : bx + bw + 2]
        prepared = KeyReader._prepare_digit(digit_img)
        path = out / f"{digit}_{stamp}_{idx}.png"
        cv2.imwrite(str(path), prepared)
        print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
