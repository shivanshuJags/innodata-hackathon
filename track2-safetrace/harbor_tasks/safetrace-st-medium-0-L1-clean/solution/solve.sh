#!/bin/bash
set -euo pipefail
cat > /app/answer.json <<'EOF'
{"valves": ["CK-720", "CK-721"]}
EOF
