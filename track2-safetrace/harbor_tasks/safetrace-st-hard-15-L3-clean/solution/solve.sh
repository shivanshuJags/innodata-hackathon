#!/bin/bash
set -euo pipefail
cat > /app/answer.json <<'EOF'
{"close": ["V-113", "V-121", "V-130", "V-133"]}
EOF
