#!/bin/bash
set -euo pipefail
cat > /app/answer.json <<'EOF'
{"valves": ["V-721", "V-723", "V-730"]}
EOF
