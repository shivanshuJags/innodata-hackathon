#!/bin/bash
set -euo pipefail
cat > /app/answer.json <<'EOF'
{"sources": ["K-709", "K-710", "K-713"]}
EOF
