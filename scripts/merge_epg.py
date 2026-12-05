import requests
import gzip
import re
import io
import os
import copy
import unicodedata
import xml.etree.ElementTree as ET

from datetime import datetime, timedelta, timezone
from collections import defaultdict

# =====================================================
# MIRTI68 EPG TOPLAMA - TEK DOSYA - NUMARALI tvg-id
# SADE ISIM - SIMGE / EMOJI YOK
# BEIN SPORTS DUZELTMELI
# =====================================================

M3U_URL = "https://raw.githubusercontent.com/ipmirti68/-p/main/mirti68.m3u"
OUTPUT = "epg.xml"
GUN_SAYISI = 7

SOURCES = [
    "https://epgshare01.online/epgshare01/epg_ripper_TR1.xml.gz",
    "https://epgshare01.online/epgshare01/epg_ripper_TR3.xml.gz",
    "https://www.open-epg.com/files/turkey1.xml.gz",
    "https://www.open-epg.com/files/turkey2.xml.gz",
    "https://www.open-epg.com/files/turkey3.xml.gz",
    "https://www.open-epg.com/files/turkey4.xml.gz",
]

HEADERS = {"User-Agent": "Mozilla/5.0 MIRTI68-EPG"}

# =====================================================
# SABIT EPG NUMARA HARITASI
# normalize() sonrasi isim -> epg.one / kaynak numarasi
# =====================================================
EPG_ID_MAP = {
    "TRT 1": "2598",
    "ATV": "2600",
    "KANAL D": "2605",
    "SHOW TV": "2608",
    "NOW": "9801",
    "STAR TV": "2593",
    "TV8": "2596",
    "KANAL 7 FHD": "3956",
    "KANAL 7 HD": "3957",
    "KANAL 7": "3956",
    "BEYAZ TV": "2668",
    "TEVE2": "2607",
    "TV4": "3819",
    "360 TV": "3964",
    "360": "3964",
    "A2 TV": "3961",
    "A2": "3961",
    "TV 8 5": "2614",
    "TV85": "2614",
    "DMAX": "2602",
    "TLC": "3968",
    "TRT TURK": "2951",
    "TRT AVAZ": "3858",
    "TRT 2": "3939",
    "ATV AVRUPA": "3941",
    "SHOW MAX": "3943",
    "EURO D": "3945",
    "EURO STAR": "3947",
    "TV8 INT": "3950",
    "KANAL 7 INT": "3958",
    # Varyantlar - ayni numaraya gitsin
    "TRT1": "2598",
    "ATV HD": "2600",
    "KANAL D HD": "2605",
    "SHOW TV HD": "2608",
    "NOW TV": "9801",
    "STAR TV HD": "2593",
    "TV8 HD": "2596",
    "BEYAZ TV HD": "2668",
    "TEVE 2": "2607",
    "TV 4": "3819",
    "360 TV HD": "3964",
    "A2 TV HD": "3961",
    "TV8 5": "2614",
    "DMAX HD": "2602",
    "TLC HD": "3968",
    # BEIN SPORTS - TUM VARYANTLAR
    "BEIN SPORTS 1": "2616",
    "BEIN SPORTS 2": "2617",
    "BEIN SPORTS 3": "2618",
    "BEIN SPORTS 4": "2619",
    "BEIN SPORTS 5": "2620",
    "BEIN SPORTS MAX 1": "2621",
    "BEIN SPORTS MAX 2": "2622",
    "BEIN SPORTS HABER": "2623",
    "BEIN SPORT 1": "2616",
    "BEIN SPORT 2": "2617",
    "BEIN SPORT 3": "2618",
    "BEIN SPORT 4": "2619",
    "BEIN SPORT 5": "2620",
    "BEIN SPORT MAX 1": "2621",
    "BEIN SPORT MAX 2": "2622",
    "BEIN 1": "2616",
    "BEIN 2": "2617",
    "BEIN 3": "2618",
    "BEIN 4": "2619",
    "BEIN 5": "2620",
    "BEIN MAX 1": "2621",
    "BEIN MAX 2": "2622",
    "BEIN HABER": "2623",
    "BEIN SPORTS HD 1": "2616",
    "BEIN SPORTS HD 2": "2617",
    "BEIN SPORTS HD 3": "2618",
    "BEIN SPORTS HD 4": "2619",
    "BEIN SPORTS HD 5": "2620",
    "BEIN SPORTS 1 HD": "2616",
    "BEIN SPORTS 2 HD": "2617",
    "BEIN SPORTS 3 HD": "2618",
    "BEIN SPORTS 4 HD": "2619",
    "BEIN SPORTS 5 HD": "2620",
    "BEIN SPORTS MAX 1 HD": "2621",
    "BEIN SPORTS MAX 2 HD": "2622",
}

def sade_isim_yap(text):
    if not text:
        return ""
    text = text.upper().strip()
    ceviri = {"İ": "I", "İ": "I", "Ş": "S", "Ğ": "G", "Ü": "U", "Ö": "O", "Ç": "C"}
    for eski, yeni in ceviri.items():
        text = text.replace(eski, yeni)
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c))
    text = re.sub(r"[^A-Z0-9 ]", " ", text)
    return " ".join(text.split())

def guzel_isim_yap(text):
    sade = sade_isim_yap(text)
    kelimeler = [x for x in sade.split() if x not in {"HD", "FHD", "UHD", "4K", "SD", "HEVC", "H265"}]
    sade = " ".join(kelimeler)
    if sade == "TRT 1":
        return "TRT1"
    return sade

def normalize(text):
    text = sade_isim_yap(text)
    temizlenecek = {"HD", "FHD", "UHD", "4K", "SD", "HEVC", "H265"}
    kelimeler = [x for x in text.split() if x not in temizlenecek]
    return " ".join(kelimeler)

def normalize_keep_hd(text):
    return sade_isim_yap(text)

def bein_numara_bul(normalize_edilmis_isim):
    # "BEIN SPORTS HD 1" / "BEIN 1" / "BEIN SPORT MAX 2" gibi her hali yakala
    # normalize_edilmis_isim zaten HD'siz gelir, ama ham hali de buraya gelebilir
    t = normalize(normalize_edilmis_isim)
    if "BEIN" not in t:
        return None
    # MAX once kontrol et, yoksa "MAX 1" -> "1" diye yanlis eslesir
    if "MAX" in t:
        m = re.search(r"MAX\s*(\d+)", t)
        if m:
            return {"1": "2621", "2": "2622"}.get(m.group(1))
        return None
    if "HABER" in t:
        return "2623"
    m = re.search(r"BEIN(?:\s+SPORTS?)?\s*(\d+)", t)
    if m:
        return {"1": "2616", "2": "2617", "3": "2618", "4": "2619", "5": "2620"}.get(m.group(1))
    return None

def m3u_kanallarini_al():
    print("\n[M3U] Liste indiriliyor...")
    r = requests.get(M3U_URL, headers=HEADERS, timeout=60)
    r.raise_for_status()
    satirlar = r.text.splitlines()
    kanallar = {}
    bulunan = 0
    sabit_eslesen = 0
    for satir in satirlar:
        if not satir.startswith("#EXTINF"):
            continue
        ad = satir.split(",", 1)
        if len(ad) < 2:
            continue
        kanal_adi_ham = ad[1].strip()
        kanal_adi = guzel_isim_yap(kanal_adi_ham)
        tvg = re.search(r'tvg-id="([^"]*)"', satir, re.IGNORECASE)
        m3u_id = tvg.group(1).strip() if tvg else ""
        # 1. ONCELIK: Sabit harita - HD'li haliyle dene, sonra HD'siz haliyle dene
        # NOT: kanal_adi zaten HD'siz, o yuzden ham ismi de dene
        anahtar_ham_hd = normalize_keep_hd(kanal_adi_ham)
        anahtar_hd = normalize_keep_hd(kanal_adi)
        anahtar = normalize(kanal_adi)
        if anahtar_ham_hd in EPG_ID_MAP:
            kanal_id = EPG_ID_MAP[anahtar_ham_hd]
            sabit_eslesen += 1
        elif anahtar_hd in EPG_ID_MAP:
            kanal_id = EPG_ID_MAP[anahtar_hd]
            sabit_eslesen += 1
        elif anahtar in EPG_ID_MAP:
            kanal_id = EPG_ID_MAP[anahtar]
            sabit_eslesen += 1
        # 1B. BEIN FUZZY - haritada yoksa bile BEIN + numara yakala
        elif bein_numara_bul(anahtar_ham_hd):
            kanal_id = bein_numara_bul(anahtar_ham_hd)
            sabit_eslesen += 1
        # 2. ONCELIK: M3U'daki tvg-id - sayiysa aynen koru
        elif m3u_id:
            kanal_id = m3u_id
        # 3. ONCELIK: Eski davranis - normalize isim
        else:
            kanal_id = anahtar
        if not anahtar or not kanal_id:
            continue
        if anahtar not in kanallar:
            kanallar[anahtar] = {"id": kanal_id, "name": kanal_adi}
            bulunan += 1
            # DEBUG: M3U'daki BEIN isimlerini logda goster
            if "BEIN" in anahtar:
                print(f"[M3U-BEIN] ham='{kanal_adi_ham}' -> anahtar='{anahtar}' -> id={kanal_id} m3u_id={m3u_id}")
    print("[M3U] Kanal sayisi:", bulunan)
    print("[M3U] Sabit numaraya kilitlenen:", sabit_eslesen)
    if not kanallar:
        raise Exception("M3U listesinden kanal okunamadi!")
    return kanallar

def tarih_al(deger):
    try:
        return datetime.strptime(deger[:14], "%Y%m%d%H%M%S")
    except Exception:
        return None

def kaynak_indir(url):
    r = requests.get(url, headers=HEADERS, timeout=180)
    r.raise_for_status()
    veri = r.content
    if veri[:2] == b"\x1f\x8b":
        veri = gzip.decompress(veri)
    return veri

def kaynak_isle(url, hedefler, programlar, kanal_sayaci):
    print("\n[INDIR]", url)
    veri = kaynak_indir(url)
    kaynak_kanallar = {}
    eslesen = 0
    program_sayisi = 0
    hedef_index = defaultdict(list)
    for isim, bilgi in hedefler.items():
        hedef_index[isim].append(bilgi)
    hedef_id_set = {b["id"] for b in hedefler.values()}
    kaynak_id_esleme = {}
    simdi = datetime.now(timezone.utc).replace(tzinfo=None)
    bitis = simdi + timedelta(days=GUN_SAYISI)
    stream = io.BytesIO(veri)
    for event, elem in ET.iterparse(stream, events=("end",)):
        if elem.tag == "channel":
            kaynak_id = elem.attrib.get("id", "")
            if kaynak_id in hedef_id_set:
                kaynak_id_esleme[kaynak_id] = kaynak_id
                eslesen += 1
                kaynak_kanallar[kaynak_id] = True
                elem.clear()
                continue
            isimler = []
            for d in elem.findall("display-name"):
                if d.text:
                    isimler.append(normalize(d.text))
                    isimler.append(normalize_keep_hd(d.text))
            bulunanlar = set()
            for isim in isimler:
                if isim in hedef_index:
                    for bilgi in hedef_index[isim]:
                        bulunanlar.add(bilgi["id"])
            # BEIN FUZZY: kaynak ismi BEIN iceriyorsa numaradan eslestir
            if not bulunanlar:
                for isim in isimler:
                    bein_id = bein_numara_bul(isim)
                    if bein_id and bein_id in hedef_id_set:
                        bulunanlar.add(bein_id)
                        break
            if len(bulunanlar) == 1:
                hedef_id = next(iter(bulunanlar))
                kaynak_id_esleme[kaynak_id] = hedef_id
                eslesen += 1
                if hedef_id not in kaynak_kanallar:
                    kaynak_kanallar[hedef_id] = True
                # DEBUG: Kaynakta BEIN nasil geldi goster
                if hedef_id in {"2616", "2617", "2618", "2619", "2620", "2621", "2622", "2623"}:
                    print(f"[KAYNAK-BEIN] kaynak_id='{kaynak_id}' isimler={isimler} -> hedef={hedef_id}")
            elem.clear()
        elif elem.tag == "programme":
            kaynak_id = elem.attrib.get("channel", "")
            hedef_id = kaynak_id_esleme.get(kaynak_id)
            if hedef_id:
                baslangic = tarih_al(elem.attrib.get("start", ""))
                bitis_tarihi = tarih_al(elem.attrib.get("stop", ""))
                if baslangic and bitis_tarihi and baslangic <= bitis and bitis_tarihi >= simdi:
                    yeni = copy.deepcopy(elem)
                    yeni.attrib["channel"] = hedef_id
                    baslik = yeni.findtext("title", default="")
                    anahtar = (hedef_id, yeni.attrib.get("start", ""), yeni.attrib.get("stop", ""), normalize(baslik))
                    if anahtar not in programlar:
                        programlar[anahtar] = yeni
                        program_sayisi += 1
            elem.clear()
    kanal_sayaci.update(kaynak_kanallar)
    print("[OK] Eslesen kanal:", eslesen)
    print("[OK] Eklenen program:", program_sayisi)
    del veri

def dosyayi_olustur(hedefler, programlar):
    print("\n[HAZIRLIK] Tek dosya yaziliyor...")
    kanal_programlari = defaultdict(list)
    for (kanal_id, baslangic, bitis, baslik), program in programlar.items():
        kanal_programlari[kanal_id].append(program)
    kok = ET.Element("tv", {"generator-info-name": "MIRTI68 EPG"})
    for kanal_id in kanal_programlari.keys():
        bilgi = next((v for v in hedefler.values() if v["id"] == kanal_id), None)
        if bilgi is None:
            continue
        kanal = ET.SubElement(kok, "channel", {"id": kanal_id})
        ET.SubElement(kanal, "display-name").text = bilgi["name"]
    for kanal_id, liste in kanal_programlari.items():
        liste.sort(key=lambda p: p.attrib.get("start", ""))
        for program in liste:
            kok.append(program)
    agac = ET.ElementTree(kok)
    ET.indent(agac, space="  ")
    agac.write(OUTPUT, encoding="utf-8", xml_declaration=True)
    mb = os.path.getsize(OUTPUT) / (1024 * 1024)
    print("\n[DOSYA]", OUTPUT)
    print("[DOSYA] Kanal:", len(kanal_programlari))
    print("[DOSYA] Boyut: %.2f MB" % mb)

def main():
    print("====================================")
    print("MIRTI68 EPG TOPLAMA BASLADI")
    print("====================================")
    hedefler = m3u_kanallarini_al()
    programlar = {}
    kanal_sayaci = {}
    basarili = 0
    hatali = 0
    for url in SOURCES:
        try:
            kaynak_isle(url, hedefler, programlar, kanal_sayaci)
            basarili += 1
        except Exception as hata:
            hatali += 1
            print("[HATA]", url)
            print("[HATA DETAY]", str(hata))
    print("\n====================================")
    print("KAYNAK TARAMASI TAMAMLANDI")
    print("====================================")
    print("Basarili kaynak:", basarili)
    print("Hatali kaynak:", hatali)
    print("M3U kanal:", len(hedefler))
    print("EPG eslesen kanal:", len(kanal_sayaci))
    print("Toplam program:", len(programlar))
    dosyayi_olustur(hedefler, programlar)
    print("\n====================================")
    print("MIRTI68 EPG TAMAMLANDI")
    print("====================================")
    print("DOSYA:", OUTPUT)

if __name__ == "__main__":
    main()
