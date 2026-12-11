"""FACE_LIVENESS_HOOK: an optional check that /identify runs before matching."""
import sys
from pathlib import Path

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

from app import config
from app.main import app

FIXTURES = Path(__file__).parent / "fixtures"

# Written to a temporary module, so the tests don't depend on how pytest sets up sys.path.
HOOKS = '''
calls = []


def live(image, face):
    calls.append((image, face))
    return True


def spoof(image, face):
    calls.append((image, face))
    return False


def broken(image, face):
    raise ValueError("model file missing")


not_a_function = 42
'''


@pytest.fixture
def hooks(tmp_path, monkeypatch):
    folder = tmp_path / "hooks"
    folder.mkdir()
    (folder / "fake_liveness.py").write_text(HOOKS)
    monkeypatch.syspath_prepend(str(folder))
    sys.modules.pop("fake_liveness", None)
    yield
    sys.modules.pop("fake_liveness", None)


def hook_calls():
    return sys.modules["fake_liveness"].calls


def start(tmp_path, monkeypatch, hook):
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "faces.db")
    monkeypatch.setattr(config, "LIVENESS_HOOK", hook)
    return TestClient(app)


def photo(name):
    return {"image": (name, (FIXTURES / name).read_bytes(), "image/jpeg")}


def enroll_and_identify(client):
    assert client.post("/enroll", files=photo("obama.jpg"), data={"userId": "obama"}).status_code == 200
    return client.post("/identify", files=photo("obama2.jpg"))


def test_without_a_hook_nothing_changes(tmp_path, monkeypatch):
    with start(tmp_path, monkeypatch, None) as client:
        body = enroll_and_identify(client).json()

    assert (body["userId"], body["matched"], body["reason"]) == ("obama", True, None)


def test_a_live_face_is_matched_as_usual(hooks, tmp_path, monkeypatch):
    with start(tmp_path, monkeypatch, "fake_liveness:live") as client:
        body = enroll_and_identify(client).json()

    assert (body["userId"], body["matched"]) == ("obama", True)
    assert len(hook_calls()) == 1  # /identify only; /enroll doesn't call the hook
    image, face = hook_calls()[0]
    assert image == (FIXTURES / "obama2.jpg").read_bytes()
    assert face.width > 0 and face.height > 0


def test_a_face_that_is_not_live_is_not_matched(hooks, tmp_path, monkeypatch):
    with start(tmp_path, monkeypatch, "fake_liveness:spoof") as client:
        res = enroll_and_identify(client)

    assert res.status_code == 200
    assert res.json() == {
        "userId": "NOT_FOUND", "matched": False, "score": None,
        "reason": "LIVENESS_FAILED", "facesDetected": 1, "matches": [],
    }


def test_the_hook_is_not_called_without_a_face(hooks, tmp_path, monkeypatch):
    ok, blank = cv2.imencode(".jpg", np.full((480, 640, 3), 128, np.uint8))
    files = {"image": ("blank.jpg", blank.tobytes(), "image/jpeg")}

    with start(tmp_path, monkeypatch, "fake_liveness:spoof") as client:
        body = client.post("/identify", files=files).json()

    assert body["reason"] == "NO_FACE"
    assert hook_calls() == []


def test_a_hook_that_fails_is_reported(hooks, tmp_path, monkeypatch):
    with start(tmp_path, monkeypatch, "fake_liveness:broken") as client:
        res = enroll_and_identify(client)

    assert res.status_code == 500
    assert res.json()["error"] == "LIVENESS_ERROR"


@pytest.mark.parametrize("hook", [
    "fake_liveness",                 # no function name
    "fake_liveness:missing",         # no such function
    "fake_liveness:not_a_function",  # not callable
    "no_such_module_here:check",     # no such module
])
def test_a_wrong_hook_stops_startup(hooks, tmp_path, monkeypatch, hook):
    with pytest.raises(RuntimeError, match="FACE_LIVENESS_HOOK"):
        with start(tmp_path, monkeypatch, hook):
            pass
