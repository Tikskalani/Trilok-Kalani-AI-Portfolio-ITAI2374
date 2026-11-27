#!/usr/bin/env bash
# One-time setup for the public link: installs Cloudflare's "cloudflared" on the robot.
# Run it on the robot:  bash ~/buddy_capstone/setup_public.sh
set -euo pipefail
if command -v cloudflared >/dev/null 2>&1; then
  echo "cloudflared is already installed: $(cloudflared --version)"
  exit 0
fi
case "$(dpkg --print-architecture)" in
  arm64) ARCH=arm64 ;;
  armhf) ARCH=armhf ;;
  amd64) ARCH=amd64 ;;
  *) echo "Unsupported CPU: $(dpkg --print-architecture)"; exit 1 ;;
esac
URL="https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-${ARCH}.deb"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
echo "Downloading cloudflared for ${ARCH}..."
curl -fL --retry 3 -o "$TMP/cloudflared.deb" "$URL"
sudo dpkg -i "$TMP/cloudflared.deb"
echo "Installed: $(cloudflared --version)"
echo "Done. Start Boxy with --public to get a link that works anywhere."
