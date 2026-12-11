from pathlib import Path

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

from app import __version__, config
from app.main import app

FIXTURES = Path(__file__).parent / "fixtures"
ROOT = Path(__file__).parent.parent


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "faces.db")
    with TestClient(app) as c:
        yield c


def photo(name):
    return {"image": (name, (FIXTURES / name).read_bytes(), "image/jpeg")}


def enroll(client, user_id, name, **extra):
    return client.post("/enroll", files=photo(name), data={"userId": user_id, **extra})


def identify(client, name, **extra):
    return client.post("/identify", files=photo(name), data=extra)


def verify(client, name1, name2):
    files = {
        "image1": (name1, (FIXTURES / name1).read_bytes(), "image/jpeg"),
        "image2": (name2, (FIXTURES / name2).read_bytes(), "image/jpeg"),
    }
    return client.post("/verify", files=files)


def test_health_reports_the_running_version(client):
    body = client.get("/health").json()
    assert body["status"] == "ok"
    assert body["version"] == __version__


def test_version_matches_citation_and_changelog():
    assert f"version: {__version__}\n" in (ROOT / "CITATION.cff").read_text()
    assert f"## [{__version__}]" in (ROOT / "CHANGELOG.md").read_text()


def test_identifies_enrolled_user_from_a_different_photo(client):
    assert enroll(client, "obama", "obama.jpg").status_code == 200
    assert enroll(client, "biden", "biden.jpg").status_code == 200

    body = identify(client, "obama2.jpg").json()

    assert body["userId"] == "obama"
    assert body["matched"] is True
    assert body["score"] >= config.MATCH_THRESHOLD


def test_unknown_person_is_not_found(client):
    enroll(client, "biden", "biden.jpg")

    body = identify(client, "obama.jpg").json()

    assert body["userId"] == "NOT_FOUND"
    assert body["reason"] == "BELOW_THRESHOLD"
    assert body["score"] < config.MATCH_THRESHOLD


def test_empty_collection_is_not_found(client):
    body = identify(client, "obama.jpg").json()
    assert (body["userId"], body["reason"]) == ("NOT_FOUND", "EMPTY_COLLECTION")


def test_image_without_a_face(client):
    ok, blank = cv2.imencode(".jpg", np.full((480, 640, 3), 128, np.uint8))
    files = {"image": ("blank.jpg", blank.tobytes(), "image/jpeg")}

    body = client.post("/identify", files=files).json()
    assert (body["userId"], body["reason"]) == ("NOT_FOUND", "NO_FACE")

    res = client.post("/enroll", files=files, data={"userId": "u1"})
    assert res.status_code == 422
    assert res.json()["error"] == "NO_FACE"


def test_two_people_is_rejected(client):
    enroll(client, "obama", "obama.jpg")

    res = enroll(client, "pair", "two_people.jpg")
    assert res.status_code == 422
    assert res.json()["error"] == "MULTIPLE_FACES"

    body = identify(client, "two_people.jpg").json()
    assert (body["userId"], body["reason"]) == ("NOT_FOUND", "MULTIPLE_FACES")


def test_unreadable_upload(client):
    files = {"image": ("x.jpg", b"this is not an image", "image/jpeg")}
    res = client.post("/identify", files=files)
    assert res.status_code == 400
    assert res.json()["error"] == "INVALID_IMAGE"


def test_oversized_upload(client, monkeypatch):
    monkeypatch.setattr(config, "MAX_IMAGE_BYTES", 1000)
    res = identify(client, "obama.jpg")
    assert res.status_code == 413
    assert res.json()["error"] == "IMAGE_TOO_LARGE"


def test_delete_forgets_the_user(client):
    enroll(client, "obama", "obama.jpg")

    res = client.delete("/faces/obama")
    assert res.json()["removed"] == 1

    assert identify(client, "obama2.jpg").json()["userId"] == "NOT_FOUND"
    assert client.delete("/faces/obama").json()["removed"] == 0


def test_enroll_replaces_by_default_and_can_add(client):
    enroll(client, "u1", "obama.jpg")
    assert enroll(client, "u1", "biden.jpg").json()["faces"] == 1
    assert identify(client, "obama2.jpg").json()["userId"] == "NOT_FOUND"

    assert enroll(client, "u1", "obama.jpg", replace="false").json()["faces"] == 2
    assert identify(client, "obama2.jpg").json()["userId"] == "u1"


def test_collections_are_isolated(client):
    enroll(client, "obama", "obama.jpg", collection="app_a")

    assert identify(client, "obama2.jpg", collection="app_a").json()["userId"] == "obama"
    assert identify(client, "obama2.jpg", collection="app_b").json()["userId"] == "NOT_FOUND"


def test_reserved_and_invalid_user_ids(client):
    assert enroll(client, "NOT_FOUND", "obama.jpg").status_code == 400
    assert enroll(client, "bad id/../x", "obama.jpg").status_code == 400


def test_enrolments_survive_a_restart(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "faces.db")
    with TestClient(app) as first:
        enroll(first, "obama", "obama.jpg")
    with TestClient(app) as second:
        assert identify(second, "obama2.jpg").json()["userId"] == "obama"
        assert second.get("/health").json()["collections"] == {"default": {"users": 1, "faces": 1}}


def test_every_user_above_threshold_is_listed_best_first(client):
    # The same person registered under two IDs, plus somebody else.
    enroll(client, "dup_a", "obama.jpg")
    enroll(client, "dup_b", "obama2.jpg")
    enroll(client, "other", "biden.jpg")

    body = identify(client, "obama2.jpg").json()

    assert [m["userId"] for m in body["matches"]] == ["dup_b", "dup_a"]
    assert body["matches"][0]["score"] > body["matches"][1]["score"] >= config.MATCH_THRESHOLD
    assert body["userId"] == "dup_b"
    assert body["score"] == body["matches"][0]["score"]


def test_single_match_is_a_list_of_one(client):
    enroll(client, "obama", "obama.jpg")
    enroll(client, "biden", "biden.jpg")

    body = identify(client, "obama2.jpg").json()

    assert [m["userId"] for m in body["matches"]] == ["obama"]


def test_no_match_has_an_empty_list(client):
    assert identify(client, "obama.jpg").json()["matches"] == []
    enroll(client, "biden", "biden.jpg")
    assert identify(client, "obama.jpg").json()["matches"] == []
    assert identify(client, "two_people.jpg").json()["matches"] == []


def test_user_with_several_photos_is_listed_once(client):
    enroll(client, "u1", "obama.jpg")
    enroll(client, "u1", "obama2.jpg", replace="false")

    body = identify(client, "obama2.jpg").json()

    assert [m["userId"] for m in body["matches"]] == ["u1"]


def test_match_list_is_capped(client, monkeypatch):
    enroll(client, "dup_a", "obama.jpg")
    enroll(client, "dup_b", "obama2.jpg")
    monkeypatch.setattr(config, "MAX_MATCHES", 1)

    body = identify(client, "obama2.jpg").json()

    assert [m["userId"] for m in body["matches"]] == ["dup_b"]


def test_verify_matches_the_same_person_without_storing_anything(client):
    res = verify(client, "obama.jpg", "obama2.jpg")

    assert res.status_code == 200
    body = res.json()
    assert body["matched"] is True
    assert config.MATCH_THRESHOLD <= body["score"] <= 1.0
    assert body["threshold"] == config.MATCH_THRESHOLD
    # /verify is a pure comparison: no user or face is written.
    assert client.get("/health").json()["collections"] == {}


def test_verify_says_different_people_do_not_match(client):
    body = verify(client, "obama.jpg", "biden.jpg").json()

    assert body["matched"] is False
    assert body["score"] < config.MATCH_THRESHOLD


def test_verify_names_the_image_without_a_face(client):
    ok, blank = cv2.imencode(".jpg", np.full((480, 640, 3), 128, np.uint8))
    assert ok
    other = (FIXTURES / "obama.jpg").read_bytes()

    res = client.post("/verify", files={
        "image1": ("blank.jpg", blank.tobytes(), "image/jpeg"),
        "image2": ("obama.jpg", other, "image/jpeg"),
    })
    assert res.status_code == 422
    assert res.json()["error"] == "NO_FACE"
    assert "image1" in res.json()["message"]

    res = client.post("/verify", files={
        "image1": ("obama.jpg", other, "image/jpeg"),
        "image2": ("blank.jpg", blank.tobytes(), "image/jpeg"),
    })
    assert res.status_code == 422
    assert res.json()["error"] == "NO_FACE"
    assert "image2" in res.json()["message"]


def test_verify_names_the_image_with_two_people(client):
    res = verify(client, "obama.jpg", "two_people.jpg")
    assert res.status_code == 422
    assert res.json()["error"] == "MULTIPLE_FACES"
    assert "image2" in res.json()["message"]

    res = verify(client, "two_people.jpg", "obama.jpg")
    assert res.status_code == 422
    assert res.json()["error"] == "MULTIPLE_FACES"
    assert "image1" in res.json()["message"]


def test_verify_rejects_an_unreadable_image(client):
    files = {
        "image1": ("x.jpg", b"this is not an image", "image/jpeg"),
        "image2": ("obama.jpg", (FIXTURES / "obama.jpg").read_bytes(), "image/jpeg"),
    }

    res = client.post("/verify", files=files)
    assert res.status_code == 400
    assert res.json()["error"] == "INVALID_IMAGE"
