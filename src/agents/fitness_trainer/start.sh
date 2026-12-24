#!/bin/bash
# Start the trainer for your Mac and iPhone:  bash src/agents/fitness_trainer/start.sh
cd "$(dirname "$0")/../../.." || exit 1
source .venv/bin/activate || exit 1

address=$(ipconfig getifaddr en0 2>/dev/null)
echo "On this Mac:     http://localhost:8501"
[ -n "$address" ] && echo "On your iPhone:  http://$address:8501"
grep -q '^TRAINER_PIN=' .env 2>/dev/null || echo "Add TRAINER_PIN to .env to use your iPhone."

keep_awake=""
command -v caffeinate >/dev/null && keep_awake="caffeinate -i"
fonts="https://fonts.googleapis.com/css2?family=Barlow"
$keep_awake streamlit run src/agents/fitness_trainer/app.py \
  --server.address 0.0.0.0 --server.port "${PORT:-8501}" --server.headless true \
  --client.toolbarMode minimal --browser.gatherUsageStats false \
  --theme.baseRadius 4px --theme.buttonRadius 4px \
  --theme.font "Barlow:$fonts:wght@400;600;700&display=swap, sans-serif" \
  --theme.headingFont "'Barlow Condensed':$fonts+Condensed:wght@600;700&display=swap, sans-serif"
