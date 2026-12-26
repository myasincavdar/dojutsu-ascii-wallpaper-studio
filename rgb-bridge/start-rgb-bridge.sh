#!/bin/sh
# Starts the RGB bridge on Linux and macOS: sh start-rgb-bridge.sh [options]
cd "$(dirname "$0")" || exit 1

# Packages of the distribution such as python3-openrazer belong to /usr/bin/python3, so that one comes first. On macOS
# this path can be a stub that only offers to install the developer tools.
if [ "$(uname)" != Darwin ] && [ -x /usr/bin/python3 ]; then
  pythons="/usr/bin/python3 python3"
else
  pythons="python3"
fi
for python in $pythons; do
  if "$python" -c "import sys; sys.exit(sys.version_info < (3, 8))" 2>/dev/null; then
    exec "$python" dojutsu_rgb_bridge.py --backend auto --preview "$@"
  fi
done
echo "[!] Python 3.8 or newer is required. Install the package python3 of your distribution." >&2
exit 1
