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
# MIRTI68 EPG TOPLAMA - v4 FINAL - TV ID GORE
# Kural: Her şey tvg-id'ye göre yapılır.
# Isim M3U isminden ALINMAZ, tvg-id'den üretilir.
# display-name = tvg-id -> Standart Ad
# Eşleşme: normalize(M3U tvg-id) == normalize(Kaynak channel id)
# =====================================================

M3U_URL = "https://raw.githubusercontent.com/ipmirti68/-p/main/mirti68.m3u"
OUTPUT = "epg.xml"
GUN_SAYISI = 7

# SIRALAMA = ONCELIK SIRASI
SOURCES = [
    # --- YERLI - grab ile çekilenler ---
    "digiturk.xml",
    "dsmart.xml",
    "tvplus.xml",
    "kablo.xml",
    "bein.xml",
    # --- DIS - eksik tamamlama ---
    "https://epgshare01.online/epgshare01/epg_ripper_TR1.xml.gz",
    "https://www.open-epg.com/files/turkey1.xml.gz",
    "https://www.open-epg.com/files/turkey2.xml.gz",
    "https://www.open-epg.com/files/turkey3.xml.gz",
    "https://www.open-epg.com/files/turkey4.xml.gz",
]

HEADERS = {"User-Agent": "Mozilla/5.0 MIRTI68-EPG"}

# =====================================================
# 1. ID NORMALIZE - EVRENSEL
# =====================================================
def id_normalize(text):
    if not text:
        return ""
    # KABLO.INFO gibi sahte id'leri atla
    if "kablo" in text.lower():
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

# =====================================================
# 2. TV ID'DEN STANDART AD
# tvg-id -> display-name
# TRT1.tr -> 【entity-TRT 1¦canonical_name=TRT 1】
# SHOWTV.tr -> 【entity-SHOW TV¦canonical_name=SHOW TV】
# BEINSPORTS1.tr -> BEIN SPORTS 1
# =====================================================
def tvg_idden_standart_ad(tvg_id):
    if not tvg_id:
        return ""
    s = tvg_id.strip()
    s = re.sub(r"\.(tr|com|net|org)$", "", s, flags=re.IGNORECASE)
    s = s.upper().strip()
    s = s.replace("_", " ").replace("-", " ")
    s_nospace = s.replace(" ", "")

    ozel = {
        "SHOWTV": "【entity-SHOW TV¦canonical_name=SHOW TV】",
        "KANALD": "【entity-KANAL D¦canonical_name=KANAL D】",
        "STARTV": "【entity-STAR TV¦canonical_name=STAR TV】",
        "NOWTV": "NOW TV",
        "TRT1": "【entity-TRT 1¦canonical_name=TRT 1】",
        "TRT2": "【entity-TRT 2¦canonical_name=TRT 2】",
        "TRTHABER": "TRT HABER",
        "TRTSPOR": "TRT SPOR",
        "TRTSPOR2": "TRT SPOR 2",
        "TRTCOCUK": "TRT COCUK",
        "TRTBELGESEL": "TRT BELGESEL",
        "TRTMUZIK": "TRT MUZIK",
        "TRTAVAZ": "TRT AVAZ",
        "TRTKURDI": "TRT KURDI",
        "TRT1HD": "【entity-TRT 1¦canonical_name=TRT 1】",
        "TV8": "TV8",
        "TV85": "TV8.5",
        "A2TV": "A2",
        "TEVE2": "TEVE2",
        "TV360": "360 TV",
        "AHABER": "A HABER",
        "ASPOR": "A SPOR",
        "APARA": "A PARA",
        "NTV": "NTV",
        " CNNTURK": " CNN TURK",
        "HABERTURK": "HABER TURK",
        "HABERGLOBAL": "HABER GLOBAL",
        "TGRTHABER": "TGRT HABER",
        "TGRTEU": "TGRT EU",
        "ULUSAL": "ULUSAL KANAL",
        "BEYAZTV": "BEYAZ TV",
        "KONTV": "KON TV",
        "FLASHTV": "FLASH TV",
        "SINEMATV": "SINEMA TV",
        "SINEMAAKSIYON": "SINEMA AKSIYON",
        "BEINSPORTSHABER": "BEIN SPORTS HABER",
        "BEINSPORTSMAX1": "BEIN SPORTS MAX 1",
        "BEINSPORTSMAX2": "BEIN SPORTS MAX 2",
        "TIVIBUSPOR": "TIVIBU SPOR",
        "TIVIBUSPOR2": "TIVIBU SPOR 2",
        "TIVIBUSPOR3": "TIVIBU SPOR 3",
        "TIVIBUSPOR4": "TIVIBU SPOR 4",
        "SPORSMART": "SPOR SMART",
        "SPORSMART2": "SPOR SMART 2",
        "DIZISMARTMAX": "DIZI SMART MAX",
        "MOVIESMART": "MOVIE SMART",
        "EUROSPORT1": "EUROSPORT 1",
        "EUROSPORT2": "EUROSPORT 2",
        "NATIONALGEOGRAPHIC": "【entity-NATIONAL GEOGRAPHIC¦canonical_name=NATIONAL GEOGRAPHIC】",
        "NATGEO": "【entity-NAT GEO¦canonical_name=NAT GEO】",
        "CARTOONNETWORK": "【entity-CARTOON NETWORK¦canonical_name=CARTOON NETWORK】",
        "DISNEYCHANNEL": "【entity-DISNEY CHANNEL¦canonical_name=DISNEY CHANNEL】",
        "DISNEYJR": "【entity-DISNEY JR¦canonical_name=DISNEY JR】",
        " 【entity-DISCOVERY¦canonical_name=DISCOVERY】": " 【entity-DISCOVERY¦canonical_name=DISCOVERY】",
        " 【entity-DMAX¦canonical_name=DMAX】": " 【entity-DMAX¦canonical_name=DMAX】",
        "【entity-TLC¦canonical_name=TLC】": "【entity-TLC¦canonical_name=TLC】",
        "【entity-FX¦canonical_name=FX】": " 【entity-FX¦canonical_name=FX】",
        " 【entity-FX¦canonical_name=FX】": " 【entity-FX¦canonical_name=FX】",
        "KANAL7": "KANAL 7",
        "KANAL7EU": "KANAL 7 EU",
        "SHOWMAX": "SHOW MAX",
        "SHOWTURK": "SHOW TURK",
        "EUROD": "EURO D",
        "EUROSTAR": "EURO STAR",
        "BEYAZTV": "BEYAZ TV",
        "360TV": "360 TV",
        "24TV": "24 TV",
        "360TV": "360 TV",
    }
    if s_nospace in ozel:
        return ozel[s_nospace]

    m = re.match(r"^(BEINSPORTS)(\d+)$", s_nospace)
    if m:
        return f"BEIN SPORTS {m.group(2)}"
    m = re.match(r"^(BEINSPORTSMAX)(\d+)$", s_nospace)
    if m:
        return f"BEIN SPORTS MAX {m.group(2)}"
    m = re.match(r"^(SPORSMART)(\d+)$", s_nospace)
    if m:
        return f"SPOR SMART {m.group(2)}"
    m = re.match(r"^(TIVIBUSPOR)(\d+)$", s_nospace)
    if m:
        return f"TIVIBU SPOR {m.group(2)}"
    m = re.match(r"^(TRTSPOR)(\d+)$", s_nospace)
    if m:
        return f"TRT SPOR {m.group(2)}"

    # Genel kural: TRT1 -> 【entity-TRT 1¦canonical_name=TRT 1】, KANAL7 -> KANAL 7
    # Ama TV8 gibi tek kelimelere dokunma
    if s_nospace not in ["TV8", "【entity-TLC¦canonical_name=TLC】", "【entity-FX¦canonical_name=FX】"]:
        s = re.sub(r"([A-Z]+)(\d+)$", r"\1 \2", s_nospace)
    s = re.sub(r"\s+", " ", s).strip()
    return s

# =====================================================
# 3. M3U OKU - SADECE tvg-id
# =====================================================
def m3u_kanallarini_al():
    print("\n[M3U] Liste indiriliyor...")
    r = requests.get(M3U_URL, headers=HEADERS, timeout=60)
    r.raise_for_status()
    satirlar = r.text.splitlines()
    kanallar = {}
    for satir in satirlar:
        if not satir.startswith("#EXTINF"):
            continue
        tvg = re.search(r'tvg-id="([^"]*)"', satir, re.IGNORECASE)
        m3u_id = tvg.group(1).strip() if tvg else ""
        if not m3u_id:
            continue
        anahtar = id_normalize(m3u_id)
        if not anahtar:
            continue
        if anahtar not in kanallar:
            # ISIM M3U ISIMDEN DEĞİL, TV ID'DEN ÜRETİLİYOR
            standart_ad = tvg_idden_standart_ad(m3u_id)
            kanallar[anahtar] = {"id": m3u_id, "name": standart_ad}
    print("[M3U] Farkli tvg-id sayisi:", len(kanallar))
    for i, (k, v) in enumerate(kanallar.items()):
        if i < 15:
            print(f"  [M3U] '{v['id']}' -> '{k}' -> AD: '{v['name']}'")
    if not kanallar:
        raise Exception("M3U listesinden kanal okunamadi!")
    return kanallar

# =====================================================
# 4. TARIH - +0300 DAHIL
# =====================================================
def tarih_al(deger):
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

# =====================================================
# 5. KAYNAK INDIR - Yerel dosya + URL
# =====================================================
def kaynak_indir(kaynak):
    if kaynak.startswith("http"):
        r = requests.get(kaynak, headers=HEADERS, timeout=180)
        r.raise_for_status()
        veri = r.content
    else:
        if not os.path.exists(kaynak):
            raise FileNotFoundError(f"Yerel dosya yok (grab yapılmamış?): {kaynak}")
        with open(kaynak, "rb") as f:
            veri = f.read()
    if veri[:2] == b"\x1f\x8b":
        veri = gzip.decompress(veri)
    return veri

# =====================================================
# 6. KAYNAK ISLE - 2 TUR
# =====================================================
def kaynak_isle(kaynak, hedefler, programlar, kanal_sayaci):
    print("\n[INDIR]", kaynak)
    veri = kaynak_indir(kaynak)
    kaynak_id_esleme = {}
    eslesen = 0
    program_sayisi = 0
    simdi = datetime.now(timezone.utc).replace(tzinfo=None)
    bitis = simdi + timedelta(days=GUN_SAYISI)

    # 1. TUR: SADECE CHANNEL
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
                            break
            if hedef:
                kaynak_id_esleme[kaynak_id] = hedef["id"]
                eslesen += 1
            elem.clear()
        elif elem.tag == "programme":
            elem.clear()
    print(f"[1.TUR] Eslesen kanal: {eslesen}")

    # 2. TUR: SADECE PROGRAMME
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

# =====================================================
# 7. DOSYA YAZ
# =====================================================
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
        # display-name = TV ID'den üretilmiş standart ad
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

# =====================================================
# 8. MAIN
# =====================================================
def main():
    print("====================================")
    print("MIRTI68 EPG TOPLAMA BASLADI - TV ID GORE")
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
