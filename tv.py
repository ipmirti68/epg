
from pathlib import Path
from urllib.parse import urlencode

BASE = "http://me.mdmfista.com:80/play/live.php"

MAC = "00:1A:79:F5:CE:D7"
TOKEN = "wIZQXtaEUX"

BASLANGIC = 195000
BITIS = 200000

CIKIS = Path("Stream-M3U.m3u")

sayac = 0

with CIKIS.open("w", encoding="utf-8", newline="\n") as f:
    f.write("#EXTM3U\n")

    for kod in range(BASLANGIC, BITIS + 1):
        params = {
            "mac": MAC,
            "stream": str(kod),
            "extension": "ts",
            "play_token": TOKEN
        }

        f.write(f'#EXTINF:-1,Stream {kod}\n')
        f.write(BASE + "?" + urlencode(params) + "\n")
        sayac += 1

print("Dosya:", CIKIS)
print("Toplam kayıt:", sayac)
print("Boyut:", CIKIS.stat().st_size)
