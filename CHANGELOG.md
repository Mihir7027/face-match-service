# Changelog

All notable changes to Face Match Service are listed here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- `FACE_LIVENESS_HOOK` lets you plug in your own liveness check. `/identify` calls it before matching and answers `LIVENESS_FAILED` when it says the face isn't live ([#9](https://github.com/Mihir7027/face-match-service/issues/9)).
- `POST /verify` compares the faces in two uploaded photos and returns `matched`, `score` and `threshold`, without enrolling or storing anything ([#16](https://github.com/Mihir7027/face-match-service/issues/16)).

## [1.2.0] - 2026-12-03

### Added

- A Dockerfile, and a ready-made image on GitHub Container Registry: `ghcr.io/mihir7027/face-match-service`. It includes both models and is built for amd64 and arm64.
- Every pull request now builds the image and checks that it can enrol and identify a face. Each release publishes the image with the tags `X.Y.Z`, `X.Y`, `X` and `latest`.
- Dependabot updates for the Docker base image.

### Changed

- The README and the integration guide explain how to run the service with Docker, without cloning the repository.

## [1.1.0] - 2026-12-03

### Added

- `GET /health` now includes `version`, the release that is running.
- Automated tests on Python 3.11, 3.12, 3.13 and 3.14 for every pull request.
- Dependabot updates for Python packages and GitHub Actions.
- This changelog, and a Versioning section in the README.

### Changed

- **Python 3.11 or newer is now required** (1.0.0 said 3.9). Python 3.9 and 3.10 are past end-of-life, and current FastAPI and NumPy releases need 3.11.
- The packages the service uses directly (FastAPI, OpenCV, NumPy and the rest) are pinned to exact versions in `requirements.txt`. Their own dependencies aren't locked yet, so those can still change between installs.
- The README links to a step-by-step Node.js tutorial on DEV.

## [1.0.0] - 2026-12-02

First public release.

### Added

- `POST /enroll`, `POST /identify`, `DELETE /faces/{userId}` and `GET /health`.
- Face detection with YuNet and 128-number embeddings with SFace, both from the OpenCV Model Zoo, running on CPU.
- SQLite storage of embeddings (never photos) with an in-memory search index.
- Collections, a webcam demo page, a bulk enrolment script, and a Node.js client with an Express example.

[Unreleased]: https://github.com/Mihir7027/face-match-service/compare/v1.2.0...HEAD
[1.2.0]: https://github.com/Mihir7027/face-match-service/releases/tag/v1.2.0
[1.1.0]: https://github.com/Mihir7027/face-match-service/compare/v1.0.0...v1.1.0
[1.0.0]: https://github.com/Mihir7027/face-match-service/releases/tag/v1.0.0
