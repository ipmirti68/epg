
from urllib.parse import urlencode
from pathlib import Path

BASE = "http://me.mdmfista.com:80/play/live.php"

MAC = "00:1A:79:F5:CE:D7"
TOKEN = "wIZQXtaEUX"

GIRIS = Path("channels.txt")
CIKIS = Path("Stream-M3U.m3u")

if not GIRIS.exists():
    raise FileNotFoundError("channels.txt bulunamadı!")

with GIRIS.open(encoding="utf-8") as f:
    ids = list(dict.fromkeys(
        x.strip() for x in f
        if x.strip().isdigit()
    ))

if not ids:
    raise ValueError("channels.txt içinde sayısal ID bulunamadı!")

with CIKIS.open("w", encoding="utf-8") as f:
    f.write("#EXTM3U\n")

    for kod in ids:
        params = {
            "mac": MAC,
            "stream": kod,
            "extension": "ts",
            "play_token": TOKEN
        }

        f.write(f'#EXTINF:-1,Stream {kod}\n')
        f.write(BASE + "?" + urlencode(params) + "\n")

print(f"{len(ids)} kanal oluşturuldu.")
print(f"Dosya: {CIKIS}")
