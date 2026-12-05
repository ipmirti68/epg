from urllib.parse import urlencode

BASE = "http://me.mdmfista.com:80/play/live.php"

MAC = "MAC_BILGIN"
TOKEN = "TOKEN_BILGIN"

with open("channels.txt", encoding="utf-8") as f:
    ids = [x.strip() for x in f if x.strip().isdigit()]

with open("Stream.m3u", "w", encoding="utf-8") as f:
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

print(f"{len(ids)} kanal hazırlandı.")
