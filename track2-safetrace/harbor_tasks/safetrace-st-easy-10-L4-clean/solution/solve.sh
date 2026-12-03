#!/bin/bash
set -euo pipefail
cat > /app/answer.json <<'EOF'
{"close": ["V-716", "V-718", "V-728"], "open": ["V-715", "V-727"]}
EOF
