"""Runtime configuration, read once from environment variables."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _float(name: str, default: float) -> float:
    return float(os.environ.get(name, default))


def _int(name: str, default: int) -> int:
    return int(os.environ.get(name, default))


# Cosine similarity needed to call two faces the same person (0..1).
# Higher = stricter: fewer wrong matches, more NOT_FOUND.
MATCH_THRESHOLD = _float("FACE_MATCH_THRESHOLD", 0.40)

# /identify lists every user scoring at or above the threshold, best first,
# up to this many.
MAX_MATCHES = _int("FACE_MAX_MATCHES", 5)

# Minimum detector confidence for something to count as a face.
DETECT_SCORE = _float("FACE_DETECT_SCORE", 0.80)

# Smallest face (pixels, shorter side of the face box) accepted for enrolment.
MIN_FACE_SIZE = _int("FACE_MIN_SIZE", 60)

# /identify uses the largest face. If a second face is at least this fraction
# of its area, the picture is ambiguous and is answered with MULTIPLE_FACES.
AMBIGUOUS_FACE_RATIO = _float("FACE_AMBIGUOUS_RATIO", 0.5)

# Uploads larger than this are rejected.
MAX_IMAGE_BYTES = _int("FACE_MAX_IMAGE_BYTES", 8 * 1024 * 1024)

# Images are shrunk so the longer side is at most this before detection.
MAX_IMAGE_SIDE = _int("FACE_MAX_IMAGE_SIDE", 1280)

DB_PATH = Path(os.environ.get("FACE_DB_PATH", ROOT / "data" / "faces.db"))
MODEL_DIR = Path(os.environ.get("FACE_MODEL_DIR", ROOT / "models"))

# Optional shared key. When set, mutating and identify endpoints require it.
FACE_API_KEY = os.environ.get("FACE_API_KEY")

# Serves a webcam test page at /demo. Turn off in production.
ENABLE_DEMO = os.environ.get("FACE_ENABLE_DEMO", "0") == "1"

# Optional liveness check that /identify runs before matching, written as
# "package.module:function". See "Adding a liveness check" in the README.
LIVENESS_HOOK = os.environ.get("FACE_LIVENESS_HOOK", "").strip() or None

DETECTOR_MODEL = "face_detection_yunet_2023mar.onnx"
RECOGNIZER_MODEL = "face_recognition_sface_2021dec.onnx"
