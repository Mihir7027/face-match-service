# Face Match Service: Backend Integration and Deployment Guide

This guide is for the backend developer. It covers what the service does, how to deploy it on
the server, how to call it from the Node backend, and how to operate it.

## Contents

1. [What the service does](#1-what-the-service-does)
2. [How it fits with the backend](#2-how-it-fits-with-the-backend)
3. [Deployment](#3-deployment)
4. [API reference](#4-api-reference)
5. [Integrating from Node](#5-integrating-from-node)
6. [Enrolling the users who already exist](#6-enrolling-the-users-who-already-exist)
7. [What the frontend needs to do](#7-what-the-frontend-needs-to-do)
8. [Settings](#8-settings)
9. [Tuning the match threshold](#9-tuning-the-match-threshold)
10. [Operations](#10-operations)
11. [Security and privacy](#11-security-and-privacy)
12. [Troubleshooting](#12-troubleshooting)
13. [Integration checklist](#13-integration-checklist)

---

## 1. What the service does

It answers one question: **which registered user is in this picture?**

- You give it a user ID and a photo once (**enrol**).
- Later you give it a captured photo (**identify**) and it returns the matching user ID,
  or the string `"NOT_FOUND"`.
- If more than one registered user looks like the person in the photo, it returns **all of
  them**, best match first, so a person can pick the right one in the frontend.
- It can also compare two photos directly (**verify**) and say whether they show the same
  person, without enrolling or storing anything.

Facts worth knowing before you integrate:

| Topic | Detail |
|---|---|
| What it stores | Only the user ID string and a 128-number face embedding per photo. It does **not** store images. |
| Where it stores it | One SQLite file, `data/faces.db`, inside the service folder. |
| Access to your database | None. It never reads or writes the backend's database. |
| Authentication | **None.** It listens on `127.0.0.1` and trusts every caller. See [section 11](#11-security-and-privacy). |
| Dependencies | Python 3.11+, or Docker. No GPU, no external database. |
| Speed | About 20 ms per identification on an Apple Silicon laptop. Expect a similar order on a server CPU. |
| Memory | About 300 MB of RAM while running. |

---

## 2. How it fits with the backend

```
┌──────────┐  image   ┌──────────────┐  image   ┌──────────────────────┐
│ Frontend │ ───────► │ Node backend │ ───────► │ Face Match Service   │
│          │ ◄─────── │              │ ◄─────── │ 127.0.0.1:8000       │
└──────────┘ user data└──────────────┘  userId  │ data/faces.db        │
                             │                  └──────────────────────┘
                             ▼
                      your user database
```

The frontend never calls the face service directly. It always goes through the backend.

The backend makes three kinds of calls:

| Backend event | Call to the face service |
|---|---|
| User registers, or changes their photo | `POST /enroll` with the user ID and the photo |
| Frontend sends a captured image | `POST /identify` with the image, then load the user (or users) by the returned IDs |
| User is deleted | `DELETE /faces/{userId}` |

The service keeps its own copy of the "who has a face" list, so the backend must keep it in
sync with these three calls. If a call is missed, the two drift apart:

- A user who was never enrolled can never be identified.
- A user who was deleted in the backend but not in the face service can still be returned by
  `/identify`. The backend should treat "ID returned but user missing in my database" as
  `NOT_FOUND` (the Node example in section 5 does this).

---

## 3. Deployment

These steps assume a Linux server (Ubuntu or Debian commands shown) where the Node backend
already runs. They were developed and tested on macOS; the Linux service setup in 3.6 has not
been run on your server, so verify each step with the checks given.

On Windows the steps are the same, except the virtual environment's programs are in
`.venv\Scripts\` instead of `.venv/bin/`, and you would use a Windows service manager
(or pm2) instead of systemd.

To run it with Docker instead, see [3.10](#310-running-with-docker-instead).

### 3.1 Server requirements

| Item | Requirement |
|---|---|
| Python | 3.11 or newer (`python3 --version`) |
| CPU | 64-bit x86 or ARM. No GPU needed. |
| RAM | 512 MB free |
| Disk | About 300 MB (Python packages 115 MB, models 39 MB, plus the database) |
| Network | Outbound HTTPS to `pypi.org` and `github.com` during installation only |
| Port | `8000` free on localhost (changeable) |

Install Python's virtual environment support if it is missing:

```bash
sudo apt update
sudo apt install -y python3 python3-venv python3-pip
```

Ubuntu 24.04 and Debian 12 or newer ship Python 3.11 or later, so the commands above are enough.
**Ubuntu 22.04 ships Python 3.10, which is too old.** Install a newer Python alongside it, for
example from the [deadsnakes PPA](https://launchpad.net/~deadsnakes/+archive/ubuntu/ppa):

```bash
sudo add-apt-repository ppa:deadsnakes/ppa
sudo apt update
sudo apt install -y python3.12 python3.12-venv
```

Then, in step 3.3, create the virtual environment with `python3.12 -m venv .venv` instead of
`python3 -m venv .venv`.

### 3.2 Copy the project to the server

Put the folder somewhere permanent, for example `/opt/face-match-service`.

Do **not** copy these from a development machine:

- `.venv/` (it only works on the machine where it was created)
- `data/` (contains test enrolments)
- `__pycache__/`, `.pytest_cache/`

Example with rsync from the development machine:

```bash
rsync -av --exclude .venv --exclude data --exclude __pycache__ --exclude .pytest_cache \
  face-match-service/ user@server:/opt/face-match-service/
```

The `models/*.onnx` files may be copied along (39 MB). If they are missing, step 3.3 downloads them.

### 3.3 Install

```bash
cd /opt/face-match-service
python3 -m venv .venv
.venv/bin/pip install --upgrade pip
.venv/bin/pip install -r requirements.txt
.venv/bin/python scripts/download_models.py
```

The last command should print two lines starting with `ok`. It verifies a checksum for each
model file, so a corrupt or partial download is rejected.

### 3.4 Configure

```bash
cp .env.example .env
```

The defaults are fine to start with. The full list of settings is in [section 8](#8-settings).
For production keep `FACE_ENABLE_DEMO=0`.

### 3.5 First start (manual test)

```bash
.venv/bin/uvicorn app.main:app --env-file .env --host 127.0.0.1 --port 8000
```

In a second terminal:

```bash
curl http://127.0.0.1:8000/health
```

Expected:

```json
{"status":"ok","model":"face_recognition_sface_2021dec.onnx","threshold":0.4,"collections":{}}
```

Now run a full round trip with any two photos of the same person (`a.jpg`, `b.jpg`):

```bash
curl -X POST http://127.0.0.1:8000/enroll   -F userId=test_1 -F image=@a.jpg
curl -X POST http://127.0.0.1:8000/identify -F image=@b.jpg
curl -X DELETE http://127.0.0.1:8000/faces/test_1
```

The identify call should return `"userId":"test_1"`. Stop the manual server with `Ctrl+C`.

### 3.6 Keep it running

Pick **one** of the two options.

**Two rules that apply to both:**

- Always bind to `--host 127.0.0.1`. Never `0.0.0.0`. There is no authentication.
- Run exactly **one** process. Do not add `--workers`. The search index lives in the
  process's memory, so a second process would not see new enrolments.

#### Option A: systemd (recommended on Linux)

Create a dedicated user and give it the folder:

```bash
sudo useradd --system --no-create-home faceapp
sudo chown -R faceapp:faceapp /opt/face-match-service
```

Create `/etc/systemd/system/face-match.service`:

```ini
[Unit]
Description=Face Match Service
After=network.target

[Service]
User=faceapp
WorkingDirectory=/opt/face-match-service
EnvironmentFile=/opt/face-match-service/.env
ExecStart=/opt/face-match-service/.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
```

Start it and enable it at boot:

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now face-match
sudo systemctl status face-match
curl http://127.0.0.1:8000/health
```

#### Option B: pm2 (if the Node backend already uses pm2)

```bash
cd /opt/face-match-service
pm2 start .venv/bin/uvicorn --name face-match --interpreter none -- \
  app.main:app --env-file .env --host 127.0.0.1 --port 8000
pm2 save
pm2 startup     # prints one command to run so pm2 restarts after a reboot
```

`--interpreter none` is required, otherwise pm2 tries to run the Python program with Node.

### 3.7 Confirm it is private

From **another machine**, this must fail to connect:

```bash
curl http://<server-public-ip>:8000/health
```

Also make sure no nginx or Apache rule proxies requests to port 8000.

### 3.8 Tell the backend where it is

Add to the backend's environment:

```
FACE_URL=http://127.0.0.1:8000
```

### 3.9 Updating to a new version later

```bash
cd /opt/face-match-service
# copy the new code over the old (keep .env, data/ and .venv/)
.venv/bin/pip install -r requirements.txt
sudo systemctl restart face-match        # or: pm2 restart face-match
curl http://127.0.0.1:8000/health
```

Enrolled users are kept across restarts and updates, because they live in `data/faces.db`.

### 3.10 Running with Docker instead

If the server already uses Docker, you can skip 3.2 to 3.6 and run the published image. It includes both models.

```bash
docker run -d --name face-match --restart unless-stopped \
  -p 127.0.0.1:8000:8000 -v face-data:/app/data \
  ghcr.io/mihir7027/face-match-service:1.2.0
curl http://127.0.0.1:8000/health
```

When the Node backend runs in a container too, put both on one Docker network and leave out `-p`, so the port is never published:

```bash
docker network create backend-net
docker run -d --name face-match --restart unless-stopped --network backend-net \
  -v face-data:/app/data ghcr.io/mihir7027/face-match-service:1.2.0
```

Start the backend container with `--network backend-net` as well; it then uses `FACE_URL=http://face-match:8000`. To update, pull the new tag and recreate the container with the same volume. Enrolled faces stay in `face-data`.

---

## 4. API reference

Base URL: `http://127.0.0.1:8000`

- No authentication headers.
- Images are sent as `multipart/form-data` in a field named `image` (or `image1` and
  `image2` for `/verify`).
- Accepted formats: JPEG, PNG, WebP. Maximum 8 MB. iPhone HEIC files are **not** accepted;
  convert them to JPEG first.
- Interactive documentation (Swagger) is served at `http://127.0.0.1:8000/docs`.

### 4.1 `POST /enroll`

Stores the face found in the image for a user.

| Form field | Required | Default | Description |
|---|---|---|---|
| `image` | yes | | Photo containing exactly one face |
| `userId` | yes | | Your user's ID. 1–128 characters from letters, digits and `_ . : @ -`. The value `NOT_FOUND` is reserved. |
| `collection` | no | `default` | A namespace. Use it to keep separate apps or tenants apart. Same character rules as `userId`. |
| `replace` | no | `true` | `true`: drop the user's earlier faces and keep only this one. `false`: add this as an extra photo of the same user. |

```bash
curl -X POST http://127.0.0.1:8000/enroll -F userId=user_101 -F image=@photo.jpg
```

Success, `200`:

```json
{ "userId": "user_101", "collection": "default", "faces": 1 }
```

`faces` is how many photos are now stored for that user.

Because `replace` defaults to `true`, calling `/enroll` again for the same user is safe. Use it
unchanged for "user updated their profile photo".

Errors:

| Status | `error` | Meaning | What to do |
|---|---|---|---|
| 422 | `NO_FACE` | No face was found | Ask the user for a clearer photo |
| 422 | `MULTIPLE_FACES` | More than one face in the photo | Ask for a photo with one person |
| 422 | `FACE_TOO_SMALL` | The face is under 60 px | Ask for a closer photo |
| 400 | `INVALID_IMAGE` | Not a readable JPEG, PNG or WebP | Check the upload |
| 400 | `INVALID_USERID` | ID has unsupported characters, or is `NOT_FOUND` | Fix the ID |
| 400 | `INVALID_COLLECTION` | Collection name has unsupported characters | Fix the name |
| 413 | `IMAGE_TOO_LARGE` | Over 8 MB | Resize before sending |

Error body shape:

```json
{ "error": "MULTIPLE_FACES", "message": "2 faces found; enrol a photo with one person" }
```

If a required field is missing entirely (no `image` or no `userId`), the response is `422`
with a different body, `{ "detail": [ ... ] }`, describing the missing field. That only
happens with a bug in the calling code.

### 4.2 `POST /identify`

Finds which enrolled user, or users, match the face in the image.

| Form field | Required | Default | Description |
|---|---|---|---|
| `image` | yes | | The captured picture |
| `collection` | no | `default` | Which namespace to search |

```bash
curl -X POST http://127.0.0.1:8000/identify -F image=@capture.jpg
```

For any readable image the status is `200`. **Read `matches`.**

One user matches (the usual case):

```json
{
  "userId": "user_101", "matched": true, "score": 0.7438, "reason": null, "facesDetected": 1,
  "matches": [
    { "userId": "user_101", "score": 0.7438 }
  ]
}
```

Several users match:

```json
{
  "userId": "user_102", "matched": true, "score": 0.8125, "reason": null, "facesDetected": 1,
  "matches": [
    { "userId": "user_102", "score": 0.8125 },
    { "userId": "user_101", "score": 0.7438 }
  ]
}
```

No match:

```json
{
  "userId": "NOT_FOUND", "matched": false, "score": 0.2587, "reason": "BELOW_THRESHOLD", "facesDetected": 1,
  "matches": []
}
```

| Field | Description |
|---|---|
| `matches` | Every enrolled user whose score reaches the threshold, as `{ userId, score }`, **best first**. Empty when nobody matches. At most 5 entries (setting `FACE_MAX_MATCHES`). |
| `userId` | The best match, the same as `matches[0].userId`, or `"NOT_FOUND"` when `matches` is empty |
| `matched` | `true` when `matches` has at least one entry |
| `score` | The best match's score, 0 to 1. On `BELOW_THRESHOLD` it is the closest score that was found. `null` when no comparison was made. |
| `reason` | `null` on a match, otherwise why there was no match (table below) |
| `facesDetected` | How many faces were seen in the image |

How to read `matches`:

| `matches.length` | Meaning | What to do |
|---|---|---|
| `0` | Nobody matches | Use `reason` to choose the message |
| `1` | One clear match | Use that user |
| `2` or more | Several enrolled users look like this person | Show them all to the operator and let them pick |

Details:

- A user who has several enrolled photos appears **once**, with the score of their best photo.
- Users with exactly the same score are listed in the order they were enrolled.
- Several matches usually means one of two things: two people who look alike, or the same
  person registered twice under different IDs.

| `reason` | Meaning | Suggested message to the user |
|---|---|---|
| `BELOW_THRESHOLD` | A face was seen, but it is nobody enrolled | "User not found" |
| `NO_FACE` | No face in the picture | "No face detected, please retake" |
| `MULTIPLE_FACES` | Two faces of similar size | "Only one person, please retake" |
| `EMPTY_COLLECTION` | Nobody is enrolled in this collection | Configuration problem: enrol users first |
| `LIVENESS_FAILED` | Only with `FACE_LIVENESS_HOOK` set: the face didn't pass the liveness check | "Couldn't verify, please try again" |

Behaviour with several faces: small faces in the background are ignored and the largest face
is matched. `MULTIPLE_FACES` is returned only when a second face is at least half the size
of the largest one.

Errors (`400 INVALID_IMAGE`, `400 INVALID_COLLECTION`, `413 IMAGE_TOO_LARGE`) have the same
shape as for `/enroll`.

### 4.3 `POST /verify`

Compares the faces in two photos directly, without enrolling either one. Use it for one-off
checks such as "does this selfie match the photo on this ID card?". Nothing is written to
the database.

| Form field | Required | Description |
|---|---|---|
| `image1` | yes | The first photo, for example the photo on the ID card |
| `image2` | yes | The second photo, for example the selfie |

```bash
curl -X POST http://127.0.0.1:8000/verify -F image1=@id.jpg -F image2=@selfie.jpg
```

```json
{ "matched": true, "score": 0.7438, "threshold": 0.4 }
```

| Field | Description |
|---|---|
| `matched` | `true` when `score` reaches the threshold |
| `score` | Cosine similarity between the two face embeddings, on the same scale as the scores `/identify` returns. Decide with `matched` rather than comparing the raw number yourself |
| `threshold` | The value of `FACE_MATCH_THRESHOLD` in force, the same setting `/identify` uses |

Each photo is read the same way as `/identify`: the largest face is used, small background
faces are ignored, and a second face of similar size makes the photo ambiguous. The error
message names the upload that failed (`image1` or `image2`).

| Status | `error` | Meaning |
|---|---|---|
| 422 | `NO_FACE` | No face in one photo; `message` names it |
| 422 | `MULTIPLE_FACES` | Two faces of similar size in one photo; `message` names it |
| 400 | `INVALID_IMAGE` | Not a readable JPEG, PNG or WebP |
| 413 | `IMAGE_TOO_LARGE` | Over 8 MB |

### 4.4 `DELETE /faces/{userId}`

Removes every stored face of a user.

```bash
curl -X DELETE "http://127.0.0.1:8000/faces/user_101"
curl -X DELETE "http://127.0.0.1:8000/faces/user_101?collection=app_b"
```

```json
{ "userId": "user_101", "collection": "default", "removed": 1 }
```

`removed` is `0` when the user had no faces. That is still a `200`, so the call is safe to repeat.

### 4.5 `GET /health`

```json
{
  "status": "ok",
  "version": "1.2.0",
  "model": "face_recognition_sface_2021dec.onnx",
  "threshold": 0.4,
  "collections": { "default": { "users": 250, "faces": 250 } }
}
```

Use it for monitoring, and to check that the enrolled user count matches what you expect. `version` is the release that is running; compare it with the [latest release](https://github.com/Mihir7027/face-match-service/releases) before upgrading.

---

## 5. Integrating from Node

Requires Node 18 or newer, which has `fetch`, `FormData` and `Blob` built in. No extra
package is needed for the client. Both files below are also in `examples/node/`, and both
were run against the live service.

### 5.1 The client module

Copy this into the backend as `faceClient.js`.

```js
// faceClient.js - talks to the Face Match Service. Needs Node 18 or newer.
const FACE_URL = process.env.FACE_URL || 'http://127.0.0.1:8000';
const TIMEOUT_MS = 10000;

class FaceServiceError extends Error {
  constructor(message, code, status) {
    super(message);
    this.name = 'FaceServiceError';
    this.code = code;     // e.g. NO_FACE, MULTIPLE_FACES, SERVICE_UNAVAILABLE
    this.status = status; // HTTP status from the service, 503 if unreachable
  }
}

async function request(method, path, form) {
  let res;
  try {
    res = await fetch(FACE_URL + path, {
      method,
      body: form,
      signal: AbortSignal.timeout(TIMEOUT_MS),
    });
  } catch (err) {
    throw new FaceServiceError(`Face service unreachable: ${err.message}`, 'SERVICE_UNAVAILABLE', 503);
  }
  const body = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new FaceServiceError(body.message || `Face service error ${res.status}`, body.error || 'FACE_SERVICE_ERROR', res.status);
  }
  return body;
}

function imageForm(imageBuffer, fields) {
  const form = new FormData();
  form.append('image', new Blob([imageBuffer]), 'image.jpg');
  for (const [key, value] of Object.entries(fields)) form.append(key, String(value));
  return form;
}

/** Register or replace the face of a user. Throws FaceServiceError (NO_FACE, MULTIPLE_FACES, ...). */
function enrollFace(userId, imageBuffer, { collection = 'default', replace = true } = {}) {
  return request('POST', '/enroll', imageForm(imageBuffer, { userId, collection, replace }));
}

/**
 * Find who is in the image.
 * Resolves to { userId, matched, score, reason, facesDetected, matches }.
 * `matches` is [{ userId, score }, ...] for every user above the threshold, best first.
 * `userId` is matches[0].userId, or "NOT_FOUND" when `matches` is empty.
 */
function identifyFace(imageBuffer, { collection = 'default' } = {}) {
  return request('POST', '/identify', imageForm(imageBuffer, { collection }));
}

/** Remove a user's face. Resolves to { removed: <count> }. */
function forgetFace(userId, { collection = 'default' } = {}) {
  return request('DELETE', `/faces/${encodeURIComponent(userId)}?collection=${encodeURIComponent(collection)}`);
}

/** Resolves to the health object, or throws if the service is down. */
function faceHealth() {
  return request('GET', '/health');
}

module.exports = { enrollFace, identifyFace, forgetFace, faceHealth, FaceServiceError };
```

What each function gives you:

| Function | Resolves to | Throws `FaceServiceError` when |
|---|---|---|
| `enrollFace(userId, buffer)` | `{ userId, collection, faces }` | The photo is unusable (`NO_FACE`, `MULTIPLE_FACES`, `FACE_TOO_SMALL`, `INVALID_IMAGE`) or the service is down |
| `identifyFace(buffer)` | `{ userId, matched, score, reason, facesDetected, matches }` | The image is unreadable or the service is down. A non-match does **not** throw. |
| `forgetFace(userId)` | `{ userId, collection, removed }` | The service is down |

`imageBuffer` is a Node `Buffer` with the image bytes. How to get one:

```js
const fs = require('node:fs/promises');

// from a file on disk
const buffer = await fs.readFile('/var/uploads/users/101.jpg');

// from a URL (S3, CDN)
const buffer = Buffer.from(await (await fetch(user.photoUrl)).arrayBuffer());

// from a base64 string sent by the frontend ("data:image/jpeg;base64,....")
const buffer = Buffer.from(base64String.replace(/^data:image\/\w+;base64,/, ''), 'base64');

// from multer (memory storage)
const buffer = req.file.buffer;
```

### 5.2 Wiring it into Express routes

This example uses `express` and `multer` (`npm install multer`). Adapt the route paths and
the user lookup to the existing backend.

```js
const express = require('express');
const multer = require('multer');
const { enrollFace, identifyFace, forgetFace, FaceServiceError } = require('./faceClient');

const app = express();
const upload = multer({ storage: multer.memoryStorage(), limits: { fileSize: 8 * 1024 * 1024 } });

// Stand-in for the real user table.
const users = new Map([
  ['user_101', { id: 'user_101', name: 'Test User' }],
  ['user_102', { id: 'user_102', name: 'Second User' }],
]);

// 1. Registration / photo change: save the photo as you do today, then enrol it.
app.post('/api/users/:id/photo', upload.single('image'), async (req, res, next) => {
  try {
    if (!req.file) return res.status(400).json({ error: 'IMAGE_REQUIRED' });
    // ... existing code that stores the photo ...
    await enrollFace(req.params.id, req.file.buffer);
    res.json({ ok: true });
  } catch (err) { next(err); }
});

// 2. Capture from the frontend: who is this?
// Responds with every user who matches, best first. Usually that is one user.
// When there are several, the frontend shows them and a person picks.
app.post('/api/face/identify', upload.single('image'), async (req, res, next) => {
  try {
    if (!req.file) return res.status(400).json({ error: 'IMAGE_REQUIRED' });
    const result = await identifyFace(req.file.buffer);

    const matches = [];
    for (const match of result.matches) {
      const user = users.get(match.userId); // replace with your DB lookup
      if (user) {
        matches.push({ userId: user.id, score: match.score, user });
      } else {
        // Enrolled in the face service but deleted from the user table.
        await forgetFace(match.userId);
      }
    }

    if (matches.length === 0) {
      return res.json({ userId: 'NOT_FOUND', reason: result.reason || 'BELOW_THRESHOLD', matches: [] });
    }
    res.json({ userId: matches[0].userId, matches });
  } catch (err) { next(err); }
});

// 3. User deleted: forget the face too.
app.delete('/api/users/:id', async (req, res, next) => {
  try {
    users.delete(req.params.id);
    await forgetFace(req.params.id);
    res.json({ ok: true });
  } catch (err) { next(err); }
});

// Turn face-service errors into clean responses.
app.use((err, req, res, next) => {
  if (err instanceof FaceServiceError) {
    const status = err.status >= 500 ? 503 : err.status;
    return res.status(status).json({ error: err.code, message: err.message });
  }
  if (err instanceof multer.MulterError) {
    return res.status(413).json({ error: 'IMAGE_TOO_LARGE', message: err.message });
  }
  next(err);
});

app.listen(process.env.PORT || 3000, () => console.log('backend listening'));
```

Responses this example produced in testing:

| Request | Response |
|---|---|
| Upload a good photo | `200 {"ok":true}` |
| Upload a photo with two people | `422 {"error":"MULTIPLE_FACES","message":"2 faces found; enrol a photo with one person"}` |
| Identify, one user matches | `200 {"userId":"user_101","matches":[{"userId":"user_101","score":0.7438,"user":{...}}]}` |
| Identify, two users match | `200 {"userId":"user_102","matches":[{"userId":"user_102","score":1,"user":{...}},{"userId":"user_101","score":0.7438,"user":{...}}]}` |
| Identify, unknown person | `200 {"userId":"NOT_FOUND","reason":"BELOW_THRESHOLD","matches":[]}` |
| Identify, two faces in the picture | `200 {"userId":"NOT_FOUND","reason":"MULTIPLE_FACES","matches":[]}` |
| Identify with the face service stopped | `503 {"error":"SERVICE_UNAVAILABLE","message":"Face service unreachable: fetch failed"}` |

### 5.3 Decisions to make in the backend

- **Protect the identify route.** The face service has no authentication, so the backend's
  own route (`/api/face/identify` above) is the only gate. Apply the backend's normal
  authentication and rate limiting to it, as appropriate for who is allowed to capture.
- **Several matches.** The identify route returns every matching user with their data, and
  the frontend lets a person choose. Send only the fields the chooser needs to tell users
  apart (for example name and photo), because one capture can now reveal several users' data.
  A user ID that matched in the face service but no longer exists in the user table is left
  out of the list and removed from the face service.
- **Duplicate registrations.** Several matches with very high scores (above about 0.9)
  usually mean the same person is registered twice. Consider logging those cases for review.
- **Registration when the photo is rejected.** Decide whether a `NO_FACE` or `MULTIPLE_FACES`
  error blocks registration (stricter, recommended) or the user is created without a face and
  flagged to upload a better photo.
- **Face service is down.** Decide whether registration should still succeed. If it does,
  record that the user still needs enrolling and retry later, otherwise that user can never
  be identified.
- **Log the score.** Log `userId`, `score` and `reason` for every identify call. You will
  need those numbers to tune the threshold (section 9).

---

## 6. Enrolling the users who already exist

Users registered before this service was installed must be enrolled once.

### Option A: the bundled script

1. Export a CSV from the user database with two columns and no header row:
   the user ID, then the photo location (a file path on the server, or an http/https URL).

   ```csv
   101,/var/www/uploads/users/101.jpg
   102,/var/www/uploads/users/102.jpg
   103,https://cdn.example.com/users/103.jpg
   ```

2. Run, on the server, with the service running:

   ```bash
   cd /opt/face-match-service
   .venv/bin/python scripts/bulk_enroll.py users.csv
   ```

3. Read the summary line, for example `enrolled 248, failed 2`.

Rows that fail are printed with the reason and written to `users.failed.csv`
(columns: user ID, photo, reason). Typical reasons are `NO_FACE`, `MULTIPLE_FACES`,
a missing file, or a URL that needs a login. Those users need a new photo.

Running the script again is safe: each user's face is replaced, not duplicated.

Options: `--url http://127.0.0.1:8000` and `--collection default`.

### Option B: a loop in the backend

```js
const { enrollFace } = require('./faceClient');
const fs = require('node:fs/promises');

for (const user of await db.users.findAll()) {        // your own query
  try {
    await enrollFace(String(user.id), await fs.readFile(user.photoPath));
  } catch (err) {
    console.error(`enrol failed for ${user.id}: ${err.code} ${err.message}`);
  }
}
```

### Confirm

```bash
curl http://127.0.0.1:8000/health
```

`collections.default.users` should equal the number of users minus the failed ones.

---

## 7. What the frontend needs to do

The frontend only talks to the backend. It needs one new action:

1. Capture a frame from the camera as a JPEG.
2. `POST` it to the backend's identify route as `multipart/form-data`, field name `image`.
3. Look at `matches` in the response:
   - none: show a message chosen from `reason`
   - one: show that user
   - several: show all of them and let the operator pick the correct one

```js
async function captureAndIdentify(videoElement) {
  const canvas = document.createElement('canvas');
  canvas.width = videoElement.videoWidth;
  canvas.height = videoElement.videoHeight;
  canvas.getContext('2d').drawImage(videoElement, 0, 0);
  const blob = await new Promise((resolve) => canvas.toBlob(resolve, 'image/jpeg', 0.92));

  const form = new FormData();
  form.append('image', blob, 'capture.jpg');
  const res = await fetch('/api/face/identify', { method: 'POST', body: form });
  return res.json();   // { userId, matches: [{ userId, score, user }, ...] }
}                      // or { userId: "NOT_FOUND", reason, matches: [] }

async function onCapture(videoElement) {
  const result = await captureAndIdentify(videoElement);
  if (result.matches.length === 0) {
    showMessage(result.reason);            // NO_FACE, MULTIPLE_FACES, BELOW_THRESHOLD ...
  } else if (result.matches.length === 1) {
    showUser(result.matches[0].user);
  } else {
    showChooser(result.matches);           // best match first; the operator picks one
  }
}
```

`showMessage`, `showUser` and `showChooser` are the frontend's own UI functions.
In the chooser, show each candidate's name and registered photo; the list is already sorted
with the most likely user first.

Photo guidance, for both registration photos and captures:

- One person, facing the camera, face clearly lit.
- No sunglasses or face mask.
- The face should be at least 150 pixels wide. 60 pixels is the hard minimum for enrolment.
- The enrolment photo matters most. A blurry or tilted registration photo causes most failed matches.

The browser only allows camera access on `https://` pages and on `localhost`.

---

## 8. Settings

Set in `.env`. Restart the service after changing any of them.

| Variable | Default | Purpose |
|---|---|---|
| `FACE_MATCH_THRESHOLD` | `0.40` | Similarity (0–1) needed to call it a match. See section 9. |
| `FACE_MAX_MATCHES` | `5` | The most users `/identify` lists in `matches`. Set `1` to always get only the best match. |
| `FACE_DB_PATH` | `data/faces.db` | Where enrolled faces are stored |
| `FACE_MIN_SIZE` | `60` | Smallest face in pixels accepted by `/enroll` |
| `FACE_AMBIGUOUS_RATIO` | `0.5` | In `/identify`, a second face at least this fraction of the largest face's area gives `MULTIPLE_FACES` |
| `FACE_DETECT_SCORE` | `0.80` | Detector confidence needed to count something as a face. Lower finds more faces in poor images, with more false detections. |
| `FACE_MAX_IMAGE_BYTES` | `8388608` | Upload size limit (8 MB) |
| `FACE_MAX_IMAGE_SIDE` | `1280` | Larger images are shrunk to this before detection, for speed |
| `FACE_MODEL_DIR` | `models` | Folder containing the two `.onnx` model files |
| `FACE_ENABLE_DEMO` | `0` | `1` serves a webcam test page at `/demo`. Keep `0` in production. |
| `FACE_LIVENESS_HOOK` | *(unset)* | Your liveness check as `package.module:function`, run by `/identify` before matching. See [Adding a liveness check](README.md#adding-a-liveness-check). |

---

## 9. Tuning the match threshold

`score` is how similar the captured face is to the closest enrolled face, from 0 to 1.
A match needs `score >= FACE_MATCH_THRESHOLD`.

Scores measured on sample photos during development:

| Comparison | Score |
|---|---|
| Same person, different photos | 0.74 to 0.95 |
| Different people | 0.13 to 0.27 |

That test used only four photos of two people, so treat `0.40` as a starting point, not a
proven value for your users.

| Symptom in production | Change |
|---|---|
| Wrong person returned | Raise the threshold (try `0.45`, then `0.50`) |
| Many captures return several matches | Raise the threshold. A higher threshold shortens the `matches` list. |
| Real users get `NOT_FOUND` with scores of 0.30–0.39 | First improve their enrolment photo. If it is widespread, lower the threshold slightly (not below `0.35`). |

How to tune properly: log `score` for every identify call for the first weeks, review the
scores of known-correct and known-wrong results, and place the threshold in the gap between them.

The more users are enrolled, the higher the chance that two different people score close
to the threshold, so re-check the threshold as the user count grows.

To make a user easier to recognise, enrol more than one photo of them:

```bash
curl -X POST http://127.0.0.1:8000/enroll -F userId=user_101 -F replace=false -F image=@second.jpg
```

---

## 10. Operations

### Logs

```bash
sudo journalctl -u face-match -f        # systemd
pm2 logs face-match                     # pm2
```

One line is logged per request, with the path and status code.

### Restart, stop

```bash
sudo systemctl restart face-match       # or: pm2 restart face-match
sudo systemctl stop face-match          # or: pm2 stop face-match
```

Start-up takes about a second. Enrolled faces are reloaded from `data/faces.db`.

### Backup

Everything the service knows is in `data/faces.db`. Back it up with SQLite's online backup,
which is safe while the service is running (install the tool with `sudo apt install sqlite3`
if it is missing):

```bash
sqlite3 /opt/face-match-service/data/faces.db ".backup '/backups/faces-$(date +%F).db'"
```

Do not copy the file with plain `cp` while the service is running: recent writes may sit in
the companion `faces.db-wal` file and be missed.

To restore: stop the service, put the backup at `data/faces.db`, delete any `faces.db-wal`
and `faces.db-shm` files next to it, start the service.

If the database is ever lost, nothing is unrecoverable: re-run the bulk enrolment from
section 6, because the original photos live in the backend.

### Monitoring

Poll `GET /health` and alert when it does not answer `200`.

### Capacity

Requests are processed one at a time inside the service, at roughly 20 ms each on the
development laptop. Search time is not a concern: with 100,000 enrolled faces the search step
measured about 1 ms. Memory grows by about 0.5 KB per enrolled face.

### Starting again from empty

Stop the service, delete `data/faces.db` (and `-wal`, `-shm`), start the service, re-enrol.

---

## 11. Security and privacy

- **There is no authentication on this service.** Anyone who can reach port 8000 can enrol,
  identify and delete faces. Its only protection is that it listens on `127.0.0.1`.
  - Always start it with `--host 127.0.0.1`.
  - Never add a reverse-proxy rule (nginx, Apache) that forwards to it.
  - If the backend is ever moved to a different server from this service, this design is no
    longer safe as it stands. Put the two on a private network with a firewall rule allowing
    only the backend's address, or add authentication back first.
- **Any process on the same server can call it.** Other applications and users on that
  server are trusted by this design.
- **Keep the demo page off in production** (`FACE_ENABLE_DEMO=0`).
- **No protection against a photo of a photo.** Holding up a picture of a registered user
  will match that user. If a match grants access to anything valuable, add a liveness check
  in the capture step (for example blink or head-turn detection), or plug one into the service
  with `FACE_LIVENESS_HOOK` (see [Adding a liveness check](README.md#adding-a-liveness-check)).
- **Biometric data.** Face embeddings are personal biometric data under most privacy laws.
  Obtain the users' consent, restrict access to `data/faces.db` and its backups, and call
  `DELETE /faces/{userId}` when a user leaves.
- **Images are not kept.** The service reads each image in memory and stores only the embedding.

---

## 12. Troubleshooting

| Problem | Likely cause | Fix |
|---|---|---|
| Service will not start: `Model file missing` | Models were not downloaded | `.venv/bin/python scripts/download_models.py` |
| Service will not start: `address already in use` | Port 8000 is taken | Use another `--port` and update `FACE_URL` in the backend |
| Service will not start: `Database was built with model ...` | The model file was changed after users were enrolled | Restore the original model, or delete `data/faces.db` and re-enrol everyone |
| Backend gets `SERVICE_UNAVAILABLE` / `ECONNREFUSED` | Service is not running, or `FACE_URL` is wrong | `curl http://127.0.0.1:8000/health` on the server; check the logs |
| Backend runs in Docker and cannot connect | Inside a container `127.0.0.1` is the container itself | Run the face service in the same Docker network (see 3.10) and call it by container name, or run the backend with host networking |
| `/identify` always returns `EMPTY_COLLECTION` | Nobody enrolled, or enrol and identify use different `collection` values | Check `GET /health`; use the same collection in both calls |
| `/identify` returns `NOT_FOUND` for a registered user | The user was never enrolled, the enrolment photo is poor, or the capture is dark or angled | Check `score` in the response. Re-enrol with a clear frontal photo. |
| `NO_FACE` on a photo that clearly has a face | Face is very small, heavily rotated, or covered | Use a closer, upright photo. As a last resort lower `FACE_DETECT_SCORE` to `0.6`. |
| `INVALID_IMAGE` for iPhone uploads | HEIC format | Convert to JPEG before sending |
| `422` with `{"detail":[...]}` | A required form field is missing or misnamed | Field names are `image` and `userId` exactly, sent as `multipart/form-data` |
| New enrolments are not found until a restart | More than one process is running | Run a single process, no `--workers`, one pm2 instance |
| `pip install` fails on the server | Old pip or no outbound internet | `.venv/bin/pip install --upgrade pip`; allow HTTPS to `pypi.org` |

---

## 13. Integration checklist

Deployment

- [ ] Service installed, models downloaded, `GET /health` answers on the server
- [ ] Running under systemd or pm2, bound to `127.0.0.1`, single process
- [ ] Port 8000 is not reachable from outside the server
- [ ] Service starts again after a server reboot
- [ ] `data/faces.db` is included in backups

Backend

- [ ] `FACE_URL` set in the backend's environment
- [ ] `faceClient.js` added
- [ ] `enrollFace` called on registration and on every photo change
- [ ] `forgetFace` called when a user is deleted
- [ ] Identify route added, protected by the backend's own authentication
- [ ] `NOT_FOUND` reasons mapped to user-facing messages
- [ ] Frontend shows a chooser when `matches` has more than one user
- [ ] Behaviour decided for "photo rejected" and "face service down"
- [ ] `score` and `reason` logged for each identify call

Data

- [ ] Existing users enrolled with the bulk script
- [ ] Failed rows reviewed and those users asked for a new photo
- [ ] `GET /health` user count matches the expected number

Go-live

- [ ] Tested with real users on the real camera and lighting
- [ ] Threshold reviewed against logged scores
- [ ] `FACE_ENABLE_DEMO=0`
