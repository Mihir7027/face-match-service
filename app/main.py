"""HTTP API of the face-match service.

There is no authentication by default: the service is meant to listen on 127.0.0.1
and be called only by the backend running on the same server. Set FACE_API_KEY to
require a shared key on mutating and identify endpoints.

    POST   /enroll            register or replace a user's face
    POST   /identify          find which enrolled user(s) a captured image shows
    DELETE /faces/{user_id}   forget a user
    GET    /health            status, version and counts
"""
import logging
import re
import secrets
from contextlib import asynccontextmanager
from typing import Optional

from fastapi import Depends, FastAPI, File, Form, Header, Query, UploadFile
from fastapi.responses import FileResponse, JSONResponse

from . import __version__, config
from .engine import FaceEngine, ImageError
from .hooks import load_hook
from .store import FaceStore

NOT_FOUND = "NOT_FOUND"
NAME = re.compile(r"^[A-Za-z0-9_.:@-]{1,128}$")
log = logging.getLogger(__name__)


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str) -> None:
        self.status, self.code, self.message = status, code, message


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Loaded first, so a wrong FACE_LIVENESS_HOOK stops startup straight away.
    app.state.liveness = load_hook(config.LIVENESS_HOOK, "FACE_LIVENESS_HOOK")
    app.state.engine = FaceEngine()
    app.state.store = FaceStore(config.DB_PATH, app.state.engine.model_id)
    yield
    app.state.store.close()


app = FastAPI(title="Face Match Service", version=__version__, lifespan=lifespan)


@app.exception_handler(ApiError)
async def api_error_handler(_, exc: ApiError) -> JSONResponse:
    return JSONResponse(status_code=exc.status, content={"error": exc.code, "message": exc.message})


def require_api_key(x_api_key: Optional[str] = Header(default=None, alias="X-API-Key")) -> None:
    expected = config.FACE_API_KEY
    if not expected:
        return
    if x_api_key is None or not secrets.compare_digest(x_api_key, expected):
        raise ApiError(401, "UNAUTHORIZED", "missing or invalid X-API-Key header")


def check_name(value: str, field: str) -> str:
    if not NAME.match(value):
        raise ApiError(
            400, "INVALID_" + field.upper(),
            f"{field} must be 1-128 characters of letters, digits and _ . : @ -",
        )
    return value


async def read_image(upload: UploadFile) -> bytes:
    data = await upload.read(config.MAX_IMAGE_BYTES + 1)
    if len(data) > config.MAX_IMAGE_BYTES:
        raise ApiError(413, "IMAGE_TOO_LARGE", f"image exceeds {config.MAX_IMAGE_BYTES} bytes")
    if not data:
        raise ApiError(400, "INVALID_IMAGE", "image is empty")
    return data


def detect(data: bytes):
    try:
        return app.state.engine.faces(data)
    except ImageError:
        raise ApiError(400, "INVALID_IMAGE", "file is not a readable image (use JPEG, PNG or WebP)")


@app.get("/health")
def health():
    return {
        "status": "ok",
        "version": __version__,
        "model": app.state.engine.model_id,
        "threshold": config.MATCH_THRESHOLD,
        "collections": app.state.store.stats(),
    }


@app.post("/enroll", dependencies=[Depends(require_api_key)])
async def enroll(
    image: UploadFile = File(...),
    userId: str = Form(...),
    collection: str = Form("default"),
    replace: bool = Form(True),
):
    """Store the face in `image` for `userId`.

    With replace=true (default) the user's earlier faces are dropped, so this
    is safe to call again whenever the profile photo changes. With
    replace=false the face is added, which improves matching when you have
    several photos of the same person.
    """
    check_name(userId, "userId")
    check_name(collection, "collection")
    if userId == NOT_FOUND:
        raise ApiError(400, "INVALID_USERID", f"'{NOT_FOUND}' is reserved")

    faces = detect(await read_image(image))
    if not faces:
        raise ApiError(422, "NO_FACE", "no face found in the image")
    if len(faces) > 1:
        raise ApiError(422, "MULTIPLE_FACES", f"{len(faces)} faces found; enrol a photo with one person")
    face = faces[0]
    if min(face.width, face.height) < config.MIN_FACE_SIZE:
        raise ApiError(
            422, "FACE_TOO_SMALL",
            f"face is {face.width}x{face.height}px; at least {config.MIN_FACE_SIZE}px is needed",
        )

    count = app.state.store.enroll(collection, userId, face.embedding, replace)
    return {"userId": userId, "collection": collection, "faces": count}


def no_match(reason: str, faces_detected: int, score: Optional[float] = None) -> dict:
    return {"userId": NOT_FOUND, "matched": False, "score": score, "reason": reason,
            "facesDetected": faces_detected, "matches": []}


@app.post("/identify", dependencies=[Depends(require_api_key)])
async def identify(
    image: UploadFile = File(...),
    collection: str = Form("default"),
):
    """Return the enrolled users shown in `image`, or userId "NOT_FOUND".

    `matches` lists every user whose score reaches the threshold, best first
    (at most FACE_MAX_MATCHES). `userId` and `score` are the first entry of
    that list. When `matches` has more than one entry, several enrolled users
    look like the person in the picture and the caller should let a human
    choose.

    Always answers 200 for a readable image. `reason` says why there was no
    match: NO_FACE or MULTIPLE_FACES (ask the user to retake),
    EMPTY_COLLECTION, BELOW_THRESHOLD (a face was seen but it is nobody
    enrolled), or LIVENESS_FAILED (FACE_LIVENESS_HOOK is set and said the
    face is not live). Small background faces are ignored; MULTIPLE_FACES is
    only returned when two faces are of similar size.
    """
    check_name(collection, "collection")
    data = await read_image(image)
    faces = detect(data)
    if not faces:
        return no_match("NO_FACE", 0)
    if len(faces) > 1:
        main_area = faces[0].width * faces[0].height
        if faces[1].width * faces[1].height >= config.AMBIGUOUS_FACE_RATIO * main_area:
            return no_match("MULTIPLE_FACES", len(faces))

    if app.state.liveness is not None:
        try:
            live = app.state.liveness(data, faces[0])
        except Exception:
            log.exception("FACE_LIVENESS_HOOK raised an error")
            raise ApiError(500, "LIVENESS_ERROR", "the liveness check failed; see the service log")
        if not live:
            return no_match("LIVENESS_FAILED", len(faces))

    found = app.state.store.search(
        collection, faces[0].embedding, config.MATCH_THRESHOLD, max(1, config.MAX_MATCHES)
    )
    if found is None:
        return no_match("EMPTY_COLLECTION", len(faces))
    best_score, matches = found
    if not matches:
        return no_match("BELOW_THRESHOLD", len(faces), round(best_score, 4))

    return {
        "userId": matches[0][0],
        "matched": True,
        "score": round(matches[0][1], 4),
        "reason": None,
        "facesDetected": len(faces),
        "matches": [{"userId": user_id, "score": round(score, 4)} for user_id, score in matches],
    }


@app.delete("/faces/{user_id}", dependencies=[Depends(require_api_key)])
def delete_faces(user_id: str, collection: str = Query("default")):
    check_name(user_id, "userId")
    check_name(collection, "collection")
    removed = app.state.store.delete(collection, user_id)
    return {"userId": user_id, "collection": collection, "removed": removed}


if config.ENABLE_DEMO:
    @app.get("/demo", include_in_schema=False)
    def demo() -> FileResponse:
        return FileResponse(config.ROOT / "app" / "demo.html")
