# Face Match Service

A standalone service that answers one question: **which registered user is in this picture?**
It returns the user's ID, or `"NOT_FOUND"`.

It knows nothing about your users except an ID string, so it plugs into any backend over HTTP.
It keeps its own small database of face embeddings and never stores the images themselves.

```
Frontend ──► your backend ──► Face Match Service (127.0.0.1:8000) ──► data/faces.db
                  ▲                         │
                  └── userId / "NOT_FOUND" ◄┘
```

**Backend developers: read [BACKEND_INTEGRATION_GUIDE.md](BACKEND_INTEGRATION_GUIDE.md).**
It covers deployment, the full API, Node integration code, bulk enrolment and operations.

## Quick start (local)

Needs Python 3.9 or newer. No GPU, Docker or external database.

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python scripts/download_models.py     # one time, about 39 MB
cp .env.example .env
.venv/bin/uvicorn app.main:app --env-file .env --host 127.0.0.1 --port 8000
```

- Interactive API docs: http://127.0.0.1:8000/docs
- Webcam test page (set `FACE_ENABLE_DEMO=1` in `.env`): http://127.0.0.1:8000/demo

## API in brief

Images are sent as `multipart/form-data`. There is no authentication: the service must only
listen on `127.0.0.1` and be called by the backend on the same server.

| Call | Form fields | Purpose |
|---|---|---|
| `POST /enroll` | `image`, `userId`, `collection`?, `replace`? | Register or replace a user's face |
| `POST /identify` | `image`, `collection`? | Returns `matches` (every matching user, best first) and the best `userId`, or `"NOT_FOUND"` with a `reason` |
| `DELETE /faces/{userId}` | query `collection`? | Forget a user |
| `GET /health` | | Status and enrolled counts |

```bash
curl -X POST http://127.0.0.1:8000/enroll   -F userId=user_101 -F image=@photo.jpg
curl -X POST http://127.0.0.1:8000/identify -F image=@capture.jpg
```

## Project layout

| Path | Contents |
|---|---|
| `app/main.py` | HTTP endpoints |
| `app/engine.py` | Face detection and embedding |
| `app/store.py` | SQLite storage and in-memory search |
| `app/config.py` | Settings read from environment variables |
| `app/demo.html` | Webcam test page |
| `scripts/download_models.py` | Fetches the two model files |
| `scripts/bulk_enroll.py` | Enrols existing users from a CSV |
| `examples/node/` | Node client and Express example for the backend |
| `tests/` | Automated tests |

## Tests

```bash
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m pytest
```

## How it works

1. **Detect** the face with YuNet (MIT licence).
2. **Embed** it with SFace into a 128-number vector (Apache-2.0 licence). Both models come from the OpenCV Model Zoo.
3. **Compare** the vector against every enrolled vector by cosine similarity and take the best one,
   if it is above the threshold.

## Privacy

Face embeddings are biometric data. Laws such as the GDPR (EU), BIPA (Illinois) and the
DPDP Act (India) may require informed consent before enrolling someone, a stated purpose,
a retention limit and a way to delete their data (`DELETE /faces/{userId}`).
Whoever deploys this service is responsible for complying with the laws that apply to them.

## License

[MIT](LICENSE). The YuNet and SFace models are downloaded separately and keep their own
licences (MIT and Apache-2.0). Test photo credits are in
[tests/fixtures/README.md](tests/fixtures/README.md).
