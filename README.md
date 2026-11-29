# Arif ESER Uçak Takip Sistemi · Flight Tracker

**⬇ İndir / Download:** [En son sürüm / Latest release](https://github.com/solo3220-png/ucak-takip/releases/latest)

## TR

Windows ve Android için ücretsiz canlı uçuş takip programı. Microsoft Flight Simulator 2020/2024 ile bağlantılı çalışır.

- Dünya genelinde canlı hava trafiği (adsb.lol, airplanes.live, adsb.fi, OpenSky). Bir kaynak cevap vermezse yedek kaynağa geçer.
- Rota çizgisi, uçak fotoğrafı, METAR hava durumu
- Havayolu ve irtifa filtresi, takip listesi ve kalkış bildirimi
- Havalimanı arama, çevredeki trafik, Türkiye (DHMİ) ve ABD (FAA) chartları
- MSFS uçağını haritada canlı gösterme. Telefon uygulamasına ev Wi-Fi'si üzerinden aktarılır, hesap gerekmez.
- Diller: Türkçe, English, Deutsch, Русский
- Yerleşik güncelleme: yeni sürüm çıkınca uygulama haber verir

**Kurulum:** Bilgisayar için EXE dosyasını indirip çalıştır. Telefon için APK dosyasını indirip kur.

## EN

A free live flight tracker for Windows and Android, with Microsoft Flight Simulator 2020/2024 integration.

- Live worldwide air traffic (adsb.lol, airplanes.live, adsb.fi, OpenSky). Switches to a backup source if one doesn't respond.
- Route line, aircraft photos, METAR weather
- Airline and altitude filter, watch list with take-off alerts
- Airport search, nearby traffic, charts for Turkey (DHMİ) and the US (FAA)
- Shows your MSFS aircraft live on the map. It's streamed to the phone app over home Wi-Fi, no account needed.
- Languages: Türkçe, English, Deutsch, Русский
- Built-in updater: the app tells you when a new version is out

**Installation:** On PC, download the EXE and run it. On Android, download the APK and install it.

## Kaynak kod / Source code

| Klasör / Folder | İçerik / Contents |
|---|---|
| `masaustu/ucak_takip.py` | Windows programı (Python, customtkinter) |
| `mobil/lib/main.dart` | Android uygulaması (Flutter) |
| `mobil/android/app/src/main/AndroidManifest.xml` | Android izinleri / permissions |

**EXE derleme / Build the EXE:**
```
python -m PyInstaller --onefile --windowed --name "Arif ESER Ucak Takip Sistemi" --icon ikon.ico --add-data "ikon.ico;." --collect-data customtkinter --collect-data tkintermapview --collect-all SimConnect --hidden-import fitz ucak_takip.py
```

**APK derleme / Build the APK:**
```
flutter pub add flutter_map latlong2 http shared_preferences pdfrx path_provider open_filex
flutter build apk --release
```

Veri kaynakları / Data: adsb.lol · airplanes.live · adsb.fi · OpenSky Network · adsbdb · planespotters.net · aviationweather.gov · OurAirports · DHMİ · FAA · Esri · OpenStreetMap · OpenTopoMap
