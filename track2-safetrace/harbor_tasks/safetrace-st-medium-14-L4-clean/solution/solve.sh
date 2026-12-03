#!/bin/bash
set -euo pipefail
cat > /app/answer.json <<'EOF'
{"close": ["V-914", "V-927", "V-933"], "open": ["V-911", "V-929"]}
EOF
