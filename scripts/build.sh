#!/bin/bash
# "Збірка" Python-застосунку: пакуємо код і шаблони в архів dist/ + файл з інформацією про збірку.
set -euo pipefail
cd "$(dirname "$0")/.."

rm -rf dist && mkdir -p dist
VERSION="${GITHUB_SHA:-local}"
tar -czf "dist/dictionary-app-${VERSION:0:7}.tar.gz" app.py storage.py templates static requirements.txt
{
  echo "build ok"
  echo "commit: ${VERSION}"
  echo "date:   $(date -u +%Y-%m-%dT%H:%M:%SZ)"
  echo "python: $(python --version 2>&1)"
} > dist/build-info.txt
ls -l dist
