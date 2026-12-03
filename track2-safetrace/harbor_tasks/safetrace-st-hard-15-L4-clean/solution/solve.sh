#!/bin/bash
set -euo pipefail
cat > /app/answer.json <<'EOF'
{"close": ["V-113", "V-121", "V-130", "V-133"], "open": ["V-111", "V-120", "V-126"]}
EOF
