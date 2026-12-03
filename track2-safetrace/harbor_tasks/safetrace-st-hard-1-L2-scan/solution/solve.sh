#!/bin/bash
set -euo pipefail
cat > /app/answer.json <<'EOF'
{"sources": ["H-220", "T-215"]}
EOF
