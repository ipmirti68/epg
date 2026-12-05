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
# MIRTI68 EPG TOPLAMA - v3 FINAL
# Oncelik: Digiturk + DSmart + TVPlus + Kablo + beIN
# Sonra: epgshare + open-epg eksik tamamlama
# Kural: normalize(M3U tvg-id) == normalize(Kaynak channel id)
# Isim hic kullanilmaz. Harita yok. BEIN ozel yok.
# =====================================================

M3U_URL = "https://raw.githubusercontent.com/ipmirti68/-p/main/mirti68.m3u"
OUTPUT = "epg.xml"
GUN_SAYISI = 7

# SIRALAMA = ONCELIK SIRASI
# 1. sıradaki kazanır, sonrakiler sadece eksik ekler
SOURCES = [
    # --- YERLI - grab ile çekilenler, Actions'ta üretiliyor ---
    "digiturk.xml",      # Digiturk - 112 kanal
    "dsmart.xml",        # D-Smart - 100 kanal
    "tvplus.xml",        # TV+ - 150 kanal - Tivibu yerine
    "kablo.xml",         # Turksat Kablo - 177 kanal
    "bein.xml",          # beIN - 71 + 78 kanal
    # --- DIS - eksik tamamlama ---
    "https://epgshare01.online/epgshare01/epg_ripper_TR1.xml.gz",
    "https://www.open-epg.com/files/turkey1.xml.gz",
    "https://www.open-epg.com/files/turkey2.xml.gz",
    "https://www.open-epg.com/files/turkey3.xml.gz",
    "https://www.open-epg.com/files/turkey4.xml.gz",
]

HEADERS = {"User-Agent": "Mozilla/5.0 MIRTI68-EPG"}

def id_normalize(text):
    if not text:
        return ""
    text = text.strip().lower()
    ceviri = {"ı": "i", "i̇": "i", "ş": "s", "ğ": "g", "ü": "u", "ö": "o", "ç": "c"}
    for eski, yeni in ceviri.items():
        text = text.replace(eski, yeni)
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c))
    text = re.sub(r"\.(tr|com|net|org)$", "", text)
    text = re.sub(r"[^a-z0-9]", "", text)
    for ek in ["uhd", "fhd", "hd", "sd", "4k"]:
        if text.endswith(ek) and len(text) > len(ek) + 1:
            text = text[: -len(ek)]
            break
    return text

def isim_temizle(text):
    if not text:
        return ""
    text = text.strip()
    text = re.sub(r"\s+", " ", text)
    return text

def m3u_kanallarini_al():
    print("\n[M3U] Liste indiriliyor...")
    r = requests.get(M3U_URL, headers=HEADERS, timeout=60)
    r.raise_for_status()
    satirlar = r.text.splitlines()
    kanallar = {}
    for satir in satirlar:
        if not satir.startswith("#EXTINF"):
            continue
        ad = satir.split(",", 1)
        if len(ad) < 2:
            continue
        kanal_adi_ham = ad[1].strip()
        tvg = re.search(r'tvg-id="([^"]*)"', satir, re.IGNORECASE)
        m3u_id = tvg.group(1).strip() if tvg else ""
        ham_id = m3u_id if m3u_id else kanal_adi_ham
        anahtar = id_normalize(ham_id)
        if not anahtar:
            continue
        if anahtar not in kanallar:
            kanallar[anahtar] = {"id": ham_id, "name": isim_temizle(kanal_adi_ham)}
    print("[M3U] Farkli tvg-id sayisi:", len(kanallar))
    for i, (k, v) in enumerate(kanallar.items()):
        if i < 10:
            print(f"  [M3U] '{v['id']}' -> '{k}'")
    if not kanallar:
        raise Exception("M3U listesinden kanal okunamadi!")
    return kanallar

def tarih_al(deger):
    # DUZELTME: +0300 dahil okunuyor
    if not deger:
        return None
    try:
        d = deger.strip().replace(" ", "")
        if len(d) >= 19:
            dt = datetime.strptime(d[:19], "%Y%m%d%H%M%S%z")
        else:
            dt = datetime.strptime(d[:14], "%Y%m%d%H%M%S")
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc).replace(tzinfo=None)
    except Exception:
        try:
            return datetime.strptime(deger[:14], "%Y%m%d%H%M%S")
        except Exception:
            return None

def kaynak_indir(kaynak):
    # Yerel dosya mi URL mi?
    if kaynak.startswith("http"):
        r = requests.get(kaynak, headers=HEADERS, timeout=180)
        r.raise_for_status()
        veri = r.content
    else:
        # Yerel dosya - grab ile üretilmiş
        if not os.path.exists(kaynak):
            raise FileNotFoundError(f"Yerel dosya yok (grab yapılmamış?): {kaynak}")
        with open(kaynak, "rb") as f:
            veri = f.read()
    if veri[:2] == b"\x1f\x8b":
        veri = gzip.decompress(veri)
    return veri

def kaynak_isle(kaynak, hedefler, programlar, kanal_sayaci):
    print("\n[INDIR]", kaynak)
    veri = kaynak_indir(kaynak)
    kaynak_id_esleme = {}
    eslesen = 0
    program_sayisi = 0
    simdi = datetime.now(timezone.utc).replace(tzinfo=None)
    bitis = simdi + timedelta(days=GUN_SAYISI)

    # ===== 1. TUR: SADECE CHANNEL =====
    stream = io.BytesIO(veri)
    for event, elem in ET.iterparse(stream, events=("end",)):
        if elem.tag == "channel":
            kaynak_id = elem.attrib.get("id", "")
            norm_kaynak = id_normalize(kaynak_id)
            hedef = hedefler.get(norm_kaynak)
            if not hedef:
                for d in elem.findall("display-name"):
                    if d.text:
                        norm_isim = id_normalize(d.text)
                        if norm_isim in hedefler:
                            hedef = hedefler[norm_isim]
                            print(f"  [ESLESTI-DISPLAY] kaynak_id='{kaynak_id}' display='{d.text}' -> M3U id='{hedef['id']}'")
                            break
            if hedef:
                kaynak_id_esleme[kaynak_id] = hedef["id"]
                eslesen += 1
            elem.clear()
        elif elem.tag == "programme":
            elem.clear()
    print(f"[1.TUR] Eslesen kanal: {eslesen}")

    # ===== 2. TUR: SADECE PROGRAMME =====
    stream2 = io.BytesIO(veri)
    for event, elem in ET.iterparse(stream2, events=("end",)):
        if elem.tag == "programme":
            kaynak_id = elem.attrib.get("channel", "")
            hedef_id = kaynak_id_esleme.get(kaynak_id)
            if hedef_id:
                baslangic = tarih_al(elem.attrib.get("start", ""))
                bitis_tarihi = tarih_al(elem.attrib.get("stop", ""))
                if baslangic and bitis_tarihi and baslangic <= bitis and bitis_tarihi >= simdi:
                    yeni = copy.deepcopy(elem)
                    yeni.attrib["channel"] = hedef_id
                    baslik = yeni.findtext("title", default="")
                    anahtar = (hedef_id, yeni.attrib.get("start", ""), yeni.attrib.get("stop", ""), id_normalize(baslik))
                    if anahtar not in programlar:
                        programlar[anahtar] = yeni
                        program_sayisi += 1
            elem.clear()
        elif elem.tag == "channel":
            elem.clear()

    for hid in set(kaynak_id_esleme.values()):
        kanal_sayaci[hid] = True
    print("[OK] Eklenen program:", program_sayisi)
    del veri

def dosyayi_olustur(hedefler, programlar):
    print("\n[HAZIRLIK] Tek dosya yaziliyor...")
    kanal_programlari = defaultdict(list)
    for (kanal_id, baslangic, bitis, baslik), program in programlar.items():
        kanal_programlari[kanal_id].append(program)
    hedef_by_id = {v["id"]: v for v in hedefler.values()}
    kok = ET.Element("tv", {"generator-info-name": "MIRTI68 EPG"})
    for kanal_id in kanal_programlari.keys():
        bilgi = hedef_by_id.get(kanal_id)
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
    for kaynak in SOURCES:
        try:
            kaynak_isle(kaynak, hedefler, programlar, kanal_sayaci)
            basarili += 1
        except Exception as hata:
            hatali += 1
            print("[HATA]", kaynak)
            print("[HATA DETAY]", str(hata))
    print("\n====================================")
    print("KAYNAK TARAMASI TAMAMLANDI")
    print("====================================")
    print("Basarili kaynak:", basarili)
    print("Hatali kaynak:", hatali)
    print("M3U kanal:", len(hedefler))
    print("EPG eslesen kanal:", len(kanal_sayaci))
    print("Toplam program:", len(programlar))
    eslesmeyen = [v["id"] for v in hedefler.values() if v["id"] not in kanal_sayaci]
    print("Eslesmeyen kanal sayisi:", len(eslesmeyen))
    for x in eslesmeyen[:30]:
        print(f"  [YOK] {x}")
    dosyayi_olustur(hedefler, programlar)
    print("\n====================================")
    print("MIRTI68 EPG TAMAMLANDI")
    print("====================================")
    print("DOSYA:", OUTPUT)

if __name__ == "__main__":
    main()
