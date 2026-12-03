#!/bin/bash
set -uo pipefail
mkdir -p /logs/verifier
python3 /tests/checker.py /tests/key.json /app/answer.json /logs/verifier
