#!/bin/bash
set -euo pipefail
cat > /app/answer.json <<'EOF'
{"valves": ["CK-717", "CK-718", "CK-721"]}
EOF
