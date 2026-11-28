"""Download the face detection and recognition models into ./models.

Both come from the OpenCV Model Zoo and are licensed for commercial use
(YuNet: MIT, SFace: Apache-2.0).

    python scripts/download_models.py
"""
import hashlib
import sys
import urllib.request
from pathlib import Path

BASE = "https://github.com/opencv/opencv_zoo/raw/main/models"
MODELS = {
    "face_detection_yunet_2023mar.onnx": (
        f"{BASE}/face_detection_yunet/face_detection_yunet_2023mar.onnx",
        "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4",
    ),
    "face_recognition_sface_2021dec.onnx": (
        f"{BASE}/face_recognition_sface/face_recognition_sface_2021dec.onnx",
        "0ba9fbfa01b5270c96627c4ef784da859931e02f04419c829e83484087c34e79",
    ),
}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> int:
    target = Path(__file__).resolve().parent.parent / "models"
    target.mkdir(exist_ok=True)
    for name, (url, expected) in MODELS.items():
        path = target / name
        if not path.exists():
            print(f"downloading {name} ...")
            tmp = path.with_suffix(".part")
            urllib.request.urlretrieve(url, tmp)
            tmp.rename(path)
        actual = sha256(path)
        if expected and actual != expected:
            print(f"CHECKSUM MISMATCH for {name}: got {actual}", file=sys.stderr)
            path.unlink()
            return 1
        print(f"ok  {name}  {path.stat().st_size} bytes  sha256={actual}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
