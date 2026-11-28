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
