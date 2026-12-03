#!/bin/bash
set -euo pipefail
cat > /app/answer.json <<'EOF'
{"sources": ["H-213", "H-216", "K-205"]}
EOF
