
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
# MIRTI68 EPG TOPLAMA - 2 DOSYA
# =====================================================

M3U_URL = "https://raw.githubusercontent.com/ipmirti68/-p/main/mirti68.m3u"

OUTPUT_1 = "epg.xml"
OUTPUT_2 = "epg2.xml"

GUN_SAYISI = 7
MAKS_DOSYA_MB = 95

SOURCES = [
    "http://epg.one/epg2.xml.gz",
    "http://epg.one/epg.xml.gz",
    "http://epg.one/pp.xml.gz",
    "https://epgshare01.online/epgshare01/epg_ripper_TR1.xml.gz",
    "https://epgshare01.online/epgshare01/epg_ripper_TR3.xml.gz",
    "https://www.open-epg.com/files/turkey1.xml.gz",
    "https://www.open-epg.com/files/turkey2.xml.gz",
    "https://www.open-epg.com/files/turkey3.xml.gz",
    "https://www.open-epg.com/files/turkey4.xml.gz",
]

HEADERS = {
    "User-Agent": "Mozilla/5.0 MIRTI68-EPG"
}

# =====================================================
# İSİM NORMALLEŞTİRME
# =====================================================

def normalize(text):
    text = text.upper().strip()

    ceviri = {
        "İ": "I",
        "İ": "I",
        "Ş": "S",
        "Ğ": "G",
        "Ü": "U",
        "Ö": "O",
        "Ç": "C",
    }

    for eski, yeni in ceviri.items():
        text = text.replace(eski, yeni)

    text = unicodedata.normalize("NFKD", text)
    text = "".join(
        c for c in text
        if not unicodedata.combining(c)
    )

    text = re.sub(r"[^A-Z0-9 ]", " ", text)

    # Kalite ve yayın eki temizliği
    temizlenecek = {
        "HD", "FHD", "UHD", "4K",
        "SD", "HEVC", "H265"
    }

    kelimeler = [
        x for x in text.split()
        if x not in temizlenecek
    ]

    return " ".join(kelimeler)


# =====================================================
# M3U LİSTESİNİ GITHUB'DAN İNDİR
# =====================================================

def m3u_kanallarini_al():

    print("\n[M3U] Liste indiriliyor...")

    r = requests.get(
        M3U_URL,
        headers=HEADERS,
        timeout=60
    )

    r.raise_for_status()

    satirlar = r.text.splitlines()

    kanallar = {}
    bulunan = 0

    for satir in satirlar:

        if not satir.startswith("#EXTINF"):
            continue

        ad = satir.split(",", 1)

        if len(ad) < 2:
            continue

        kanal_adi = ad[1].strip()

        tvg = re.search(
            r'tvg-id="([^"]*)"',
            satir,
            re.IGNORECASE
        )

        if tvg and tvg.group(1).strip():
            kanal_id = tvg.group(1).strip()
        else:
            kanal_id = normalize(kanal_adi)

        anahtar = normalize(kanal_adi)

        if not anahtar or not kanal_id:
            continue

        # Aynı isimli kanal tekrar eklenmesin
        if anahtar not in kanallar:
            kanallar[anahtar] = {
                "id": kanal_id,
                "name": kanal_adi
            }
            bulunan += 1

    print("[M3U] Kanal sayısı:", bulunan)

    if not kanallar:
        raise Exception("M3U listesinden kanal okunamadı!")

    return kanallar


# =====================================================
# XML TARİH KONTROLÜ
# =====================================================

def tarih_al(deger):

    try:
        return datetime.strptime(
            deger[:14],
            "%Y%m%d%H%M%S"
        )
    except Exception:
        return None


# =====================================================
# XML KAYNAĞINI İNDİR VE AÇ
# =====================================================

def kaynak_indir(url):

    r = requests.get(
        url,
        headers=HEADERS,
        timeout=180
    )

    r.raise_for_status()

    veri = r.content

    # Dosya gzip ise aç
    if veri[:2] == b"\x1f\x8b":
        veri = gzip.decompress(veri)

    return veri


# =====================================================
# KAYNAK XMLTV VERİLERİNİ TARA
# =====================================================

def kaynak_isle(url, hedefler, programlar, kanal_sayaci):

    print("\n[INDIR]", url)

    veri = kaynak_indir(url)

    kaynak_kanallar = {}
    eslesen = 0
    program_sayisi = 0

    hedef_index = defaultdict(list)

    for isim, bilgi in hedefler.items():
        hedef_index[isim].append(bilgi)

    # XMLTV kanal ID -> M3U kanal ID
    kaynak_id_esleme = {}

    simdi = datetime.now(timezone.utc).replace(tzinfo=None)
    bitis = simdi + timedelta(days=GUN_SAYISI)

    stream = io.BytesIO(veri)

    for event, elem in ET.iterparse(
        stream,
        events=("end",)
    ):

        if elem.tag == "channel":

            kaynak_id = elem.attrib.get("id", "")

            isimler = []

            for d in elem.findall("display-name"):
                if d.text:
                    isimler.append(normalize(d.text))

            bulunanlar = set()

            for isim in isimler:

                if isim in hedef_index:
                    for bilgi in hedef_index[isim]:
                        bulunanlar.add(bilgi["id"])

            # Birden fazla hedefe denk gelirse yanlış eşleşme yapma
            if len(bulunanlar) == 1:

                hedef_id = next(iter(bulunanlar))

                kaynak_id_esleme[kaynak_id] = hedef_id
                eslesen += 1

                if hedef_id not in kaynak_kanallar:
                    kaynak_kanallar[hedef_id] = True

            elem.clear()

        elif elem.tag == "programme":

            kaynak_id = elem.attrib.get("channel", "")

            hedef_id = kaynak_id_esleme.get(kaynak_id)

            if hedef_id:

                baslangic = tarih_al(
                    elem.attrib.get("start", "")
                )

                bitis_tarihi = tarih_al(
                    elem.attrib.get("stop", "")
                )

                if (
                    baslangic
                    and bitis_tarihi
                    and baslangic <= bitis
                    and bitis_tarihi >= simdi
                ):

                    yeni = copy.deepcopy(elem)

                    # XMLTV kanal ID'sini M3U tvg-id ile eşleştir
                    yeni.attrib["channel"] = hedef_id

                    baslik = yeni.findtext("title", default="")

                    anahtar = (
                        hedef_id,
                        yeni.attrib.get("start", ""),
                        yeni.attrib.get("stop", ""),
                        normalize(baslik)
                    )

                    if anahtar not in programlar:
                        programlar[anahtar] = yeni
                        program_sayisi += 1

            elem.clear()

    kanal_sayaci.update(kaynak_kanallar)

    print("[OK] Eşleşen kanal:", eslesen)
    print("[OK] Eklenen program:", program_sayisi)

    del veri


# =====================================================
# İKİ DOSYAYA DENGELİ BÖL
# =====================================================

def dosyalari_olustur(hedefler, programlar):

    print("\n[HAZIRLIK] Programlar kanallara ayrılıyor...")

    kanal_programlari = defaultdict(list)

    for (kanal_id, baslangic, bitis, baslik), program in programlar.items():
        kanal_programlari[kanal_id].append(program)

    # Sadece programı bulunan kanallar
    kanal_boyutlari = []

    for kanal_id, liste in kanal_programlari.items():

        boyut = sum(
            len(ET.tostring(p, encoding="utf-8"))
            for p in liste
        )

        kanal_boyutlari.append(
            (kanal_id, boyut)
        )

    # Büyük kanalları önce dağıtarak dosyaları dengeli tut
    kanal_boyutlari.sort(
        key=lambda x: x[1],
        reverse=True
    )

    gruplar = [[], []]
    boyutlar = [0, 0]

    for kanal_id, boyut in kanal_boyutlari:

        secim = 0 if boyutlar[0] <= boyutlar[1] else 1

        gruplar[secim].append(kanal_id)
        boyutlar[secim] += boyut

    # XML dosyalarını yaz
    dosyalar = [
        (OUTPUT_1, gruplar[0]),
        (OUTPUT_2, gruplar[1])
    ]

    for dosya_adi, kanal_listesi in dosyalar:

        kok = ET.Element(
            "tv",
            {
                "generator-info-name": "MIRTI68 EPG"
            }
        )

        for kanal_id in kanal_listesi:

            bilgi = next(
                (
                    v for v in hedefler.values()
                    if v["id"] == kanal_id
                ),
                None
            )

            if bilgi is None:
                continue

            kanal = ET.SubElement(
                kok,
                "channel",
                {"id": kanal_id}
            )

            ET.SubElement(
                kanal,
                "display-name"
            ).text = bilgi["name"]

        for kanal_id in kanal_listesi:

            liste = kanal_programlari.get(
                kanal_id,
                []
            )

            liste.sort(
                key=lambda p: p.attrib.get("start", "")
            )

            for program in liste:
                kok.append(program)

        agac = ET.ElementTree(kok)

        ET.indent(
            agac,
            space="  "
        )

        agac.write(
            dosya_adi,
            encoding="utf-8",
            xml_declaration=True
        )

        mb = os.path.getsize(dosya_adi) / (1024 * 1024)

        print(
            "\n[DOSYA]",
            dosya_adi,
            "| Kanal:",
            len(kanal_listesi),
            "| Boyut: %.2f MB" % mb
        )

        if mb >= MAKS_DOSYA_MB:
            print(
                "[UYARI] Dosya 95 MB sınırına ulaştı. "
                "Gün sayısını azaltmak gerekebilir."
            )


# =====================================================
# ANA PROGRAM
# =====================================================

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
            kaynak_isle(
                url,
                hedefler,
                programlar,
                kanal_sayaci
            )

            basarili += 1

        except Exception as hata:

            hatali += 1

            print("[HATA]", url)
            print("[HATA DETAY]", str(hata))

    print("\n====================================")
    print("KAYNAK TARAMASI TAMAMLANDI")
    print("====================================")

    print("Başarılı kaynak:", basarili)
    print("Hatalı kaynak:", hatali)
    print("M3U kanal:", len(hedefler))
    print("EPG eşleşen kanal:", len(kanal_sayaci))
    print("Toplam program:", len(programlar))

    dosyalari_olustur(
        hedefler,
        programlar
    )

    print("\n====================================")
    print("MIRTI68 EPG TAMAMLANDI")
    print("====================================")

    print("DOSYA 1:", OUTPUT_1)
    print("DOSYA 2:", OUTPUT_2)


if __name__ == "__main__":
    main()
