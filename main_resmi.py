import re
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

import requests

# 1 Oca 2027: (1) aynı gün çıkan mükerrer sayılar da iner (<tarih>M1-1 …), (2) 20 dosya sınırı kalktı:
# üst üste BOSLUK kadar numara bulunamayınca durur, (3) günlük koşu dünü de yeniden indirir,
# çünkü mükerrer sayılar sabah koşusundan sonra yayımlanabiliyor.
BOSLUK = 3
EN_COK_DOSYA = 150
EN_COK_MUKERRER = 9
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36"
    )
}


def getir(session, url):
    """İçeriği döndürür; sayfa yoksa None. Ağ/sunucu hatasında 3 kez dener, yine olmazsa hata verir
    (hata 'dosya yok' sayılmaz; yoksa gün sessizce eksik kalır)."""
    son = None
    for deneme in range(3):
        try:
            r = session.get(url, timeout=60)
            if r.status_code in (404, 410):
                return None
            if r.status_code == 200:
                if url.endswith(".pdf"):
                    return r.content if r.content.startswith(b"%PDF-") else None
                tur = r.headers.get("Content-Type", "").lower()
                return r.content if "html" in tur or b"<html" in r.content[:1000].lower() else None
            son = f"HTTP {r.status_code}"
        except requests.RequestException as hata:
            son = str(hata)
        time.sleep(5 * (deneme + 1))
    raise RuntimeError(f"{url}: {son}")


def sayi_indir(session, tarih, ek, klasor):
    """Bir sayının (ek="" asıl sayı, "M1" birinci mükerrer …) -1, -2, … dosyalarını indirir."""
    temel = f"https://www.resmigazete.gov.tr/eskiler/{tarih[:4]}/{tarih[4:6]}/{tarih}{ek}"
    indirilen, bos = [], 0
    for n in range(1, EN_COK_DOSYA + 1):
        bulundu = False
        for uzanti in (".htm", ".pdf"):
            icerik = getir(session, f"{temel}-{n}{uzanti}")
            if icerik is None:
                continue
            yol = klasor / f"Resmi_Gazete_{tarih}{ek}-{n}{uzanti}"
            yol.write_bytes(icerik)
            indirilen.append(yol)
            bulundu = True
            print(f"İndirildi: {yol.name} ({len(icerik) / 1024 / 1024:.2f} MB)")
        bos = 0 if bulundu else bos + 1
        if bos >= BOSLUK:
            break
    return indirilen


def indir_resmi_gazete(tarih=None, klasor="rg"):
    """tarih: YYYYMMDD; boşsa bugün. Asıl sayı + bütün mükerrer sayılar. Hata olursa günün dosyalarını siler."""
    tarih = tarih or datetime.now().strftime("%Y%m%d")
    hedef = Path(klasor)
    hedef.mkdir(parents=True, exist_ok=True)
    try:
        with requests.Session() as session:
            session.headers.update(HEADERS)
            indirilen = sayi_indir(session, tarih, "", hedef)
            for k in range(1, EN_COK_MUKERRER + 1):
                ek = sayi_indir(session, tarih, f"M{k}", hedef)
                if not ek:
                    break
                print(f"{tarih} mükerrer {k}: {len(ek)} dosya")
                indirilen += ek
    except RuntimeError as hata:
        for p in hedef.glob(f"Resmi_Gazete_{tarih}*"):
            p.unlink()
        print(f"::error::{tarih} eksik indi, yazılmadı: {hata}")
        return None
    print(f"{tarih} toplam indirilen dosya: {len(indirilen)}")
    return [str(p) for p in indirilen]


if __name__ == "__main__":
    # python main_resmi.py                       → dün + bugün, rg/
    # python main_resmi.py reread 20261225 …     → verilen günler, verilen klasör
    arg = sys.argv[1:]
    klasor = arg.pop(0) if arg and not re.fullmatch(r"\d{8}", arg[0]) else "rg"
    simdi = datetime.now()
    gunler = arg or [(simdi - timedelta(days=1)).strftime("%Y%m%d"), simdi.strftime("%Y%m%d")]
    sonuc = [indir_resmi_gazete(g, klasor) for g in gunler]
    if all(s is None for s in sonuc):
        sys.exit(1)
