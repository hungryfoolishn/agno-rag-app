#!/bin/bash
# 统一走 gh-proxy 前缀拉取，然后打回原名
set -x
P="gh-proxy.com/docker"
IMAGES=(
  "wechatopenai/weknora-ui:latest"
  "wechatopenai/weknora-app:latest"
  "wechatopenai/weknora-docreader:latest"
  "paradedb/paradedb:v0.25.11-pg17"
  "redis:7.0-alpine"
  "langfuse/langfuse:3"
  "langfuse/langfuse-worker:3"
  "clickhouse/clickhouse-server:24.8"
  "pgsty/minio:RELEASE.2026-08-04T00-00-00Z"
  "python:3.12-slim"
  "node:20-alpine"
  "nginx:alpine"
)
for img in "${IMAGES[@]}"; do
  echo "==== pulling $img ===="
  docker pull --quiet "$P/$img" && docker tag "$P/$img" "$img" || echo "!!!! FAILED: $img"
done
echo "ALL DONE"
