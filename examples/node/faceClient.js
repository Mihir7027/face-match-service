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

function authHeaders() {
  const key = process.env.FACE_API_KEY;
  return key ? { 'X-API-Key': key } : {};
}

async function request(method, path, form) {
  let res;
  try {
    res = await fetch(FACE_URL + path, {
      method,
      body: form,
      headers: authHeaders(),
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
