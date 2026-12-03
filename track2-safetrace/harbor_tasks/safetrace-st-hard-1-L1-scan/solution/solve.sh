#!/bin/bash
set -euo pipefail
cat > /app/answer.json <<'EOF'
{"valves": ["V-211", "V-216", "V-226", "V-234", "V-237", "V-239"]}
EOF
