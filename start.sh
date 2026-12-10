#!/data/data/com.termux/files/usr/bin/bash
# Termux start script
cd "$(dirname "$0")"
echo "LocalShare Hub start ho raha hai..."
python3 server.py 8000
