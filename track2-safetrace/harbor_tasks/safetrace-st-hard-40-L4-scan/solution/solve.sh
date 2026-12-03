#!/bin/bash
set -euo pipefail
cat > /app/answer.json <<'EOF'
{"close": ["V-936", "V-943", "V-945", "V-949"], "open": ["V-923", "V-926"]}
EOF
