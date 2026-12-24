---
checked: 2026-12
news: https://docs.docker.com/build/release-notes/
match:
  - Dockerfile
  - "**/Dockerfile"
  - compose.yaml
  - docker-compose.yml
---
# Docker

Checked against Docker Engine and BuildKit as of 2026.

## Check with
`docker build .` (or the project's build target), and `hadolint Dockerfile` if installed.

## Avoid, and do this instead
- **`FROM image:latest` or no tag.** Builds change under you. Pin a version tag, and a digest for production images.
- **Running as root.** Add a user and switch to it with `USER` before `CMD`.
- **Secrets in `ENV`, `ARG` or a copied file** (`.env`, keys). They stay in the image layers. Use build secrets (`RUN --mount=type=secret`) and runtime secrets.
- **`COPY . .` without a `.dockerignore`.** It ships `.git`, `.env` and `node_modules`. Add a `.dockerignore`.
- **`apt-get install` without `--no-install-recommends` and cleanup** in the same `RUN`. Bigger images and stale package lists.
- **`ADD https://...`.** Download with a pinned checksum instead, or `COPY` a vetted file.
