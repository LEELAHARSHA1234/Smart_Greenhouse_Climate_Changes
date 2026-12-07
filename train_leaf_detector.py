"""
Train a YOLOv8 detector from the bundled 200-image YOLO dataset.
IMPORTANT: class IDs are preserved as class_0/class_1 because source class meanings
were not supplied. This trains object detection, NOT a plant disease diagnosis model.
Run only after an administrator-approved PyTorch/Ultralytics installation works.
"""
from pathlib import Path
import argparse, random, shutil, sys

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "data" / "annotated_leaf_dataset"
OUT = ROOT / "data" / "yolo_leaf_training"
NAMES = {0: "class_0", 1: "class_1"}

def parse_label(path, image_path):
    rows = []
    for line_no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        parts = line.split()
        if len(parts) != 5:
            raise ValueError(f"{path.name}:{line_no}: expected 5 YOLO values")
        cls = int(parts[0])
        vals = [float(x) for x in parts[1:]]
        if cls not in NAMES or not all(0 <= x <= 1 for x in vals):
            raise ValueError(f"{path.name}:{line_no}: invalid class or normalized box")
        _, _, w, h = vals
        if w <= 0 or h <= 0:
            raise ValueError(f"{path.name}:{line_no}: box width/height must be > 0")
        rows.append(line)
    return rows

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--epochs", type=int, default=30)
    ap.add_argument("--imgsz", type=int, default=512)
    ap.add_argument("--batch", type=int, default=4)
    ap.add_argument("--device", default="cpu")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--weights", default="yolov8n.pt")
    args = ap.parse_args()
    if not SOURCE.exists():
        sys.exit(f"Dataset folder not found: {SOURCE}")
    pairs = []
    for img in sorted(SOURCE.glob("*")):
        if img.suffix.lower() not in {".jpg", ".jpeg", ".png"}:
            continue
        label = img.with_suffix(".txt")
        if not label.exists():
            raise SystemExit(f"Missing annotation for {img.name}")
        rows = parse_label(label, img)
        if rows:
            pairs.append((img, label, int(rows[0].split()[0])))
    if len(pairs) != 200:
        raise SystemExit(f"Expected 200 labelled images; found {len(pairs)}")
    rng = random.Random(args.seed)
    by_class = {c: [p for p in pairs if p[2] == c] for c in NAMES}
    if any(len(by_class[c]) < 3 for c in NAMES):
        raise SystemExit("Each class needs at least 3 images for train/val/test.")
    if OUT.exists():
        shutil.rmtree(OUT)
    for split in ("train", "val", "test"):
        for kind in ("images", "labels"):
            (OUT / kind / split).mkdir(parents=True, exist_ok=True)
    for cls, group in by_class.items():
        rng.shuffle(group)
        n = len(group)
        n_train = int(n * .70)
        n_val = int(n * .15)
        assignments = (
            [("train", p) for p in group[:n_train]] +
            [("val", p) for p in group[n_train:n_train+n_val]] +
            [("test", p) for p in group[n_train+n_val:]]
        )
        for split, (img, label, _) in assignments:
            shutil.copy2(img, OUT / "images" / split / img.name)
            shutil.copy2(label, OUT / "labels" / split / label.name)
    yaml_text = (
        f"path: {OUT.as_posix()}\n"
        "train: images/train\nval: images/val\ntest: images/test\n"
        "names:\n  0: class_0\n  1: class_1\n"
    )
    yaml_path = OUT / "dataset.yaml"
    yaml_path.write_text(yaml_text, encoding="utf-8")
    try:
        from ultralytics import YOLO
    except Exception as exc:
        raise SystemExit(
            "Training cannot start because Ultralytics/PyTorch could not load. "
            "This laptop previously blocked compiled PyTorch components. "
            "Ask the administrator to review/approve the official package. "
            f"Original error: {exc}"
        )
    model = YOLO(args.weights)
    model.train(data=str(yaml_path), epochs=args.epochs, imgsz=args.imgsz,
                batch=args.batch, device=args.device, workers=0, seed=args.seed,
                project=str(ROOT / "runs" / "leaf_detection"),
                name="greenhouse_leaf_model", exist_ok=True)
    best = ROOT / "runs" / "leaf_detection" / "greenhouse_leaf_model" / "weights" / "best.pt"
    if not best.is_file():
        raise SystemExit(f"Training ended but best.pt was not created: {best}")
    best_model = YOLO(str(best))
    metrics = best_model.val(data=str(yaml_path), split="test", imgsz=args.imgsz,
                             batch=args.batch, device=args.device, workers=0)
    print(f"Training finished. Best checkpoint: {best}")
    print(f"Held-out test metrics: {metrics.results_dict}")
    print("Class labels remain generic; this is not a disease diagnosis model.")

if __name__ == "__main__":
    main()
