#!/usr/bin/env bash
set -euo pipefail

# Builds the Lambda deployment package into build/. Lambda runs on Amazon Linux, not
# macOS, and pymongo ships an optional C extension — so dependencies are downloaded as
# prebuilt manylinux wheels rather than copied from the local (macOS) .venv.
cd "$(dirname "$0")"

rm -rf build
mkdir -p build

.venv/bin/python -m pip install \
  -r requirements.txt \
  --platform manylinux2014_x86_64 \
  --target build \
  --python-version 3.12 \
  --implementation cp \
  --only-binary=:all: \
  --upgrade

cp -R database.py router.py handlers models repositories services build/
