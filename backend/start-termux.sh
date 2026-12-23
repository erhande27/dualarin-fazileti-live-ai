#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
if [ ! -f .env ]; then
  echo "HATA: .env yok. Önce bash setup-termux.sh çalıştır."
  exit 1
fi
exec python -m uvicorn app:app --host 127.0.0.1 --port 8000
