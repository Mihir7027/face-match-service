"""Face detection (YuNet) and embedding extraction (SFace) on CPU via OpenCV."""
import threading
from dataclasses import dataclass
from typing import List

import cv2
import numpy as np

from . import config


class ImageError(ValueError):
    """The upload could not be decoded as an image."""


@dataclass
class Face:
    embedding: np.ndarray  # L2-normalised float32 vector
    width: int  # face box size in the original image, pixels
    height: int
    score: float  # detector confidence


class FaceEngine:
    def __init__(self) -> None:
        detector_path = config.MODEL_DIR / config.DETECTOR_MODEL
        recognizer_path = config.MODEL_DIR / config.RECOGNIZER_MODEL
        for path in (detector_path, recognizer_path):
            if not path.exists():
                raise RuntimeError(
                    f"Model file missing: {path}. Run: python scripts/download_models.py"
                )
        self._detector = cv2.FaceDetectorYN.create(
            str(detector_path), "", (320, 320), config.DETECT_SCORE, 0.3, 5000
        )
        self._recognizer = cv2.FaceRecognizerSF.create(str(recognizer_path), "")
        # OpenCV model objects are not safe to call from several threads at once.
        self._lock = threading.Lock()

    @property
    def model_id(self) -> str:
        return config.RECOGNIZER_MODEL

    def faces(self, data: bytes) -> List[Face]:
        """Return every face in the image, largest first."""
        image = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
        if image is None:
            raise ImageError("not a readable image")

        height, width = image.shape[:2]
        scale = config.MAX_IMAGE_SIDE / max(height, width)
        if scale < 1:
            image = cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
            height, width = image.shape[:2]
        else:
            scale = 1.0

        found: List[Face] = []
        with self._lock:
            self._detector.setInputSize((width, height))
            _, rows = self._detector.detect(image)
            for row in rows if rows is not None else []:
                aligned = self._recognizer.alignCrop(image, row)
                vector = self._recognizer.feature(aligned).flatten().astype(np.float32)
                norm = float(np.linalg.norm(vector))
                if norm == 0:
                    continue
                found.append(
                    Face(
                        embedding=vector / norm,
                        width=int(row[2] / scale),
                        height=int(row[3] / scale),
                        score=float(row[14]),
                    )
                )
        found.sort(key=lambda f: f.width * f.height, reverse=True)
        return found
