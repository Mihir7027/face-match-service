# Face Match Service: self-hosted face recognition API for any backend

[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Release](https://img.shields.io/github/v/release/Mihir7027/face-match-service)](https://github.com/Mihir7027/face-match-service/releases)
[![Tests](https://github.com/Mihir7027/face-match-service/actions/workflows/tests.yml/badge.svg)](https://github.com/Mihir7027/face-match-service/actions/workflows/tests.yml)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![OpenCV](https://img.shields.io/badge/OpenCV-YuNet%20%2B%20SFace-5C3EE8?logo=opencv&logoColor=white)](https://github.com/opencv/opencv_zoo)
[![CPU only](https://img.shields.io/badge/GPU-not%20required-lightgrey)](#requirements)
[![GitHub stars](https://img.shields.io/github/stars/Mihir7027/face-match-service?style=social)](https://github.com/Mihir7027/face-match-service/stargazers)

**Face Match Service is an open-source, self-hosted face recognition REST API written in Python.** You enrol a user's face once, then send it any photo and it answers one question: *which registered user is this?* It returns that user's ID, or `"NOT_FOUND"`.

It runs on a plain CPU with two small OpenCV models (about 39 MB in total), keeps its data in a single SQLite file and **never stores the photos themselves**, only 128-number face embeddings. It knows nothing about your users except an ID string, so it plugs into a Node.js, Python, PHP, Java or Go backend over HTTP in an afternoon.

```
Frontend ──► your backend ──► Face Match Service (127.0.0.1:8000) ──► data/faces.db
                 ▲                         │
                 └── userId / "NOT_FOUND" ◄┘
```

## At a glance

| | |
| --- | --- |
| **What it does** | 1:N face identification: enrol, identify, delete |
| **Interface** | HTTP / JSON (FastAPI), interactive docs at `/docs` |
| **Face detector** | [YuNet](https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet) (MIT licence) |
| **Face recogniser** | [SFace](https://github.com/opencv/opencv_zoo/tree/main/models/face_recognition_sface), 128-d embeddings (Apache-2.0 licence), 99.40% on LFW in OpenCV Zoo's evaluation |
| **Storage** | SQLite file with an in-memory index; photos are never saved |
| **Hardware** | Any CPU. No GPU or database server; Docker optional |
| **Runtime** | Python 3.11+, `opencv-python-headless`, NumPy, FastAPI |
| **Licence** | MIT for the code; models keep their own permissive licences |
| **Tests** | 19 automated API tests (pytest) on Python 3.11 to 3.14, plus a Docker image check, on every pull request |

## Why use Face Match Service?

1. **You can use it commercially.** Both models are released under permissive licences (MIT and Apache-2.0). Many popular pretrained face models, including InsightFace's, are licensed for non-commercial research only.
2. **It installs with plain `pip`.** No dlib compile, no CMake or C++ toolchain, no TensorFlow or PyTorch, no CUDA. The only native dependency is the prebuilt OpenCV wheel.
3. **Faces stay on your server.** No photo goes to a cloud vendor, there's no per-call bill, and you don't need approval from a provider. Some cloud APIs gate identification behind an application process; Azure Face's Identify and Verify, for example, are Limited Access features.
4. **It stores less than you'd think.** Only normalised embeddings are kept. `DELETE /faces/{userId}` removes every embedding stored for a person, which makes consent withdrawal and right-to-erasure requests simple to honour.
5. **It fits into the backend you already have.** It's a separate process with four endpoints and no user table. Your backend keeps owning users, auth and business logic.
6. **It's small enough to audit.** The service is under 500 lines of readable Python across four modules, so you can review every line that touches biometric data.
7. **It handles real-world edge cases.** It rejects enrolment photos with no face, several faces or a face that's too small, ignores small background faces when identifying, and returns *every* user above the threshold so ambiguous look-alikes can go to a human.
8. **It's fast without extra infrastructure.** Search is one NumPy matrix multiply over embeddings held in memory, which takes a few milliseconds even at around 100,000 enrolled faces.

### When to choose something else

- **You need liveness or anti-spoofing out of the box.** This service doesn't ship a liveness model, so on its own it can't tell a live person from a printed photo or a screen. You can [plug in your own check](#adding-a-liveness-check), but for anything security-critical make sure it's a strong one.
- **You need age, gender, emotion or landmark analysis.** Look at [DeepFace](https://github.com/serengil/deepface) or [CompreFace](https://github.com/exadel-inc/CompreFace).
- **You need a web admin UI, user roles and API keys out of the box.** CompreFace ships those.
- **You need the highest benchmark accuracy for research.** InsightFace models score higher, within their non-commercial licence.
- **You need several worker processes or a multi-server cluster.** The in-memory index means one process per database (see [Limitations](#limitations)).

## How it compares

| | **Face Match Service** | face_recognition | DeepFace | InsightFace | CompreFace | Cloud APIs |
| --- | --- | --- | --- | --- | --- | --- |
| **Form** | HTTP microservice | Python library | Python library + API | Python library | Docker server with UI | Managed service |
| **Install** | `pip`, 39 MB models | `pip` + dlib build (CMake, C++ compiler) | `pip` + a deep-learning backend | `pip` + onnxruntime | Docker Compose stack with PostgreSQL | SDK + account |
| **Default model licence** | MIT + Apache-2.0 | dlib models (check terms) | Varies by model | Non-commercial research only | Varies by build | Vendor terms, pay per call |
| **Enrolment storage and 1:N search** | Built in (SQLite) | Build it yourself | Built in | Build it yourself | Built in | Built in |
| **Photos leave your server** | No | No | No | No | No | Yes |
| **GPU needed** | No | No | Optional | Optional | Optional | n/a |

## Quick start

### Requirements

Python 3.11 or newer, or Docker. No GPU or external database.

### Run with Docker

The image has both models built in, so it starts without downloading anything. It runs on Intel/AMD and ARM machines, including Apple Silicon Macs.

```bash
docker run -d --name face-match -p 127.0.0.1:8000:8000 -v face-data:/app/data \
  ghcr.io/mihir7027/face-match-service:latest
```

- `-p 127.0.0.1:8000:8000` makes the API reachable only from the same machine. Keep it that way: the service has no authentication.
- Enrolled faces live in the `face-data` volume, so they survive restarts and upgrades.
- Settings are environment variables, for example `-e FACE_MATCH_THRESHOLD=0.45` (see [Configuration](#configuration)).
- To pin a release, use its version as the tag, for example `:1.2.0`.

If your backend also runs in Docker, put both containers on the same Docker network and call `http://face-match:8000` from the backend, without publishing the port at all.

To build the image yourself without cloning the repository:

```bash
docker build -t face-match-service https://github.com/Mihir7027/face-match-service.git
```

### Install and run

```bash
git clone https://github.com/Mihir7027/face-match-service.git
cd face-match-service
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python scripts/download_models.py   # one time, about 39 MB, checksums verified
cp .env.example .env
.venv/bin/uvicorn app.main:app --env-file .env --host 127.0.0.1 --port 8000
```

On Windows, use `.venv\Scripts\pip` and `.venv\Scripts\python` instead of the `.venv/bin/` paths.

- Interactive API docs: <http://127.0.0.1:8000/docs>
- Webcam test page (set `FACE_ENABLE_DEMO=1` in `.env`): <http://127.0.0.1:8000/demo>

### Try it

```bash
# Register a user's face
curl -X POST http://127.0.0.1:8000/enroll -F userId=user_101 -F image=@photo.jpg

# Find out who is in another photo
curl -X POST http://127.0.0.1:8000/identify -F image=@capture.jpg
```

## API reference

Images are sent as `multipart/form-data` (JPEG, PNG or WebP, up to 8 MB by default). Full details, including error handling and deployment, are in the [Backend Integration Guide](BACKEND_INTEGRATION_GUIDE.md).

| Method and path | Form fields | Purpose |
| --- | --- | --- |
| `POST /enroll` | `image`, `userId`, `collection`?, `replace`? | Register or replace a user's face. `replace=false` adds an extra photo for better matching |
| `POST /identify` | `image`, `collection`? | Returns the best `userId` and every match above the threshold, or `"NOT_FOUND"` with a `reason` |
| `DELETE /faces/{userId}` | query `collection`? | Forget a user completely |
| `GET /health` | | Status, version, model, threshold and enrolled counts |

**A match:**

```json
{
  "userId": "user_101",
  "matched": true,
  "score": 0.7438,
  "reason": null,
  "facesDetected": 1,
  "matches": [{ "userId": "user_101", "score": 0.7438 }]
}
```

**No match:**

```json
{
  "userId": "NOT_FOUND",
  "matched": false,
  "score": 0.2587,
  "reason": "BELOW_THRESHOLD",
  "facesDetected": 1,
  "matches": []
}
```

`reason` tells your app what to say to the user: `NO_FACE` or `MULTIPLE_FACES` (ask them to retake the photo), `BELOW_THRESHOLD` (a face was seen but it isn't anyone enrolled), `EMPTY_COLLECTION`, or `LIVENESS_FAILED` (only when a [liveness check](#adding-a-liveness-check) is set up and the face didn't pass it).

Enrolment errors use HTTP status codes: `400` for an unreadable image or invalid ID, `413` for a file that's too large, and `422` for `NO_FACE`, `MULTIPLE_FACES` or `FACE_TOO_SMALL`.

### Collections

Every call accepts an optional `collection` (default `default`). Collections are fully isolated, so one service can hold faces for several apps, tenants or events without IDs clashing.

## Use it from your backend

**Node.js:** a ready-made client and an Express example are in [`examples/node/`](examples/node/):

```js
const { enrollFace, identifyFace, forgetFace } = require('./faceClient');

const result = await identifyFace(imageBuffer);
if (result.userId === 'NOT_FOUND') {
  // ask the user to retake the photo, or fall back to another login method
}
```

If `FACE_API_KEY` is set, export the same key as `FACE_API_KEY` in the Node app's environment and the client will send it as `X-API-Key` automatically.

For a full walkthrough (enrolment, selfie sign-in and the browser code), read [Add face login to a Node.js app without a cloud API](https://dev.to/parmar_mihir/add-face-login-to-a-nodejs-app-without-a-cloud-api-5946) on DEV.

**Python:**

```python
import httpx

with open("capture.jpg", "rb") as f:
    res = httpx.post("http://127.0.0.1:8000/identify", files={"image": f})
print(res.json()["userId"])  # "user_101" or "NOT_FOUND"
```

**Enrolling existing users in bulk:** `scripts/bulk_enroll.py` reads a CSV of `userId,image` rows, where `image` is a file path or URL. Failed rows are written to a separate file so you can fix and re-run them.

```bash
.venv/bin/python scripts/bulk_enroll.py users.csv
```

## Configuration

Set these in `.env` and restart the service.

| Variable | Default | Meaning |
| --- | --- | --- |
| `FACE_MATCH_THRESHOLD` | `0.40` | Cosine similarity needed for a match (0 to 1). Higher means fewer wrong matches and more `NOT_FOUND` |
| `FACE_MAX_MATCHES` | `5` | Most users `/identify` lists when several match. `1` returns only the best |
| `FACE_DETECT_SCORE` | `0.80` | Minimum detector confidence for something to count as a face |
| `FACE_MIN_SIZE` | `60` | Smallest face accepted for enrolment, in pixels |
| `FACE_AMBIGUOUS_RATIO` | `0.5` | A second face at least this fraction of the main face's area makes `/identify` answer `MULTIPLE_FACES` |
| `FACE_MAX_IMAGE_BYTES` | `8388608` | Largest upload accepted (8 MB) |
| `FACE_MAX_IMAGE_SIDE` | `1280` | Images are downscaled to this before detection |
| `FACE_DB_PATH` | `./data/faces.db` | Where embeddings are stored |
| `FACE_MODEL_DIR` | `./models` | Where the model files live |
| `FACE_API_KEY` | *(unset)* | Optional shared key for `/enroll`, `/identify` and `DELETE /faces/{user_id}`. When set, send `X-API-Key`. `/health` stays open |
| `FACE_ENABLE_DEMO` | `0` | Serve the webcam test page at `/demo`. Keep `0` in production |
| `FACE_LIVENESS_HOOK` | *(unset)* | Your liveness check, as `package.module:function`. See [Adding a liveness check](#adding-a-liveness-check) |

### Adding a liveness check

The service doesn't ship a liveness model, but you can plug one in. Write a function that takes the uploaded image and the detected face and returns `True` if the face is live:

```python
# my_liveness.py, next to the app/ folder
def check(image: bytes, face) -> bool:
    score = my_antispoof_model(image)  # your model or service
    return score > 0.5
```

Then set `FACE_LIVENESS_HOOK=my_liveness:check` and restart.

- The function is loaded once at startup. A wrong name stops the service with an error that says what's wrong.
- Only `/identify` calls it, after a single face is found and before matching. `/enroll` doesn't.
- `face` has `width` and `height` in pixels, `score` (detector confidence) and `embedding`.
- If it returns `False`, `/identify` answers `NOT_FOUND` with `reason: "LIVENESS_FAILED"`. If it raises, the request fails with `500 LIVENESS_ERROR` and the error is logged.
- With Docker, mount the file into `/app` (for example `-v "$PWD/my_liveness.py:/app/my_liveness.py:ro"`). Any packages it needs must be installed in the image.

## How it works

1. **Detect.** YuNet finds faces and five facial landmarks in the image.
2. **Align and embed.** The largest face is aligned using those landmarks, and SFace turns it into a 128-number vector, normalised to unit length.
3. **Compare.** The vector is compared with every enrolled vector in the collection by cosine similarity. Users scoring at or above `FACE_MATCH_THRESHOLD` are returned, best first, with each user listed once.

Embeddings from different models can't be compared, so the database records which model built it and refuses to start with a different one.

### Choosing a threshold

OpenCV's reference threshold for SFace cosine similarity is 0.363. This service defaults to a slightly stricter 0.40. Raise it if a wrong match costs more than asking the user to retry; lower it if your photos are poorly lit or low resolution. The [integration guide](BACKEND_INTEGRATION_GUIDE.md#9-tuning-the-match-threshold) explains how to tune it on your own data.

## Security

- **Authentication is optional and off by default.** Bind the service to `127.0.0.1` and let only your backend call it. Never expose it with `--host 0.0.0.0` on a public network.
- If the service runs on a separate host or in a shared Docker network, set `FACE_API_KEY` and send `X-API-Key: <key>` on `/enroll`, `/identify` and `DELETE /faces/{user_id}`. `GET /health` stays open so the Docker `HEALTHCHECK` keeps working.
- Run it as a single process (for example under systemd or pm2). Setup steps are in the [integration guide](BACKEND_INTEGRATION_GUIDE.md#3-deployment).
- To report a vulnerability privately, see the [security policy](https://github.com/Mihir7027/.github/blob/main/SECURITY.md).

## Privacy and responsible use

Face embeddings are biometric data. Laws such as the GDPR (EU), BIPA (Illinois) and India's DPDP Act may require informed consent before enrolling someone, a stated purpose, a retention limit and a way to delete their data (`DELETE /faces/{userId}`). Whoever deploys this service is responsible for complying with the laws that apply to them.

Use it where people have opted in, such as signing in to their own account or checking in to an event they registered for. Don't use it for covert surveillance or to identify people who haven't agreed to be enrolled.

## Limitations

- **No built-in liveness detection.** A clear photo of an enrolled person can match. [Plug in a liveness check](#adding-a-liveness-check) for access control or payments.
- **One process per database.** The in-memory index isn't shared between processes, so scale vertically or shard by collection.
- **Benchmark accuracy isn't field accuracy.** LFW results come from well-lit, mostly frontal photos. Test with photos from your own cameras and users, across ages and skin tones, before going live.
- **Still images only.** For video, sample frames in your backend and send them as images.

## FAQ

### What is Face Match Service?

It's a small, self-hosted HTTP service that performs 1:N face identification. You enrol faces against your own user IDs, and it tells you which enrolled user appears in a new photo, or returns `NOT_FOUND`.

### Is it free for commercial use?

Yes. The code is MIT-licensed, the YuNet detector is MIT-licensed and the SFace recogniser is Apache-2.0-licensed, so you can use all three in commercial products. Keep the licence notices.

### Does it store photos?

No. Each photo is decoded in memory, turned into a 128-number embedding and discarded. Only the embedding and the user ID are written to SQLite.

### Does it need a GPU, Docker or a database server?

No. It runs on any CPU with Python 3.11+, and storage is a single SQLite file. Docker is optional: a ready-made image is published on GitHub Container Registry.

### How accurate is it?

SFace scores 99.40% on the LFW benchmark in OpenCV Zoo's evaluation. Real-world accuracy depends on lighting, camera quality and pose, so tune `FACE_MATCH_THRESHOLD` on your own photos.

### How many faces can it handle?

Search is a single in-memory matrix multiply, which takes a few milliseconds at around 100,000 enrolled faces. Memory use is small: each face is 128 floats (512 bytes).

### Can it be fooled by a photo of someone?

Yes, on its own. It doesn't ship a liveness model, but you can [plug one in](#adding-a-liveness-check) with `FACE_LIVENESS_HOOK`. Do that if security matters.

### How do I add face recognition to a Node.js app?

Run this service next to your Node backend, then use the client in `examples/node/faceClient.js`: call `enrollFace()` when a user saves a profile photo and `identifyFace()` when they sign in with a selfie. There's a [step-by-step tutorial on DEV](https://dev.to/parmar_mihir/add-face-login-to-a-nodejs-app-without-a-cloud-api-5946).

### How do I delete a person's face data?

Call `DELETE /faces/{userId}`. Every embedding stored for that user is removed immediately.

### How is this different from the face_recognition library?

face_recognition is a Python library built on dlib, which often has to be compiled with CMake and a C++ compiler. Face Match Service installs with prebuilt wheels, runs as an HTTP service and includes enrolment storage, search and deletion.

## Project layout

| Path | Contents |
| --- | --- |
| `app/main.py` | HTTP endpoints |
| `app/engine.py` | Face detection and embedding |
| `app/store.py` | SQLite storage and in-memory search |
| `app/config.py` | Settings read from environment variables |
| `app/demo.html` | Webcam test page |
| `scripts/download_models.py` | Downloads and verifies the two model files |
| `scripts/bulk_enroll.py` | Enrols existing users from a CSV |
| `examples/node/` | Node client and Express example |
| `tests/` | Automated tests |
| `BACKEND_INTEGRATION_GUIDE.md` | Deployment, full API, operations and troubleshooting |
| `CHANGELOG.md` | What changed in each release |
| `Dockerfile` | Container image with both models included |

## Running the tests

```bash
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m pytest
```

## Versioning

Face Match Service follows [Semantic Versioning](https://semver.org/). Every release has a `vX.Y.Z` tag that can't be moved or deleted, and its changes are listed in [`CHANGELOG.md`](CHANGELOG.md).

| Release | What changes | Example |
| --- | --- | --- |
| Major | Something that can break an existing integration: a renamed field, a removed endpoint, or a database file older versions can't read | 1.4.2 → 2.0.0 |
| Minor | New features, or dropping a Python version that has reached end-of-life | 1.1.0 → 1.2.0 |
| Patch | Bug fixes only | 1.1.0 → 1.1.1 |

`main` always has the latest code. To run a fixed release instead, clone its tag:

```bash
git clone --branch v1.2.0 --depth 1 https://github.com/Mihir7027/face-match-service.git
```

Docker images use the same versions as tags: `:1.2.0`, `:1.2`, `:1`, and `:latest` for the newest release.

`GET /health` reports the running version in its `version` field.

## Contributing

Contributions are welcome: bug reports, docs, tests and features. Ideas on the list include optional API-key authentication, a built-in liveness check and a Python client package. Please read the [contributing guide](https://github.com/Mihir7027/.github/blob/main/CONTRIBUTING.md) and open an issue before starting large changes.

## Citing

If you use Face Match Service in research or a publication, please cite it using the metadata in [`CITATION.cff`](CITATION.cff), or click **Cite this repository** on GitHub.

## License

[MIT](LICENSE) © 2026 Mihir Parmar. The YuNet (MIT) and SFace (Apache-2.0) models are downloaded separately from the [OpenCV Model Zoo](https://github.com/opencv/opencv_zoo) and keep their own licences. Test photo credits are in [`tests/fixtures/README.md`](tests/fixtures/README.md).

## Author

Built and maintained by **[Mihir Parmar](https://github.com/Mihir7027)**, a senior Android and Flutter engineer with 7+ years of shipping production apps, including on-device face matching and connected-device products. Connect on [LinkedIn](https://www.linkedin.com/in/mihir-parmar-9392371a4/).

If this project saves you time, a ⭐ helps other developers find it.
