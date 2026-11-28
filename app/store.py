"""Embedding storage: SQLite on disk, mirrored in memory for fast search.

The in-memory copy means the service must run as a single process.
A brute-force search over 100k faces takes a few milliseconds, so one
process is enough for this workload.
"""
import sqlite3
import threading
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np


class ModelMismatch(RuntimeError):
    pass


class FaceStore:
    def __init__(self, path: Path, model_id: str) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._db = sqlite3.connect(str(path), check_same_thread=False)
        self._db.executescript(
            """
            PRAGMA journal_mode = WAL;
            CREATE TABLE IF NOT EXISTS faces (
                id         INTEGER PRIMARY KEY AUTOINCREMENT,
                collection TEXT NOT NULL,
                user_id    TEXT NOT NULL,
                embedding  BLOB NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE INDEX IF NOT EXISTS faces_owner ON faces (collection, user_id);
            CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
            """
        )
        self._check_model(model_id)
        # collection -> (user ids, matrix with one embedding per row)
        self._index: Dict[str, Tuple[List[str], np.ndarray]] = {}
        self._load()

    def _check_model(self, model_id: str) -> None:
        row = self._db.execute("SELECT value FROM meta WHERE key = 'model'").fetchone()
        if row is None:
            self._db.execute("INSERT INTO meta VALUES ('model', ?)", (model_id,))
            self._db.commit()
        elif row[0] != model_id:
            # Embeddings from different models are not comparable.
            raise ModelMismatch(
                f"Database was built with model '{row[0]}' but the service is "
                f"running '{model_id}'. Re-enrol all users into a fresh database."
            )

    def _load(self) -> None:
        grouped: Dict[str, Tuple[List[str], List[np.ndarray]]] = {}
        for collection, user_id, blob in self._db.execute(
            "SELECT collection, user_id, embedding FROM faces ORDER BY id"
        ):
            ids, vectors = grouped.setdefault(collection, ([], []))
            ids.append(user_id)
            vectors.append(np.frombuffer(blob, dtype=np.float32))
        self._index = {c: (ids, np.vstack(vs)) for c, (ids, vs) in grouped.items()}

    def _update_index(
        self, collection: str, user_id: str, drop: bool, add: Optional[np.ndarray]
    ) -> None:
        """Mirror a database change in memory.

        Builds a new (ids, matrix) pair instead of mutating the old one, so a
        search running at the same moment keeps a consistent view.
        """
        ids, matrix = self._index.get(collection, ([], None))
        if drop and user_id in ids:
            keep = np.array([u != user_id for u in ids])
            ids = [u for u in ids if u != user_id]
            matrix = matrix[keep]
        else:
            ids = list(ids)
        if add is not None:
            ids.append(user_id)
            row = add.astype(np.float32)[None, :]
            matrix = row if matrix is None else np.vstack([matrix, row])
        if ids:
            self._index[collection] = (ids, matrix)
        else:
            self._index.pop(collection, None)

    def enroll(self, collection: str, user_id: str, embedding: np.ndarray, replace: bool) -> int:
        """Store a face for the user. Returns how many faces the user now has."""
        with self._lock:
            with self._db:
                if replace:
                    self._db.execute(
                        "DELETE FROM faces WHERE collection = ? AND user_id = ?",
                        (collection, user_id),
                    )
                self._db.execute(
                    "INSERT INTO faces (collection, user_id, embedding) VALUES (?, ?, ?)",
                    (collection, user_id, embedding.astype(np.float32).tobytes()),
                )
            self._update_index(collection, user_id, drop=replace, add=embedding)
            return self._index[collection][0].count(user_id)

    def delete(self, collection: str, user_id: str) -> int:
        """Remove every face of the user. Returns how many were removed."""
        with self._lock:
            with self._db:
                removed = self._db.execute(
                    "DELETE FROM faces WHERE collection = ? AND user_id = ?",
                    (collection, user_id),
                ).rowcount
            if removed:
                self._update_index(collection, user_id, drop=True, add=None)
            return removed

    def search(
        self, collection: str, embedding: np.ndarray, threshold: float, limit: int
    ) -> Optional[Tuple[float, List[Tuple[str, float]]]]:
        """Compare a face against a collection.

        Returns None when the collection is empty. Otherwise returns the best
        cosine similarity found, and the users scoring at or above `threshold`
        as (user id, score) pairs, best first, at most `limit` of them. A user
        with several photos appears once, with their best score.
        """
        entry = self._index.get(collection)  # tuple swap is atomic, no lock needed
        if entry is None:
            return None
        ids, matrix = entry
        scores = matrix @ embedding
        hits = np.flatnonzero(scores >= threshold)
        # Stable sort, so equal scores keep enrolment order.
        hits = hits[np.argsort(-scores[hits], kind="stable")]
        matches: List[Tuple[str, float]] = []
        seen = set()
        for i in hits:
            user_id = ids[i]
            if user_id in seen:
                continue
            seen.add(user_id)
            matches.append((user_id, float(scores[i])))
            if len(matches) == limit:
                break
        return float(scores.max()), matches

    def stats(self) -> Dict[str, Dict[str, int]]:
        return {
            c: {"users": len(set(ids)), "faces": len(ids)}
            for c, (ids, _) in self._index.items()
        }

    def close(self) -> None:
        self._db.close()
