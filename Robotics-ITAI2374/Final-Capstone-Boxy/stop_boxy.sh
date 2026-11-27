#!/usr/bin/env bash
# Stops Boxy (and any old SunFounder example) and waits until the camera and GPIO pins are free.
# Run it on the robot:  bash ~/buddy_capstone/stop_boxy.sh
PATTERN='[p]ython3 -m bud[d]y|[p]idog/examples'
sudo pkill -f "$PATTERN"
for _ in $(seq 1 10); do
  pgrep -f "$PATTERN" >/dev/null || break
  sleep 1
done
if pgrep -f "$PATTERN" >/dev/null; then
  echo "Still running after 10 seconds, forcing it to stop..."
  sudo pkill -9 -f "$PATTERN"
  sleep 2
fi
echo "Python programs still running (should be none):"
pgrep -af python3 || echo "  none"
echo "Boxy is stopped. The camera and sensors are free."
