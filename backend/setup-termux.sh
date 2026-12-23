#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
pkg update -y
pkg install -y python
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
if [ ! -f .env ]; then
  python - <<'PY'
import pathlib, secrets
p = pathlib.Path(".env")
p.write_text(
    "LIVE_AI_API_KEY=" + secrets.token_urlsafe(48) + chr(10)
    + "LIVE_AI_ALLOWED_ORIGINS=http://127.0.0.1:8000,http://localhost:8000" + chr(10),
    encoding="utf-8",
)
p.chmod(0o600)
print("Güvenli yerel API anahtarı oluşturuldu (.env dosyasında; ekrana yazdırılmadı).")
PY
else
  echo "Mevcut .env korundu."
fi
echo "Kurulum tamamlandı. Başlatmak için: bash start-termux.sh"
