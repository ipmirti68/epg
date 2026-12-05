import requests
import gzip
import io
import re
import xml.etree.ElementTree as ET

SOURCES = [
    "https://epgshare01.online/epgshare01/epg_ripper_TR1.xml.gz",
    "https://epgshare01.online/epgshare01/epg_ripper_TR3.xml.gz",
    "https://www.open-epg.com/files/turkey1.xml.gz",
    "https://www.open-epg.com/files/turkey2.xml.gz",
    "https://www.open-epg.com/files/turkey3.xml.gz",
    "https://www.open-epg.com/files/turkey4.xml.gz",
]

HEADERS = {"User-Agent": "Mozilla/5.0 MIRTI68-EPG-KONTROL"}

for url in SOURCES:
    print("\n" + "=" * 70)
    print("KAYNAK:", url)
    print("=" * 70)
    try:
        r = requests.get(url, headers=HEADERS, timeout=180)
        r.raise_for_status()
        veri = r.content
        if veri[:2] == b"\x1f\x8b":
            veri = gzip.decompress(veri)
        print("Boyut:", len(veri) // 1024, "KB")
        stream = io.BytesIO(veri)
        bein_bulundu = 0
        spor_bulundu = 0
        for event, elem in ET.iterparse(stream, events=("end",)):
            if elem.tag == "channel":
                kid = elem.attrib.get("id", "")
                isimler = [d.text for d in elem.findall("display-name") if d.text]
                birlesik = (kid + " | " + " | ".join(isimler)).upper()
                # BEIN iceren her seyi yaz
                if "BEIN" in birlesik:
                    bein_bulundu += 1
                    print(f"  [BEIN] id='{kid}' display={isimler}")
                # SPOR icerenleri sadece say, logu sisirmesin
                elif "SPOR" in birlesik or "SPORT" in birlesik:
                    spor_bulundu += 1
                elem.clear()
            elif elem.tag == "programme":
                elem.clear()
        print(f"SONUC: BEIN kanali={bein_bulundu}  SPOR/SPORT kanali={spor_bulundu}")
        if bein_bulundu == 0:
            print(">>> BU KAYNAKTA BEIN YOK!")
    except Exception as e:
        print("HATA:", e)
