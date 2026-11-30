
import requests
import gzip
import xml.etree.ElementTree as ET
import re
import os
import unicodedata
from copy import deepcopy
from collections import defaultdict

# =====================================================
# MIRTI68 - TÜM EPG KAYNAKLARINI BİRLEŞTİR
# =====================================================

PLAYLIST_FILE = "mirti68.m3u"
OUTPUT_FILE = "epg.xml"

# =====================================================
# EPG KAYNAKLARI
# =====================================================

SOURCES = [
    # EPG.ONE
    "http://epg.one/epg2.xml.gz",
    "http://epg.one/epg.xml.gz",
    "http://epg.one/pp.xml.gz",

    # EPGSHARE
    "https://epgshare01.online/epgshare01/epg_ripper_TR1.xml.gz",
    "https://epgshare01.online/epgshare01/epg_ripper_TR3.xml.gz",

    # OPEN EPG
    "https://www.open-epg.com/files/turkey1.xml.gz",
    "https://www.open-epg.com/files/turkey2.xml.gz",
    "https://www.open-epg.com/files/turkey3.xml.gz",
    "https://www.open-epg.com/files/turkey4.xml.gz",

    # IPTV ORG - TÜRKİYE
    "https://iptv-org.github.io/epg/guides/tr/tabii.com.tr.epg.xml.gz",
    "https://iptv-org.github.io/epg/guides/tr/trt.com.tr.epg.xml.gz",
    "https://iptv-org.github.io/epg/guides/tr/tvplus.com.tr.epg.xml.gz",
    "https://iptv-org.github.io/epg/guides/tr/digiturk.com.tr.epg.xml.gz",
    "https://iptv-org.github.io/epg/guides/tr/dsmart.com.tr.epg.xml.gz",
]

HEADERS = {
    "User-Agent": "Mozilla/5.0"
}

# =====================================================
# EK RADYOLAR
# =====================================================

EXTRA_RADIOS_RAW = [
    "MC",
    "RADYO 7 TÜRKÜ",
    "TÜRKÜLERLE TÜRKİYE",
    "RADYO TÜRKÜ",
    "AKSARAY IN SESI 95.1",
    "AKSARAY FM 99.5",
    "AKSARAY RADYO 68 101.2",
    "AKSARAY MAVİ RADYO 98.0",
    "TRT TÜRKÜ",
    "RADYO 7 MUHTEŞEM 4",
    "RADYO 7 NOSTALJİ",
    "RADYO ANKARA",
    "RADYO 7",
    "RADYO 7 ARABESK",
    "KRAL POP"
]

# =====================================================
# MANUEL EPG ID EŞLEŞTİRME
#
# Sol taraf: M3U dosyasındaki tvg-id
# Sağ taraf: Kaynak XMLTV dosyasındaki gerçek kanal ID
#
# Örnek:
# "2598": "trt1.tr"
#
# Gerçek kaynak ID'lerini rapordan öğrendikten sonra
# buraya ekleyebilirsin.
# =====================================================

MANUAL_ID_MAP = {
    # "2598": "kaynak_trt1_id",
    # "2600": "kaynak_atv_id",
}

# =====================================================
# TÜRKÇE KARAKTER VE KANAL ADI TEMİZLEME
# =====================================================

def normalize_name(text):

    if not text:
        return ""

    text = text.strip().upper()

    replacements = {
        "Ğ": "G",
        "Ü": "U",
        "Ş": "S",
        "İ": "I",
        "Ö": "O",
        "Ç": "C",
        "Â": "A"
    }

    for old, new in replacements.items():
        text = text.replace(old, new)

    text = unicodedata.normalize("NFKD", text)
    text = "".join(
        c for c in text
        if not unicodedata.combining(c)
    )

    # HD / FHD / UHD gibi ekleri temizle
    text = re.sub(
        r"\b(FHD|UHD|HD|SD|4K|1080P|720P)\b",
        " ",
        text
    )

    text = re.sub(r"[^A-Z0-9]", "", text)

    return text


def clean_id(cid):

    if not cid:
        return None

    return cid.strip()


# =====================================================
# XML GZIP KONTROLÜ
# =====================================================

def decode_xml(data):

    # Sunucu gzip sıkıştırmasını otomatik açmış olabilir.
    if data[:2] == b"\x1f\x8b":
        data = gzip.decompress(data)

    return data


# =====================================================
# VERİLER
# =====================================================

tv_channels = {}
tv_programmes = defaultdict(list)

channel_names = defaultdict(set)

seen_programmes = set()

total_sources = 0
failed_sources = 0


# =====================================================
# XMLTV KAYNAKLARINI İNDİR VE BİRLEŞTİR
# =====================================================

session = requests.Session()
session.headers.update(HEADERS)

print("\n====================================")
print("MIRTI68 EPG TOPLAMA BASLADI")
print("====================================\n")

for url in SOURCES:

    print("[INDIR]", url)

    try:

        response = session.get(
            url,
            timeout=120
        )

        response.raise_for_status()

        data = decode_xml(response.content)

        root = ET.fromstring(data)

        channels_found = 0
        programmes_found = 0

        # ---------------------------------
        # KANALLAR
        # ---------------------------------

        for ch in root.findall("channel"):

            cid = clean_id(ch.get("id"))

            if not cid:
                continue

            low = cid.lower()

            if low not in tv_channels:

                tv_channels[low] = deepcopy(ch)

                tv_channels[low].set("id", cid)

            for dn in ch.findall("display-name"):

                if dn.text:

                    channel_names[low].add(
                        dn.text.strip()
                    )

        # ---------------------------------
        # PROGRAMLAR
        # ---------------------------------

        for pr in root.findall("programme"):

            cid = clean_id(pr.get("channel"))

            if not cid:
                continue

            low = cid.lower()

            if low not in tv_channels:
                continue

            start = pr.get("start", "")
            stop = pr.get("stop", "")

            if not start or not stop:
                continue

            key = (low, start)

            if key in seen_programmes:
                continue

            new_pr = deepcopy(pr)

            # XMLTV kanal ID'sini koru
            new_pr.set(
                "channel",
                tv_channels[low].get("id")
            )

            tv_programmes[low].append(new_pr)

            seen_programmes.add(key)

            programmes_found += 1

        channels_found = len(root.findall("channel"))

        total_sources += 1

        print(
            f"[OK] Kanal: {channels_found} | "
            f"Program: {programmes_found}"
        )

    except Exception as ex:

        failed_sources += 1

        print("[HATA]", url)
        print("[SEBEP]", str(ex))


# =====================================================
# KANAL ADLARINDAN EŞLEŞTİRME TABLOSU
# =====================================================

name_to_source = {}

for low, names in channel_names.items():

    for name in names:

        normalized = normalize_name(name)

        if normalized and normalized not in name_to_source:

            name_to_source[normalized] = low


# =====================================================
# M3U LİSTESİNİ OKU
# =====================================================

playlist_channels = {}

if os.path.exists(PLAYLIST_FILE):

    print("\n[M3U] Liste okunuyor:", PLAYLIST_FILE)

    with open(
        PLAYLIST_FILE,
        "r",
        encoding="utf-8-sig",
        errors="replace"
    ) as f:

        for line in f:

            line = line.strip()

            if not line.startswith("#EXTINF"):
                continue

            match = re.search(
                r'tvg-id="([^"]*)"',
                line,
                re.IGNORECASE
            )

            id_match = re.search(
                r'tvg-name="([^"]*)"',
                line,
                re.IGNORECASE
            )

            cid = match.group(1).strip() if match else ""

            name_match = re.search(
                r',\s*(.*)$',
                line
            )

            title = (
                name_match.group(1).strip()
                if name_match
                else ""
            )

            tvg_name = (
                id_match.group(1).strip()
                if id_match
                else ""
            )

            if not cid:
                continue

            display_name = tvg_name or title or cid

            playlist_channels[cid] = display_name

    print(
        "[M3U] Bulunan kanal:",
        len(playlist_channels)
    )

else:

    print(
        "[UYARI] M3U dosyası bulunamadı:",
        PLAYLIST_FILE
    )


# =====================================================
# M3U ID'LERİNİ KAYNAK EPG İLE EŞLEŞTİR
# =====================================================

matched_count = 0
unmatched_channels = []

for playlist_id, playlist_name in playlist_channels.items():

    target_low = playlist_id.lower()

    # Zaten kaynakta aynı ID varsa
    if target_low in tv_channels:

        if tv_programmes.get(target_low):

            matched_count += 1

        continue

    source_id = None

    # 1. MANUEL EŞLEŞTİRME
    for target, source in MANUAL_ID_MAP.items():

        if target.lower() == target_low:

            source_id = source.lower()

            break

    # 2. İSİMDEN EŞLEŞTİRME
    if not source_id:

        normalized = normalize_name(playlist_name)

        source_id = name_to_source.get(normalized)

    # Yeni kanal kaydı oluştur
    new_channel = ET.Element(
        "channel",
        {"id": playlist_id}
    )

    ET.SubElement(
        new_channel,
        "display-name"
    ).text = playlist_name

    # Kaynak kanal bulunduysa logo bilgisini de kopyala
    if source_id and source_id in tv_channels:

        source_channel = tv_channels[source_id]

        for icon in source_channel.findall("icon"):

            new_channel.append(deepcopy(icon))

    tv_channels[target_low] = new_channel

    channel_names[target_low].add(playlist_name)

    # Eşleşen gerçek programları aktar
    if source_id and source_id in tv_programmes:

        source_programmes = tv_programmes[source_id]

        for pr in source_programmes:

            new_pr = deepcopy(pr)

            new_pr.set(
                "channel",
                playlist_id
            )

            key = (
                target_low,
                new_pr.get("start")
            )

            if key not in seen_programmes:

                tv_programmes[target_low].append(new_pr)

                seen_programmes.add(key)

        if source_programmes:

            matched_count += 1

            print(
                f"[ESLESTI] {playlist_name} "
                f"<- {source_id}"
            )

        else:

            unmatched_channels.append(playlist_name)

    else:

        unmatched_channels.append(playlist_name)


# =====================================================
# EK RADYOLARI KANAL OLARAK EKLE
# =====================================================

for raw in EXTRA_RADIOS_RAW:

    cid = raw.strip()

    if not cid:
        continue

    low = cid.lower()

    if low not in tv_channels:

        ch = ET.Element(
            "channel",
            {"id": cid}
        )

        ET.SubElement(
            ch,
            "display-name"
        ).text = cid

        tv_channels[low] = ch


# =====================================================
# SON XML DOSYASINI OLUŞTUR
# =====================================================

final_tv = ET.Element(
    "tv",
    {
        "source-info-name": "MIRTI68 EPG",
        "generator-info-name": "MIRTI68 EPG MERGER"
    }
)

# Kanalları ekle
for low in sorted(tv_channels):

    final_tv.append(
        deepcopy(tv_channels[low])
    )

# Programları ekle
total_programmes = 0

for low in sorted(tv_programmes):

    for pr in tv_programmes[low]:

        final_tv.append(
            deepcopy(pr)
        )

        total_programmes += 1


# =====================================================
# XML DOSYASINI KAYDET
# =====================================================

ET.indent(
    final_tv,
    space="  "
)

ET.ElementTree(final_tv).write(
    OUTPUT_FILE,
    encoding="utf-8",
    xml_declaration=True
)


# =====================================================
# RAPOR
# =====================================================

print("\n====================================")
print("MIRTI68 EPG TAMAMLANDI")
print("====================================")

print("Başarılı kaynak:", total_sources)
print("Hatalı kaynak:", failed_sources)

print("Toplam kanal:", len(tv_channels))

print("Toplam program:", total_programmes)

print("M3U kanal:", len(playlist_channels))

print("EPG eşleşen kanal:", matched_count)

print(
    "EPG bulunamayan kanal:",
    len(unmatched_channels)
)

print("\nEPG BULUNAMAYAN KANALLAR:")

for name in unmatched_channels:

    print(" -", name)

print("\nDOSYA:", OUTPUT_FILE)

print("====================================")
