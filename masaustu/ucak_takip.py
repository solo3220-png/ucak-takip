import tkinter as tk
import threading
import queue
import time
import math
import csv
import os
import sys
import json
import socket
import datetime
import re
import subprocess
import webbrowser
from io import BytesIO
import xml.etree.ElementTree as ET
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import requests
import customtkinter as ctk
import tkintermapview
from PIL import Image, ImageDraw, ImageTk

try:
    from SimConnect import SimConnect, AircraftRequests
    SIMCONNECT_VAR = True
except Exception:
    SIMCONNECT_VAR = False

# ================== SÜRÜM / GÜNCELLEME ==================
SURUM = "v1.7"
# Güncellemelerin yayınlandığı GitHub deposu: "kullanıcıadı/depoadı"
GITHUB_DEPO = "solo3220-png/ucak-takip"

# ================== AYARLAR ==================
BASLANGIC_ENLEM = 40.128     # Esenboğa civarı
BASLANGIC_BOYLAM = 32.995
YARICAP = 250                # deniz mili (adsb.lol en fazla 250 veriyor)
DUNYA_ZOOM_ESIGI = 7         # bu yakınlaştırmanın altında OpenSky (dünya) kullanılır
BOLGE_ARALIK = 15            # saniye: adsb.lol yenileme
DUNYA_ARALIK = 60            # saniye: OpenSky yenileme
OPENSKY_MIN_ARALIK = 10      # saniye: iki OpenSky isteği arasında en az bu kadar
TAKIP_ARALIK = 60            # saniye: takip listesi kontrolü
MAKS_IZ_NOKTASI = 300
MAKS_CIZIM = 1500
MAKS_HAVALIMANI = 400
HAVALIMANI_YARICAP_KM = 40
MSFS_CAGRI = ""
YAYIN_PORT = 8765            # telefon MSFS verisini buradan alır
KESIF_PORT = 8766            # telefon bilgisayarı bu porttan otomatik bulur

KLASOR = os.path.dirname(os.path.abspath(__file__))
if getattr(sys, "frozen", False): KLASOR = os.path.join(os.environ["APPDATA"], "ArifEserUcakTakip")
os.makedirs(KLASOR, exist_ok=True)
KAYNAK_KLASOR = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
HAVALIMANI_DOSYA = os.path.join(KLASOR, "havalimanlari.csv")
TAKIP_DOSYA = os.path.join(KLASOR, "takip_listesi.txt")
CHART_KLASOR = os.path.join(KLASOR, "chartlar")
HAVALIMANI_URL = "https://davidmegginson.github.io/ourairports-data/airports.csv"
UA = {"User-Agent": "Mozilla/5.0 (ArifEserUcakTakip)"}
AYAR_DOSYA = os.path.join(KLASOR, "ayarlar.json")
HAVALIMANI_TAZELE_GUN = 30   # havalimanı listesi bu kadar günde bir yenilenir


def ayarlari_yukle():
    try:
        with open(AYAR_DOSYA, encoding="utf-8") as f:
            v = json.load(f)
        return v if isinstance(v, dict) else {}
    except Exception:
        return {}


ayarlar = ayarlari_yukle()


def ayar_kaydet(**degerler):
    ayarlar.update(degerler)
    try:
        with open(AYAR_DOSYA, "w", encoding="utf-8") as f:
            json.dump(ayarlar, f, ensure_ascii=False, indent=1)
    except Exception:
        pass


# ================== DİL ==================
DILLER = {"tr": "Türkçe", "en": "English", "de": "Deutsch", "ru": "Русский"}


def _sistem_dili():
    """İlk açılışta Windows'un diline göre dil seçer (Türkçe, Almanca, Rusça; diğerleri İngilizce)."""
    try:
        import ctypes
        kod = ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF
        return {0x1F: "tr", 0x07: "de", 0x19: "ru"}.get(kod, "en")
    except Exception:
        pass
    try:
        import locale
        ad = (locale.getlocale()[0] or "").lower()
        for kod, isim in (("tr", "turkish"), ("de", "german"), ("ru", "russian")):
            if ad.startswith(kod) or isim in ad:
                return kod
    except Exception:
        pass
    return "en"


DIL = ayarlar.get("dil") if ayarlar.get("dil") in DILLER else _sistem_dili()
CEVIRI = {   # Türkçe metin: diğer dillerdeki karşılığı
    "Telefon yayını başlatılıyor...": {"en": "Starting phone broadcast...", "de": "Telefon-Übertragung wird gestartet...", "ru": "Запуск трансляции на телефон..."},
    "Tümü": {"en": "All", "de": "Alle", "ru": "Все"},
    "SimConnect kurulu değil": {"en": "SimConnect is not installed", "de": "SimConnect ist nicht installiert", "ru": "SimConnect не установлен"},
    "Bağlanılıyor...": {"en": "Connecting...", "de": "Verbinde...", "ru": "Подключение..."},
    "Uydu": {"en": "Satellite", "de": "Satellit", "ru": "Спутник"},
    "Uçuş": {"en": "Flight", "de": "Flug", "ru": "Рейс"},
    "Takip": {"en": "Watch", "de": "Liste", "ru": "Список"},
    "Havalimanı": {"en": "Airport", "de": "Flughafen", "ru": "Аэропорт"},
    "Ayarlar": {"en": "Settings", "de": "Optionen", "ru": "Настройки"},
    "Güncelleme var": {"en": "Update available", "de": "Update verfügbar", "ru": "Доступно обновление"},
    "Takip listesi kaydedildi, kontrol ediliyor...": {"en": "Watchlist saved, checking...", "de": "Beobachtungsliste gespeichert, wird geprüft...", "ru": "Список сохранён, идёт проверка..."},
    "Takip bildirimi": {"en": "Watchlist alert", "de": "Listen-Hinweis", "ru": "Уведомление списка"},
    "OpenSky · dünya görünümü": {"en": "OpenSky · world view", "de": "OpenSky · Weltansicht", "ru": "OpenSky · вид мира"},
    "adsb.lol · bölge görünümü": {"en": "adsb.lol · regional view", "de": "adsb.lol · Regionalansicht", "ru": "adsb.lol · региональный вид"},
    "Çağrı kodu yok": {"en": "No callsign", "de": "Kein Rufzeichen", "ru": "Нет позывного"},
    "Yerde": {"en": "On ground", "de": "Am Boden", "ru": "На земле"},
    "Chart (ICAO)": {"en": "Chart (ICAO)", "de": "Karte (ICAO)", "ru": "Схема (ICAO)"},
    "⬆  Güncelleme var": {"en": "⬆  Update available", "de": "⬆  Update verfügbar", "ru": "⬆  Есть обновление"},
    "Veri çekiliyor...": {"en": "Loading data...", "de": "Daten werden geladen...", "ru": "Загрузка данных..."},
    "Havayolu kodu: THY, PGT, TKJ...": {"en": "Airline code: THY, PGT, TKJ...", "de": "Airline-Code: THY, PGT, TKJ...", "ru": "Код авиакомпании: THY, PGT, TKJ..."},
    "Çağrı kodlarını yaz": {"en": "Enter callsigns", "de": "Rufzeichen eingeben", "ru": "Введите позывные"},
    "ICAO, IATA, isim veya şehir": {"en": "ICAO, IATA, name or city", "de": "ICAO, IATA, Name oder Stadt", "ru": "ICAO, IATA, название или город"},
    "Henüz kontrol edilmedi.": {"en": "Not checked yet.", "de": "Noch nicht geprüft.", "ru": "Ещё не проверено."},
    "⬇  Güncellemeyi yükle": {"en": "⬇  Install update", "de": "⬇  Update installieren", "ru": "⬇  Установить обновление"},
    "Dil değişince program kendiliğinden yeniden açılır.": {"en": "The app restarts automatically when the language changes.", "de": "Beim Sprachwechsel startet das Programm automatisch neu.", "ru": "При смене языка программа перезапустится сама."},
    "OpenSky günlük limiti doldu. Yakınlaştırırsan adsb.lol ile devam eder.": {"en": "OpenSky daily limit reached. Zoom in to continue with adsb.lol.", "de": "OpenSky-Tageslimit erreicht. Hineinzoomen, um mit adsb.lol fortzufahren.", "ru": "Дневной лимит OpenSky исчерпан. Приблизьте карту, чтобы продолжить с adsb.lol."},
    "Kontrol ediliyor...": {"en": "Checking...", "de": "Wird geprüft...", "ru": "Проверка..."},
    "Bu sürüm için not yazılmamış.": {"en": "No release notes for this version.", "de": "Keine Hinweise zu dieser Version.", "ru": "Для этой версии нет описания."},
    "⬇  Şimdi güncelle": {"en": "⬇  Update now", "de": "⬇  Jetzt aktualisieren", "ru": "⬇  Обновить сейчас"},
    "İndiriliyor...": {"en": "Downloading...", "de": "Wird heruntergeladen...", "ru": "Загрузка..."},
    "Yükleniyor...": {"en": "Loading...", "de": "Wird geladen...", "ru": "Загрузка..."},
    "🛫 Kalkanlar": {"en": "🛫 Departures", "de": "🛫 Abflüge", "ru": "🛫 Вылеты"},
    "🛬 İnenler": {"en": "🛬 Arrivals", "de": "🛬 Ankünfte", "ru": "🛬 Прилёты"},
    "🅿 Yerde": {"en": "🅿 On ground", "de": "🅿 Am Boden", "ru": "🅿 На земле"},
    "Bu uçağın çağrı kodu yok, takibe eklenemedi.": {"en": "This aircraft has no callsign and can't be added to the watchlist.", "de": "Dieses Flugzeug hat kein Rufzeichen und kann nicht hinzugefügt werden.", "ru": "У этого самолёта нет позывного, его нельзя добавить в список."},
    "Bağlı ✓": {"en": "Connected ✓", "de": "Verbunden ✓", "ru": "Подключено ✓"},
    "Chart için havalimanı kodunu yaz (örn. LTAC, KJFK).": {"en": "Enter an airport code for charts (e.g. LTAC, KJFK).", "de": "Flughafencode für Karten eingeben (z. B. LTAC, KJFK).", "ru": "Введите код аэропорта для схем (напр. LTAC, KJFK)."},
    "uçak": {"en": "aircraft", "de": "Flugzeuge", "ru": "самолётов"},
    "Uçak Takip Sistemi": {"en": "Flight Tracking System", "de": "Flugverfolgungssystem", "ru": "Система отслеживания рейсов"},
    "Uçuş veya tescil ara": {"en": "Search flight or registration", "de": "Flug oder Kennzeichen suchen", "ru": "Поиск рейса или бортового номера"},
    "İRTİFA": {"en": "ALTITUDE", "de": "HÖHE", "ru": "ВЫСОТА"},
    "YER HIZI": {"en": "GROUND SPEED", "de": "GRUNDGESCHW.", "ru": "ПУТЕВАЯ СКОРОСТЬ"},
    "YÖN": {"en": "HEADING", "de": "KURS", "ru": "КУРС"},
    "DİKEY HIZ": {"en": "VERTICAL SPEED", "de": "STEIGRATE", "ru": "ВЕРТ. СКОРОСТЬ"},
    "SONRAKİ NOKTA": {"en": "NEXT WAYPOINT", "de": "NÄCHSTER WEGPUNKT", "ru": "СЛЕД. ТОЧКА"},
    "Rota bilinmiyor (çağrı kodu yok)": {"en": "Route unknown (no callsign)", "de": "Route unbekannt (kein Rufzeichen)", "ru": "Маршрут неизвестен (нет позывного)"},
    "Rota aranıyor...": {"en": "Looking up route...", "de": "Route wird gesucht...", "ru": "Поиск маршрута..."},
    "Rüzgar sakin": {"en": "Wind calm", "de": "Windstill", "ru": "Штиль"},
    "değişken": {"en": "variable", "de": "variabel", "ru": "переменный"},
    "Güncelleme adresi henüz ayarlanmamış.": {"en": "Update address is not set yet.", "de": "Update-Adresse ist noch nicht eingestellt.", "ru": "Адрес обновлений ещё не настроен."},
    "Henüz yayınlanmış bir sürüm yok.": {"en": "No version has been published yet.", "de": "Noch keine Version veröffentlicht.", "ru": "Опубликованных версий пока нет."},
    "En güncel sürümü kullanıyorsun ✓": {"en": "You're on the latest version ✓", "de": "Du nutzt die neueste Version ✓", "ru": "У вас последняя версия ✓"},
    "En güncel sürümü kullanıyorsun.": {"en": "You're on the latest version.", "de": "Du nutzt die neueste Version.", "ru": "У вас последняя версия."},
    "Program EXE olarak çalışmıyor; yayın sayfası tarayıcıda açıldı.": {"en": "The program isn't running as an EXE; the release page was opened in your browser.", "de": "Das Programm läuft nicht als EXE; die Release-Seite wurde im Browser geöffnet.", "ru": "Программа запущена не как EXE; страница релиза открыта в браузере."},
    "takip listesine eklendi.": {"en": "added to the watchlist.", "de": "zur Liste hinzugefügt.", "ru": "добавлен в список."},
    "Bağlı değil (simülatör kapalı mı?)": {"en": "Not connected (is the simulator closed?)", "de": "Nicht verbunden (ist der Simulator geschlossen?)", "ru": "Нет подключения (симулятор закрыт?)"},
    "Simülatörde bir uçuş başlatınca bilgiler burada görünecek.": {"en": "Start a flight in the simulator and its details will appear here.", "de": "Starte einen Flug im Simulator, dann erscheinen die Daten hier.", "ru": "Начните полёт в симуляторе, и данные появятся здесь."},
    "Uçağım": {"en": "My aircraft", "de": "Mein Flugzeug", "ru": "Мой самолёт"},
    "Uçak bilgisi yok": {"en": "No aircraft info", "de": "Keine Flugzeugdaten", "ru": "Нет данных о самолёте"},
    "Telefon yayını açık": {"en": "Phone broadcast on", "de": "Telefon-Übertragung aktiv", "ru": "Трансляция на телефон включена"},
    "adres": {"en": "address", "de": "Adresse", "ru": "адрес"},
    "Dosya bulunamadı (404).": {"en": "File not found (404).", "de": "Datei nicht gefunden (404).", "ru": "Файл не найден (404)."},
    "Gelen dosya PDF değil.": {"en": "The downloaded file isn't a PDF.", "de": "Die geladene Datei ist kein PDF.", "ru": "Загруженный файл не является PDF."},
    "Chart listesi hazırlanıyor...": {"en": "Preparing chart list...", "de": "Kartenliste wird vorbereitet...", "ru": "Подготовка списка схем..."},
    "Ara (RWY, ILS, RNAV...)": {"en": "Search (RWY, ILS, RNAV...)", "de": "Suchen (RWY, ILS, RNAV...)", "ru": "Поиск (RWY, ILS, RNAV...)"},
    "hepsi için yakınlaştır": {"en": "zoom in to see all", "de": "für alle hineinzoomen", "ru": "приблизьте, чтобы увидеть все"},
    "filtre": {"en": "filter", "de": "Filter", "ru": "фильтр"},
    "gizli": {"en": "hidden", "de": "ausgeblendet", "ru": "скрыто"},
    "ekranda bulunamadı. Takip listesine eklersen nerede olursa bulunur.": {"en": "not found on screen. Add it to the watchlist to find it anywhere.", "de": "nicht auf dem Bildschirm gefunden. Zur Liste hinzufügen, um es überall zu finden.", "ru": "не найден на экране. Добавьте в список, чтобы найти его где угодно."},
    "Hazır.": {"en": "Ready.", "de": "Bereit.", "ru": "Готово."},
    "Haritadan bir uçak seç": {"en": "Pick an aircraft on the map", "de": "Wähle ein Flugzeug auf der Karte", "ru": "Выберите самолёт на карте"},
    "Uçuş bilgileri burada görünecek.": {"en": "Flight details will appear here.", "de": "Flugdaten erscheinen hier.", "ru": "Здесь появятся данные рейса."},
    "FİLTRE": {"en": "FILTER", "de": "FILTER", "ru": "ФИЛЬТР"},
    "THY = Türk Hava Yolları · PGT = Pegasus · TKJ = AJet · SXS = SunExpress": {"en": "THY = Turkish Airlines · PGT = Pegasus · TKJ = AJet · SXS = SunExpress", "de": "THY = Turkish Airlines · PGT = Pegasus · TKJ = AJet · SXS = SunExpress", "ru": "THY = Turkish Airlines · PGT = Pegasus · TKJ = AJet · SXS = SunExpress"},
    "Yerdekileri gizle": {"en": "Hide aircraft on ground", "de": "Flugzeuge am Boden ausblenden", "ru": "Скрыть самолёты на земле"},
    "Uygula": {"en": "Apply", "de": "Anwenden", "ru": "Применить"},
    "Temizle": {"en": "Clear", "de": "Zurücksetzen", "ru": "Сбросить"},
    "RENKLER": {"en": "COLORS", "de": "FARBEN", "ru": "ЦВЕТА"},
    "TAKİP LİSTESİ": {"en": "WATCHLIST", "de": "BEOBACHTUNGSLISTE", "ru": "СПИСОК НАБЛЮДЕНИЯ"},
    "Çağrı kodlarını virgülle yaz. Biri havalanınca\nses ve pencereyle haber verilir.": {"en": "Enter callsigns separated by commas. When one takes off\nyou get a sound and a window.", "de": "Rufzeichen mit Kommas trennen. Hebt eines ab,\nwirst du per Ton und Fenster benachrichtigt.", "ru": "Введите позывные через запятую. Когда один взлетит,\nвы получите звук и окно."},
    "Kaydet": {"en": "Save", "de": "Speichern", "ru": "Сохранить"},
    "Uçağımı takip et": {"en": "Follow my aircraft", "de": "Meinem Flugzeug folgen", "ru": "Следить за моим самолётом"},
    "Simülatör açıkken kendiliğinden bağlanır.\nKapalıyken 10 saniyede bir dener.": {"en": "Connects automatically while the simulator is running.\nWhen it's closed, it retries every 10 seconds.", "de": "Verbindet sich automatisch, wenn der Simulator läuft.\nSonst neuer Versuch alle 10 Sekunden.", "ru": "Подключается сам, когда симулятор запущен.\nЕсли закрыт — повтор каждые 10 секунд."},
    "HAVALİMANI ARA": {"en": "SEARCH AIRPORTS", "de": "FLUGHAFEN SUCHEN", "ru": "ПОИСК АЭРОПОРТА"},
    "ICAO, IATA, isim ya da şehir yaz.\nEnter'a basarsan ilk sonuca gider.": {"en": "Type ICAO, IATA, name or city.\nPress Enter to jump to the first result.", "de": "ICAO, IATA, Name oder Stadt eingeben.\nEnter springt zum ersten Treffer.", "ru": "Введите ICAO, IATA, название или город.\nEnter — перейти к первому результату."},
    "GÜNCELLEME": {"en": "UPDATES", "de": "UPDATES", "ru": "ОБНОВЛЕНИЯ"},
    "🔄  Güncellemeyi kontrol et": {"en": "🔄  Check for updates", "de": "🔄  Nach Updates suchen", "ru": "🔄  Проверить обновления"},
    "Program her açılışta yeni sürüm var mı diye kendisi bakar.": {"en": "The program checks for a new version every time it starts.", "de": "Das Programm sucht bei jedem Start nach einer neuen Version.", "ru": "Программа проверяет новую версию при каждом запуске."},
    "DİL / LANGUAGE": {"en": "LANGUAGE", "de": "SPRACHE / LANGUAGE", "ru": "ЯЗЫК / LANGUAGE"},
    "HAKKINDA": {"en": "ABOUT", "de": "ÜBER", "ru": "О ПРОГРАММЕ"},
    "Kaynaklar: adsb.lol, OpenSky (uçaklar) · adsbdb (rota) · planespotters.net (fotoğraf) · aviationweather.gov (METAR) · OurAirports (havalimanları) · DHMİ, FAA (chartlar) · Esri, OpenStreetMap, OpenTopoMap (harita)": {"en": "Sources: adsb.lol, OpenSky (aircraft) · adsbdb (routes) · planespotters.net (photos) · aviationweather.gov (METAR) · OurAirports (airports) · DHMİ, FAA (charts) · Esri, OpenStreetMap, OpenTopoMap (maps)", "de": "Quellen: adsb.lol, OpenSky (Flugzeuge) · adsbdb (Routen) · planespotters.net (Fotos) · aviationweather.gov (METAR) · OurAirports (Flughäfen) · DHMİ, FAA (Karten) · Esri, OpenStreetMap, OpenTopoMap (Karte)", "ru": "Источники: adsb.lol, OpenSky (самолёты) · adsbdb (маршруты) · planespotters.net (фото) · aviationweather.gov (METAR) · OurAirports (аэропорты) · DHMİ, FAA (схемы) · Esri, OpenStreetMap, OpenTopoMap (карты)"},
    "Rota bilinmiyor": {"en": "Route unknown", "de": "Route unbekannt", "ru": "Маршрут неизвестен"},
    "Görüş": {"en": "Visibility", "de": "Sicht", "ru": "Видимость"},
    "Yeni güncelleme var!": {"en": "A new update is available!", "de": "Ein neues Update ist verfügbar!", "ru": "Доступно новое обновление!"},
    "YENİLİKLER": {"en": "WHAT'S NEW", "de": "NEUERUNGEN", "ru": "ЧТО НОВОГО"},
    "Sonra": {"en": "Later", "de": "Später", "ru": "Позже"},
    "İndirme yarım kaldı.": {"en": "The download was incomplete.", "de": "Der Download ist unvollständig.", "ru": "Загрузка не завершена."},
    "Kuruluyor... Program kapanıp yeni sürümle açılacak.": {"en": "Installing... The program will close and reopen with the new version.", "de": "Wird installiert... Das Programm schließt sich und startet mit der neuen Version.", "ru": "Установка... Программа закроется и откроется в новой версии."},
    "HAVA DURUMU (METAR)": {"en": "WEATHER (METAR)", "de": "WETTER (METAR)", "ru": "ПОГОДА (METAR)"},
    "Havada": {"en": "Airborne", "de": "In der Luft", "ru": "В воздухе"},
    "TAKİP BİLDİRİMİ": {"en": "WATCHLIST ALERT", "de": "LISTEN-HINWEIS", "ru": "УВЕДОМЛЕНИЕ"},
    "Haritada göster": {"en": "Show on map", "de": "Auf der Karte zeigen", "ru": "Показать на карте"},
    "Telefon yayını başlatılamadı": {"en": "Phone broadcast could not start", "de": "Telefon-Übertragung konnte nicht starten", "ru": "Не удалось запустить трансляцию на телефон"},
    "Ücretsiz chart kaynağı bulunamadı. Şimdilik Türkiye (LT..) ve ABD havalimanları destekleniyor.": {"en": "No free chart source found. Currently Turkish (LT..) and US airports are supported.", "de": "Keine kostenlose Kartenquelle gefunden. Derzeit werden türkische (LT..) und US-Flughäfen unterstützt.", "ru": "Бесплатный источник схем не найден. Пока поддерживаются аэропорты Турции (LT..) и США."},
    "Chartlar": {"en": "Charts", "de": "Karten", "ru": "Схемы"},
    "Yeniden indir": {"en": "Download again", "de": "Erneut laden", "ru": "Скачать заново"},
    "Ekranda": {"en": "On screen:", "de": "Auf dem Bildschirm:", "ru": "На экране:"},
    "Kaynak": {"en": "Source", "de": "Quelle", "ru": "Источник"},
    "Chart Aç": {"en": "Open charts", "de": "Karten öffnen", "ru": "Открыть схемы"},
    "Takibe ekle": {"en": "Add to watchlist", "de": "Zur Liste", "ru": "В список"},
    "Kapat": {"en": "Close", "de": "Schließen", "ru": "Закрыть"},
    "Kontrol edilemedi": {"en": "Could not check", "de": "Prüfung fehlgeschlagen", "ru": "Не удалось проверить"},
    "Güncelleme kontrol edilemedi": {"en": "Could not check for updates", "de": "Update-Prüfung fehlgeschlagen", "ru": "Не удалось проверить обновления"},
    "Yeni sürüm var": {"en": "New version available", "de": "Neue Version verfügbar", "ru": "Есть новая версия"},
    "⬇  Tekrar dene": {"en": "⬇  Try again", "de": "⬇  Erneut versuchen", "ru": "⬇  Повторить"},
    "Güncelleme indirilemedi": {"en": "Update could not be downloaded", "de": "Update konnte nicht geladen werden", "ru": "Не удалось скачать обновление"},
    "Güncelleme kurulamadı": {"en": "Update could not be installed", "de": "Update konnte nicht installiert werden", "ru": "Не удалось установить обновление"},
    "Yeniden başlatılamadı": {"en": "Could not restart", "de": "Neustart fehlgeschlagen", "ru": "Не удалось перезапустить"},
    "Liste boş. Çağrı kodlarını yukarıya\nvirgülle yazıp Kaydet'e bas.": {"en": "The list is empty. Type callsigns above,\nseparated by commas, and press Save.", "de": "Die Liste ist leer. Oben Rufzeichen mit Kommas\neingeben und Speichern drücken.", "ru": "Список пуст. Введите позывные выше\nчерез запятую и нажмите «Сохранить»."},
    "Havada değil": {"en": "Not airborne", "de": "Nicht in der Luft", "ru": "Не в воздухе"},
    "Chart bulunamadı": {"en": "No charts found", "de": "Keine Karten gefunden", "ru": "Схемы не найдены"},
    "İndiriliyor": {"en": "Downloading", "de": "Wird geladen", "ru": "Загрузка"},
    "Aramaya uyan chart yok.": {"en": "No charts match your search.", "de": "Keine passenden Karten.", "ru": "Нет схем по запросу."},
    "bu dosyada bulunamadı.": {"en": "not found in this file.", "de": "in dieser Datei nicht gefunden.", "ru": "не найдено в этом файле."},
    "PDF gösterici kurulu değil. Komut İstemi'ne yaz: pip install pymupdf": {"en": "PDF viewer is not installed. Run in Command Prompt: pip install pymupdf", "de": "PDF-Anzeige ist nicht installiert. In der Eingabeaufforderung: pip install pymupdf", "ru": "Просмотрщик PDF не установлен. В командной строке: pip install pymupdf"},
    "sayfa": {"en": "page", "de": "Seite", "ru": "стр."},
    "Sayfa": {"en": "Page", "de": "Seite", "ru": "Стр."},
    "Havalimanı listesi yükleniyor...": {"en": "Loading airport list...", "de": "Flughafenliste wird geladen...", "ru": "Загрузка списка аэропортов..."},
    "En az 2 harf yaz.": {"en": "Type at least 2 letters.", "de": "Mindestens 2 Zeichen eingeben.", "ru": "Введите не менее 2 символов."},
    "Sonuç bulunamadı.": {"en": "No results.", "de": "Keine Ergebnisse.", "ru": "Ничего не найдено."},
    "Havalimanı listesi yüklenemedi": {"en": "Airport list could not be loaded", "de": "Flughafenliste konnte nicht geladen werden", "ru": "Не удалось загрузить список аэропортов"},
    "uçak gizlendi": {"en": "aircraft hidden", "de": "Flugzeuge ausgeblendet", "ru": "самолётов скрыто"},
    "OpenSky verisi": {"en": "OpenSky data", "de": "OpenSky-Daten", "ru": "данные OpenSky"},
    "bulundu.": {"en": "found.", "de": "gefunden.", "ru": "найден."},
    "Yüklü sürüm": {"en": "Installed version", "de": "Installierte Version", "ru": "Установленная версия"},
    "Rüzgar": {"en": "Wind", "de": "Wind", "ru": "Ветер"},
    "Çevredeki canlı trafik": {"en": "Live traffic nearby", "de": "Live-Verkehr in der Nähe", "ru": "Живой трафик рядом"},
    "15.000 ft altı": {"en": "below 15,000 ft", "de": "unter 15.000 ft", "ru": "ниже 15 000 ft"},
    "Uçağa çift tıkla: haritada seç": {"en": "Double-click an aircraft to select it on the map", "de": "Doppelklick auf ein Flugzeug: auf der Karte auswählen", "ru": "Двойной щелчок по самолёту — выбрать на карте"},
    "Bilinmiyor": {"en": "Unknown", "de": "Unbekannt", "ru": "Неизвестно"},
    "kontrol": {"en": "checking", "de": "Prüfung", "ru": "проверка"},
    "havada": {"en": "is airborne", "de": "ist in der Luft", "ru": "в воздухе"},
    "tüm sayfalar": {"en": "all pages", "de": "alle Seiten", "ru": "все страницы"},
    "Veri alınamadı": {"en": "Could not get data", "de": "Daten nicht verfügbar", "ru": "Не удалось получить данные"},
    "Rota alınamadı (bağlantı), tekrar denenecek": {"en": "Route unavailable (connection), will retry", "de": "Route nicht abrufbar (Verbindung), neuer Versuch folgt", "ru": "Маршрут недоступен (связь), будет повтор"},
    "Hava durumu alınamadı (bağlantı).": {"en": "Weather unavailable (connection).", "de": "Wetter nicht abrufbar (Verbindung).", "ru": "Погода недоступна (связь)."},
    "hamle": {"en": "gusts", "de": "Böen", "ru": "порывы"},
    "İndirilemedi": {"en": "Download failed", "de": "Download fehlgeschlagen", "ru": "Ошибка загрузки"},
    "ft/dk": {"en": "ft/min", "de": "ft/min", "ru": "фт/мин"},
    "Hata": {"en": "Error", "de": "Fehler", "ru": "Ошибка"},
    "Bu havalimanında bu türde chart yok": {"en": "This airport has no charts of this type", "de": "Dieser Flughafen hat keine Karten dieses Typs", "ru": "У этого аэропорта нет схем этого типа"},
    "Tekrar basarsan sonrakine geçer.": {"en": "Press again for the next one.", "de": "Erneut drücken für den nächsten Treffer.", "ru": "Нажмите ещё раз для следующего."},
    "Bu havalimanı METAR yayınlamıyor.": {"en": "This airport doesn't publish METAR.", "de": "Dieser Flughafen veröffentlicht kein METAR.", "ru": "Этот аэропорт не публикует METAR."},
    "Koyu": {"en": "Dark", "de": "Dunkel", "ru": "Тёмная"},
    "Normal": {"en": "Normal", "de": "Normal", "ru": "Обычная"},
    "Açık": {"en": "Light", "de": "Hell", "ru": "Светлая"},
    "Arazi": {"en": "Terrain", "de": "Gelände", "ru": "Рельеф"},
    "Tüm irtifalar": {"en": "All altitudes", "de": "Alle Höhen", "ru": "Все высоты"},
    "10.000 ft üstü": {"en": "Above 10,000 ft", "de": "Über 10.000 ft", "ru": "Выше 10 000 ft"},
    "20.000 ft üstü": {"en": "Above 20,000 ft", "de": "Über 20.000 ft", "ru": "Выше 20 000 ft"},
    "30.000 ft üstü": {"en": "Above 30,000 ft", "de": "Über 30.000 ft", "ru": "Выше 30 000 ft"},
    "10.000 ft altı": {"en": "Below 10,000 ft", "de": "Unter 10.000 ft", "ru": "Ниже 10 000 ft"},
    "10.000 – 25.000 ft": {"en": "10,000 – 25,000 ft", "de": "10.000 – 25.000 ft", "ru": "10 000 – 25 000 ft"},
    "25.000 ft üstü": {"en": "Above 25,000 ft", "de": "Über 25.000 ft", "ru": "Выше 25 000 ft"},
    "Yerde / bilinmiyor": {"en": "On ground / unknown", "de": "Am Boden / unbekannt", "ru": "На земле / неизвестно"},
    "Seçili uçak": {"en": "Selected aircraft", "de": "Ausgewähltes Flugzeug", "ru": "Выбранный самолёт"},
    "Senin uçağın (MSFS)": {"en": "Your aircraft (MSFS)", "de": "Dein Flugzeug (MSFS)", "ru": "Ваш самолёт (MSFS)"},
    "Dil değişti, program yeniden açılıyor...": {"en": "Language changed, restarting...", "de": "Sprache geändert, Neustart...", "ru": "Язык изменён, перезапуск..."},
    "OpenSky · dünya": {"en": "OpenSky · world", "de": "OpenSky · Welt", "ru": "OpenSky · мир"},
    "adsb.lol · bölge": {"en": "adsb.lol · region", "de": "adsb.lol · Region", "ru": "adsb.lol · регион"},
    "yakınlaştır": {"en": "zoom in", "de": "hineinzoomen", "ru": "приблизьте"},
    "Veri alınamadı, tekrar denenecek": {"en": "Could not get data, will retry", "de": "Keine Daten, neuer Versuch folgt", "ru": "Нет данных, будет повтор"},
    "şu an havada!": {"en": "is airborne now!", "de": "ist jetzt in der Luft!", "ru": "сейчас в воздухе!"},
    "Göster": {"en": "Show", "de": "Zeigen", "ru": "Показать"},
    "Adres kaydedildi": {"en": "Address saved", "de": "Adresse gespeichert", "ru": "Адрес сохранён"},
    "FAA chart dizini indiriliyor (yaklaşık 16 MB, sadece ilk seferde)...": {"en": "Downloading FAA chart index (about 16 MB, first time only)...", "de": "FAA-Kartenverzeichnis wird geladen (ca. 16 MB, nur beim ersten Mal)...", "ru": "Загрузка индекса схем FAA (около 16 МБ, только в первый раз)..."},
    "FAA dizini indirilemedi": {"en": "FAA index could not be downloaded", "de": "FAA-Verzeichnis konnte nicht geladen werden", "ru": "Не удалось загрузить индекс FAA"},
    "Chartlar ayıklanıyor...": {"en": "Extracting charts...", "de": "Karten werden ausgelesen...", "ru": "Извлечение схем..."},
    "ücretsiz chart bulunamadı. Şimdilik Türkiye (LT..) ve ABD destekleniyor.": {"en": "no free charts found. Currently Turkey (LT..) and the US are supported.", "de": "keine kostenlosen Karten gefunden. Derzeit werden die Türkei (LT..) und die USA unterstützt.", "ru": "бесплатные схемы не найдены. Пока поддерживаются Турция (LT..) и США."},
    "Havalimanı listesi indiriliyor (yaklaşık 12 MB, ayda bir)...": {"en": "Downloading airport list (about 12 MB, once a month)...", "de": "Flughafenliste wird geladen (ca. 12 MB, einmal im Monat)...", "ru": "Загрузка списка аэропортов (около 12 МБ, раз в месяц)..."},
    "Havalimanı listesi hazırlanıyor...": {"en": "Preparing airport list...", "de": "Flughafenliste wird vorbereitet...", "ru": "Подготовка списка аэропортов..."},
    "Havalimanı listesi indirilemedi. İnternet bağlantını kontrol et.": {"en": "Airport list could not be downloaded. Check your internet connection.", "de": "Flughafenliste konnte nicht geladen werden. Prüfe deine Internetverbindung.", "ru": "Не удалось загрузить список аэропортов. Проверьте подключение к интернету."},
    "Sunucu hatası": {"en": "Server error", "de": "Serverfehler", "ru": "Ошибка сервера"},
    "bağlantı hatası": {"en": "connection error", "de": "Verbindungsfehler", "ru": "ошибка соединения"},
    "Şimdi güncelle": {"en": "Update now", "de": "Jetzt aktualisieren", "ru": "Обновить сейчас"},
    "Bu sürümde APK dosyası yok.": {"en": "This release has no APK file.", "de": "Diese Version enthält keine APK-Datei.", "ru": "В этом релизе нет файла APK."},
    "Kurulum ekranı açılıyor... Açılan pencerede \"Güncelle\"ye bas.": {"en": "Opening the installer... Tap \"Update\" in the window that opens.", "de": "Installation wird geöffnet... Tippe im Fenster auf „Aktualisieren“.", "ru": "Открывается установщик... Нажмите «Обновить» в появившемся окне."},
    "Kurulum açılamadı": {"en": "Installer could not be opened", "de": "Installation konnte nicht geöffnet werden", "ru": "Не удалось открыть установщик"},
    "ROTA": {"en": "ROUTE", "de": "ROUTE", "ru": "МАРШРУТ"},
    "Rota alınamadı (bağlantı)": {"en": "Route unavailable (connection)", "de": "Route nicht abrufbar (Verbindung)", "ru": "Маршрут недоступен (связь)"},
    "Seçimi kaldır": {"en": "Deselect", "de": "Auswahl aufheben", "ru": "Снять выбор"},
    "HARİTA": {"en": "MAP", "de": "KARTE", "ru": "КАРТА"},
    "ÇEVREDEKİ CANLI TRAFİK (40 km)": {"en": "LIVE TRAFFIC NEARBY (40 km)", "de": "LIVE-VERKEHR IN DER NÄHE (40 km)", "ru": "ЖИВОЙ ТРАФИК РЯДОМ (40 км)"},
    "Trafik, haritada o an yüklü uçaklardan hesaplanır. Boş görünüyorsa önce \"Haritada göster\"e bas.": {"en": "Traffic is calculated from the aircraft currently loaded on the map. If it's empty, tap \"Show on map\" first.", "de": "Der Verkehr wird aus den gerade auf der Karte geladenen Flugzeugen berechnet. Ist er leer, zuerst „Auf der Karte zeigen“ tippen.", "ru": "Трафик считается по самолётам, загруженным на карте. Если пусто, сначала нажмите «Показать на карте»."},
    "haritada görmek için dokun": {"en": "tap to see it on the map", "de": "tippen für die Karte", "ru": "нажмите, чтобы увидеть на карте"},
    "Takip Listesi": {"en": "Watchlist", "de": "Beobachtungsliste", "ru": "Список наблюдения"},
    "Çağrı kodu ekle. Uçak havalanınca haber verilir.": {"en": "Add a callsign. You'll be notified when the aircraft takes off.", "de": "Rufzeichen hinzufügen. Du wirst beim Abheben benachrichtigt.", "ru": "Добавьте позывной. Вы получите уведомление при взлёте."},
    "Çağrı kodu yaz": {"en": "Enter a callsign", "de": "Rufzeichen eingeben", "ru": "Введите позывной"},
    "Liste boş.": {"en": "The list is empty.", "de": "Die Liste ist leer.", "ru": "Список пуст."},
    "Bilgisayar aranıyor... EXE açık mı, aynı Wi-Fi'de misin?": {"en": "Looking for the computer... Is the EXE open and are you on the same Wi-Fi?", "de": "Computer wird gesucht... Ist die EXE offen und bist du im selben WLAN?", "ru": "Поиск компьютера... EXE открыт, вы в той же сети Wi-Fi?"},
    "Bilgisayara ulaşılamıyor": {"en": "Can't reach the computer", "de": "Computer nicht erreichbar", "ru": "Компьютер недоступен"},
    "EXE açık mı?": {"en": "Is the EXE open?", "de": "Ist die EXE offen?", "ru": "EXE открыт?"},
    "Bilgisayara bağlı ✓ · Simülatör kapalı ya da uçuş başlamadı": {"en": "Connected to computer ✓ · Simulator closed or no flight started", "de": "Mit Computer verbunden ✓ · Simulator geschlossen oder kein Flug gestartet", "ru": "Связь с компьютером ✓ · Симулятор закрыт или полёт не начат"},
    "Bilgisayardaki EXE üzerinden simülatördeki uçağın.": {"en": "Your simulator aircraft, via the EXE on your computer.", "de": "Dein Simulator-Flugzeug, über die EXE auf dem Computer.", "ru": "Ваш самолёт в симуляторе через EXE на компьютере."},
    "Haritada takip et": {"en": "Follow on map", "de": "Auf der Karte folgen", "ru": "Следить на карте"},
    "İzi sil": {"en": "Clear trail", "de": "Spur löschen", "ru": "Стереть след"},
    "BAĞLANTI": {"en": "CONNECTION", "de": "VERBINDUNG", "ru": "ПОДКЛЮЧЕНИЕ"},
    "Bilgisayar otomatik bulundu": {"en": "Computer found automatically", "de": "Computer automatisch gefunden", "ru": "Компьютер найден автоматически"},
    "Telefon ve bilgisayar aynı Wi-Fi'deyse bilgisayar kendiliğinden bulunur. Bulunmazsa EXE'nin MSFS sekmesinde yazan adresi buraya gir.": {"en": "If the phone and computer are on the same Wi-Fi, the computer is found automatically. If not, enter the address shown on the EXE's MSFS tab.", "de": "Sind Telefon und Computer im selben WLAN, wird der Computer automatisch gefunden. Sonst die Adresse aus dem MSFS-Tab der EXE eingeben.", "ru": "Если телефон и компьютер в одной сети Wi-Fi, компьютер найдётся сам. Иначе введите адрес со вкладки MSFS в EXE."},
    "Bilgisayar adresi (192.168...)": {"en": "Computer address (192.168...)", "de": "Computer-Adresse (192.168...)", "ru": "Адрес компьютера (192.168...)"},
    "ICAO kodu yazıp Ara'ya bas. Türkiye (LT..) ve ABD havalimanları destekleniyor.": {"en": "Enter an ICAO code and tap Search. Turkish (LT..) and US airports are supported.", "de": "ICAO-Code eingeben und Suchen tippen. Türkische (LT..) und US-Flughäfen werden unterstützt.", "ru": "Введите код ICAO и нажмите «Поиск». Поддерживаются аэропорты Турции (LT..) и США."},
    "ICAO kodu": {"en": "ICAO code", "de": "ICAO-Code", "ru": "Код ICAO"},
    "Türkiye chartları DHMİ'nin tek dosyasında. Önce yazılı bilgi sayfaları gelir, chartlar çoğunlukla dosyanın sonlarındadır. Kaydırarak ilerle, iki parmakla yakınlaştır.": {"en": "Turkish charts are in a single DHMİ file. Text pages come first; the charts are mostly near the end. Scroll through and pinch to zoom.", "de": "Türkische Karten sind in einer einzigen DHMİ-Datei. Zuerst kommen Textseiten, die Karten stehen meist am Ende. Scrollen und mit zwei Fingern zoomen.", "ru": "Турецкие схемы в одном файле DHMİ. Сначала идут текстовые страницы, схемы обычно в конце. Листайте и масштабируйте двумя пальцами."},
    "Havalimanları": {"en": "Airports", "de": "Flughäfen", "ru": "Аэропорты"},
    "ICAO, IATA, isim ya da şehir yaz. Dokununca hava durumu ve trafik açılır.": {"en": "Type ICAO, IATA, name or city. Tap a result for weather and traffic.", "de": "ICAO, IATA, Name oder Stadt eingeben. Antippen zeigt Wetter und Verkehr.", "ru": "Введите ICAO, IATA, название или город. Нажмите — откроются погода и трафик."},
    "Güncellemeyi kontrol et": {"en": "Check for updates", "de": "Nach Updates suchen", "ru": "Проверить обновления"},
    "Güncellemeyi yükle": {"en": "Install update", "de": "Update installieren", "ru": "Установить обновление"},
    "Uygulama her açılışta yeni sürüm var mı diye kendisi bakar.": {"en": "The app checks for a new version every time it opens.", "de": "Die App sucht bei jedem Start nach einer neuen Version.", "ru": "Приложение проверяет новую версию при каждом запуске."},
    "Harita": {"en": "Map", "de": "Karte", "ru": "Карта"},
    "Güncellemek için tıkla.": {"en": "Click to update.", "de": "Zum Aktualisieren klicken.", "ru": "Нажмите, чтобы обновить."},
    "Güncellemek için dokun.": {"en": "Tap to update.", "de": "Zum Aktualisieren tippen.", "ru": "Нажмите, чтобы обновить."},
    "Güncelle": {"en": "Update", "de": "Aktualisieren", "ru": "Обновить"},
    "Kapalıyken de bildir": {"en": "Notify when closed too", "de": "Auch geschlossen melden", "ru": "Уведомлять и в закрытом виде"},
    "Program kapalıyken de yeni sürümü Windows bildirimiyle haber verir.": {"en": "Shows a Windows notification about new versions even when the program is closed.", "de": "Meldet neue Versionen per Windows-Benachrichtigung, auch wenn das Programm geschlossen ist.", "ru": "Сообщает о новой версии уведомлением Windows, даже когда программа закрыта."},
    "Uygulama kapalıyken de güncellemeleri bildir": {"en": "Notify about updates even when the app is closed", "de": "Auch bei geschlossener App über Updates informieren", "ru": "Сообщать об обновлениях, даже когда приложение закрыто"},
}


def t(metin):
    """Metni seçili dile çevirir (Türkçe ise olduğu gibi döner)."""
    if DIL == "tr":
        return metin
    return CEVIRI.get(metin, {}).get(DIL, metin)


HARITA_MODLARI = {
    "Koyu": ("https://server.arcgisonline.com/ArcGIS/rest/services/"
             "Canvas/World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}", 16),
    "Uydu": ("https://server.arcgisonline.com/ArcGIS/rest/services/"
             "World_Imagery/MapServer/tile/{z}/{y}/{x}", 19),
    "Normal": ("https://a.tile.openstreetmap.org/{z}/{x}/{y}.png", 19),
    "Açık": ("https://server.arcgisonline.com/ArcGIS/rest/services/"
             "Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}", 16),
    "Arazi": ("https://a.tile.opentopomap.org/{z}/{x}/{y}.png", 17),
}

# ================== TEMA ==================
ARKA = "#12151a"
PANEL = "#1a1f26"
KART = "#232a34"
KENAR = "#2e3642"
YAZI = "#e6edf3"
SOLUK = "#8b949e"
VURGU = "#f2b632"
VURGU_KOYU = "#cf9a24"
SECILI_RENK = "#e53935"
MSFS_RENK = "#3b8eea"
YAZI_TIPI = "Segoe UI"


def F(boyut, kalin=False):
    return (YAZI_TIPI, boyut, "bold") if kalin else (YAZI_TIPI, boyut)


def sayi(x):
    return f"{int(x):,}".replace(",", ".")


ctk.set_appearance_mode("dark")

# ================== DURUM ==================
veri_kuyrugu = queue.Queue()
havalimani_kuyrugu = queue.Queue()
takip_kuyrugu = queue.Queue()
rota_kuyrugu = queue.Queue()
rota_onbellek = {}      # çağrı kodu -> rota bilgisi (None = bilinmiyor)
rota_soruluyor = set()
rota_cizgileri = []
foto_kuyrugu = queue.Queue()
foto_onbellek = {}      # hex -> (resim, fotoğrafçı, bağlantı) / None
foto_soruluyor = set()
foto_aktif = None
foto_link = ""
metar_kuyrugu = queue.Queue()
guncelleme_kuyrugu = queue.Queue()
guncelleme_bilgi = None
guncelleme_penceresi = None
guncelleme_inis = None

filtre_havayollari = [x for x in ayarlar.get("filtre_havayolu", []) if isinstance(x, str)]
filtre_min_irtifa = int(ayarlar.get("filtre_irtifa", 0) or 0)
filtre_yer_gizle = bool(ayarlar.get("filtre_yer", False))

isaretler = []
simge_onbellek = {}
son_ucaklar = {}
izler = {}
secili_hex = None
iz_cizgisi = None
veri_cekiliyor = False
son_toplam = 0
son_kaynak_dunya = False

son_gorunum = None
degisim_zamani = 0.0
bekleyen_yukleme = True
son_istek = 0.0
son_opensky = 0.0

havalimanlari = []
tum_havalimanlari = []
havalimani_isaretleri = []
havalimani_bekleyen = True
son_havalimani_cizim = 0.0
havalimani_simge = None
aktif_havalimani = None
havalimani_penceresi = None
hv_listeler = {}

takip_listesi = []
takip_durumlari = {}
havadaki_takipler = set()
takip_calisiyor = False
son_takip = 0.0

msfs_kilit = threading.Lock()
msfs_veri = None
msfs_durum_yazi = t("SimConnect kurulu değil") if not SIMCONNECT_VAR else t("Bağlanılıyor...")
msfs_isaret = None
msfs_iz = []
msfs_iz_cizgisi = None
yayin_durum = t("Telefon yayını başlatılıyor...")

faa_dizin = {}
faa_dongu = None


# ================== YARDIMCILAR ==================
def mesafe_km(lat1, lon1, lat2, lon2):
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def koyu_liste(ebeveyn, **ayar):
    return tk.Listbox(ebeveyn, bg=KART, fg=YAZI, selectbackground=VURGU, selectforeground="#111",
                      highlightthickness=0, borderwidth=0, activestyle="none",
                      font=("Consolas", 10), **ayar)


def yeni_pencere(baslik, boyut):
    p = ctk.CTkToplevel(pencere)
    p.title(baslik)
    p.geometry(boyut)
    p.configure(fg_color=ARKA)
    p.after(200, p.lift)
    p.after(250, p.focus_force)
    return p


def bildir(metin):
    ileti_etiket.configure(text=metin)


# ================== SİMGELER ==================
def ucak_resmi(renk):
    boyut = 32
    resim = Image.new("RGBA", (boyut, boyut), (0, 0, 0, 0))
    c = ImageDraw.Draw(resim)
    govde = [(16, 2), (18, 6), (18, 13), (30, 19), (30, 22), (18, 19),
             (18, 25), (22, 28), (22, 30), (16, 28), (10, 30), (10, 28),
             (14, 25), (14, 19), (2, 22), (2, 19), (14, 13), (14, 6)]
    c.polygon(govde, fill=renk, outline=(0, 0, 0, 200))
    return resim


def simge_al(renk, yon):
    aci = int(round((yon or 0) / 10.0)) * 10 % 360
    anahtar = (renk, aci)
    if anahtar not in simge_onbellek:
        resim = ucak_resmi(renk).rotate(-aci, resample=Image.BICUBIC)
        simge_onbellek[anahtar] = ImageTk.PhotoImage(resim)
    return simge_onbellek[anahtar]


def havalimani_simgesi_al():
    global havalimani_simge
    if havalimani_simge is None:
        resim = Image.new("RGBA", (14, 14), (0, 0, 0, 0))
        c = ImageDraw.Draw(resim)
        c.ellipse((1, 1, 12, 12), fill="#1565c0", outline="white", width=2)
        havalimani_simge = ImageTk.PhotoImage(resim)
    return havalimani_simge


def irtifa_rengi(irtifa):
    if not isinstance(irtifa, (int, float)):
        return "#9e9e9e"
    if irtifa < 10000:
        return "#43a047"
    if irtifa < 25000:
        return "#fb8c00"
    return "#fdd835"


# ================== UÇAK VERİSİ ==================
# Ücretsiz, hesapsız bölge kaynakları. Biri cevap vermezse sıradakine geçilir.
BOLGE_KAYNAKLARI = [
    ("adsb.lol", "https://api.adsb.lol/v2/point/{lat:.3f}/{lon:.3f}/{r}",
     "https://api.adsb.lol/v2/callsign/{c}"),
    ("airplanes.live", "https://api.airplanes.live/v2/point/{lat:.3f}/{lon:.3f}/{r}",
     "https://api.airplanes.live/v2/callsign/{c}"),
    ("adsb.fi", "https://opendata.adsb.fi/api/v2/lat/{lat:.3f}/lon/{lon:.3f}/dist/{r}",
     "https://opendata.adsb.fi/api/v2/callsign/{c}"),
]
aktif_kaynak = 0
son_bolge_adi = "adsb.lol"


def _kaynaktan_cek(adres_fn):
    """Kaynakları sırayla dener; çalışan kaynağı hatırlar."""
    global aktif_kaynak, son_bolge_adi
    hatalar = []
    n = len(BOLGE_KAYNAKLARI)
    for k in range(n):
        i = (aktif_kaynak + k) % n
        ad = BOLGE_KAYNAKLARI[i][0]
        try:
            cevap = requests.get(adres_fn(BOLGE_KAYNAKLARI[i]), headers=UA, timeout=15)
            cevap.raise_for_status()
            j = cevap.json()
            liste = j.get("ac") if j.get("ac") is not None else j.get("aircraft")
            if liste is None:
                raise Exception("boş cevap")
            aktif_kaynak, son_bolge_adi = i, ad
            return liste
        except Exception as hata:
            hatalar.append(f"{ad}: {type(hata).__name__}")
    raise Exception(" | ".join(hatalar))


def adsblol_cek(enlem, boylam):
    return _kaynaktan_cek(lambda k: k[1].format(lat=enlem, lon=boylam, r=YARICAP))


def opensky_cek(sinirlar):
    url = "https://opensky-network.org/api/states/all"
    parametreler = {}
    if sinirlar:
        parametreler = dict(zip(("lamin", "lomin", "lamax", "lomax"), sinirlar))
    cevap = requests.get(url, params=parametreler, timeout=30)
    if cevap.status_code == 429:
        raise Exception(t("OpenSky günlük limiti doldu. Yakınlaştırırsan adsb.lol ile devam eder."))
    cevap.raise_for_status()
    ucaklar = []
    for s in cevap.json().get("states") or []:
        lon, lat = s[5], s[6]
        if lat is None or lon is None:
            continue
        irtifa_m = s[7]
        if s[8]:
            irtifa = "ground"
        elif irtifa_m is not None:
            irtifa = int(irtifa_m * 3.28084)
        else:
            irtifa = None
        ucaklar.append({
            "hex": s[0], "flight": s[1], "ulke": s[2], "lat": lat, "lon": lon,
            "alt_baro": irtifa,
            "gs": round(s[9] * 1.94384, 1) if s[9] is not None else None,
            "track": s[10],
            "baro_rate": int(s[11] * 196.85) if s[11] is not None else None,
            "squawk": s[14],
        })
    return ucaklar


def gorunen_sinirlar():
    try:
        g, y = harita.winfo_width(), harita.winfo_height()
        lamax, lomin = harita.convert_canvas_coords_to_decimal_coords(0, 0)
        lamin, lomax = harita.convert_canvas_coords_to_decimal_coords(g, y)
    except Exception:
        return None
    if lomax - lomin >= 300 or lomax <= lomin:
        return None
    lamin, lamax = max(lamin, -90), min(lamax, 90)
    lomin, lomax = max(lomin, -180), min(lomax, 180)
    return (round(lamin, 2), round(lomin, 2), round(lamax, 2), round(lomax, 2))


def dunya_gorunumu_mu():
    return round(harita.zoom) < DUNYA_ZOOM_ESIGI


def veri_cek(dunya, enlem, boylam, sinirlar):
    try:
        if dunya:
            veri_kuyrugu.put((True, opensky_cek(sinirlar)))
        else:
            veri_kuyrugu.put((False, adsblol_cek(enlem, boylam)))
    except Exception as hata:
        veri_kuyrugu.put((dunya, hata))


def yenile():
    global veri_cekiliyor, son_istek, son_opensky
    if veri_cekiliyor:
        return
    veri_cekiliyor = True
    simdi = time.time()
    son_istek = simdi
    enlem, boylam = harita.get_position()
    dunya = dunya_gorunumu_mu()
    sinirlar = None
    if dunya:
        son_opensky = simdi
        sinirlar = gorunen_sinirlar()
    durum_etiket.configure(text=t("Veri çekiliyor...") + (" (OpenSky)" if dunya else f" ({son_bolge_adi})"))
    threading.Thread(target=veri_cek, args=(dunya, enlem, boylam, sinirlar), daemon=True).start()


def buton_yenile():
    global bekleyen_yukleme
    bekleyen_yukleme = True


# ================== ROTA (KALKIŞ → VARIŞ) ==================
def _hv_yazi(h):
    if not isinstance(h, dict):
        return "?"
    kod = h.get("icao_code") or h.get("iata_code") or "?"
    sehir = h.get("municipality") or h.get("name") or ""
    return f"{kod} {sehir}".strip()


def _hv_konum(h):
    try:
        return (float(h["latitude"]), float(h["longitude"]))
    except Exception:
        return None


def rota_getir(cagri):
    """Çağrı kodundan kalkış ve varış havalimanını bulur (adsbdb, ücretsiz)."""
    bilgi = None
    try:
        cevap = requests.get(f"https://api.adsbdb.com/v0/callsign/{cagri}", timeout=10, headers=UA)
        if cevap.status_code == 200:
            rota = (cevap.json().get("response") or {})
            rota = rota.get("flightroute") if isinstance(rota, dict) else None
            if isinstance(rota, dict):
                o, d = rota.get("origin") or {}, rota.get("destination") or {}
                bilgi = {
                    "yazi": f"🛫 {_hv_yazi(o)}   →   🛬 {_hv_yazi(d)}",
                    "o": _hv_konum(o), "d": _hv_konum(d),
                    "o_kod": o.get("icao_code") or o.get("iata_code") or "",
                    "d_kod": d.get("icao_code") or d.get("iata_code") or "",
                }
    except Exception:
        bilgi = False    # bağlantı hatası: önbelleğe yazma, sonra tekrar dene
    rota_kuyrugu.put((cagri, bilgi))


def rota_goster(cagri):
    if not cagri:
        p_rota.configure(text=t("Rota bilinmiyor (çağrı kodu yok)"))
        return
    if cagri in rota_onbellek:
        r = rota_onbellek[cagri]
        p_rota.configure(text=r["yazi"] if r else t("Rota bilinmiyor"))
        return
    if cagri not in rota_soruluyor:
        p_rota.configure(text=t("Rota aranıyor..."))
        rota_soruluyor.add(cagri)
        threading.Thread(target=rota_getir, args=(cagri,), daemon=True).start()


def _buyuk_daire(a, b, n=64):
    """İki nokta arasındaki en kısa yolu (büyük daire) noktalara böler."""
    lat1, lon1, lat2, lon2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    d = 2 * math.asin(min(1.0, math.sqrt(math.sin((lat2 - lat1) / 2) ** 2 +
                                         math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2)))
    if d < 1e-6:
        return [a, b]
    noktalar = []
    onceki_lon = None
    for i in range(n + 1):
        f = i / n
        k1 = math.sin((1 - f) * d) / math.sin(d)
        k2 = math.sin(f * d) / math.sin(d)
        x = k1 * math.cos(lat1) * math.cos(lon1) + k2 * math.cos(lat2) * math.cos(lon2)
        y = k1 * math.cos(lat1) * math.sin(lon1) + k2 * math.cos(lat2) * math.sin(lon2)
        z = k1 * math.sin(lat1) + k2 * math.sin(lat2)
        lat = math.degrees(math.atan2(z, math.hypot(x, y)))
        lon = math.degrees(math.atan2(y, x))
        if onceki_lon is not None:          # 180. boylamı geçerken çizgi dünyayı dolaşmasın
            while lon - onceki_lon > 180:
                lon -= 360
            while lon - onceki_lon < -180:
                lon += 360
        onceki_lon = lon
        noktalar.append((lat, lon))
    return noktalar


def rotayi_temizle():
    for c in rota_cizgileri:
        try:
            c.delete()
        except Exception:
            pass
    rota_cizgileri.clear()


def rotayi_ciz():
    """Seçili uçağın kalkış → uçak (düz gri) ve uçak → varış (kesikli sarı) çizgisi."""
    rotayi_temizle()
    u = son_ucaklar.get(secili_hex)
    if not u:
        return
    r = rota_onbellek.get((u.get("flight") or "").strip().upper())
    if not isinstance(r, dict) or not r.get("o") or not r.get("d"):
        return
    ucak = (u["lat"], u["lon"])
    gecen = _buyuk_daire(r["o"], ucak, 48)
    kalan = _buyuk_daire(ucak, r["d"], 120)
    rota_cizgileri.append(harita.set_path(gecen, color="#9aa4af", width=2))
    for i in range(0, len(kalan) - 1, 2):
        rota_cizgileri.append(harita.set_path([kalan[i], kalan[i + 1]], color=VURGU, width=2))
    for nokta, kod in ((r["o"], r["o_kod"]), (r["d"], r["d_kod"])):
        rota_cizgileri.append(harita.set_marker(nokta[0], nokta[1], text=kod, icon=havalimani_simgesi_al(),
                                                text_color=VURGU, font=(YAZI_TIPI, 10, "bold")))


# ================== UÇAK FOTOĞRAFI (planespotters.net) ==================
def foto_getir(hex_kod):
    sonuc = None
    try:
        c = requests.get(f"https://api.planespotters.net/pub/photos/hex/{hex_kod}", headers=UA, timeout=10)
        if c.status_code == 200:
            fotolar = c.json().get("photos") or []
            if fotolar:
                f0 = fotolar[0]
                src = (f0.get("thumbnail_large") or f0.get("thumbnail") or {}).get("src")
                if src:
                    r = requests.get(src, headers=UA, timeout=15)
                    r.raise_for_status()
                    resim = Image.open(BytesIO(r.content)).convert("RGB")
                    sonuc = (resim, f0.get("photographer") or "", f0.get("link") or "")
    except Exception:
        sonuc = False
    foto_kuyrugu.put((hex_kod, sonuc))


def _foto_yerlestir(f):
    global foto_link
    if not f:
        p_foto.pack_forget()
        p_foto_yazi.pack_forget()
        return
    resim, kim, foto_link = f
    gen = 276
    yuk = max(1, int(resim.height * gen / resim.width))
    ctk_resim = ctk.CTkImage(light_image=resim, dark_image=resim, size=(gen, yuk))
    p_foto.configure(image=ctk_resim, text="")
    p_foto.resim = ctk_resim
    p_foto.pack(padx=12, pady=(8, 0), before=p_rota)
    p_foto_yazi.configure(text=f"📷 {kim or '?'}  ·  planespotters.net")
    p_foto_yazi.pack(anchor="w", padx=16, pady=(2, 0), before=p_rota)


def foto_goster(hex_kod):
    global foto_aktif
    if not hex_kod or hex_kod.startswith("~"):
        foto_aktif = None
        _foto_yerlestir(None)
        return
    if foto_aktif == hex_kod:
        return
    foto_aktif = hex_kod
    if hex_kod in foto_onbellek:
        _foto_yerlestir(foto_onbellek[hex_kod])
        return
    _foto_yerlestir(None)
    if hex_kod not in foto_soruluyor:
        foto_soruluyor.add(hex_kod)
        threading.Thread(target=foto_getir, args=(hex_kod,), daemon=True).start()


def foto_sayfasini_ac(event=None):
    if foto_link:
        webbrowser.open(foto_link)


# ================== METAR (aviationweather.gov) ==================
def metar_getir(icao):
    try:
        c = requests.get("https://aviationweather.gov/api/data/metar",
                         params={"ids": icao, "format": "json"}, headers=UA, timeout=15)
        if c.status_code == 204 or not c.text.strip():
            sonuc = None
        else:
            c.raise_for_status()
            j = c.json()
            sonuc = j[0] if isinstance(j, list) and j else None
    except Exception:
        sonuc = False
    metar_kuyrugu.put((icao, sonuc))


def metar_ozeti(m):
    parca = []
    wdir, wspd, wgst = m.get("wdir"), m.get("wspd"), m.get("wgst")
    if isinstance(wspd, (int, float)):
        if wspd == 0:
            parca.append(t("Rüzgar sakin"))
        else:
            yon = f"{int(wdir):03d}°" if isinstance(wdir, (int, float)) else t("değişken")
            parca.append(f"{t('Rüzgar')} {yon} {wspd:.0f} kt" + (f" ({t('hamle')} {wgst:.0f})" if wgst else ""))
    v = m.get("visib")
    if v is not None:
        if isinstance(v, str) and v.strip().endswith("+"):
            gorus = "10+ km"
        else:
            try:
                km = float(v) * 1.609
                gorus = f"{km:.0f} km" if km >= 5 else f"{km:.1f} km"
            except Exception:
                gorus = str(v)
        parca.append(f"{t('Görüş')} {gorus}")
    if isinstance(m.get("temp"), (int, float)):
        cig = m.get("dewp")
        parca.append(f"{m['temp']:.0f}°C" + (f" / {cig:.0f}°C" if isinstance(cig, (int, float)) else ""))
    if isinstance(m.get("altim"), (int, float)):
        parca.append(f"QNH {m['altim']:.0f}")
    if m.get("fltCat"):
        parca.append(str(m["fltCat"]))
    return "  ·  ".join(parca)


# ================== FİLTRE ==================
def filtreden_gecer(u):
    if u.get("hex") == secili_hex:
        return True
    irtifa = u.get("alt_baro")
    if filtre_yer_gizle and irtifa == "ground":
        return False
    if filtre_min_irtifa and (not isinstance(irtifa, (int, float)) or irtifa < filtre_min_irtifa):
        return False
    if filtre_havayollari:
        cagri = (u.get("flight") or "").strip().upper()
        if not any(cagri.startswith(h) for h in filtre_havayollari):
            return False
    return True


IRTIFA_SECENEKLERI = [(0, "Tüm irtifalar"), (10000, "10.000 ft üstü"), (20000, "20.000 ft üstü"),
                      (30000, "30.000 ft üstü")]


def filtreyi_uygula(event=None):
    global filtre_havayollari, filtre_min_irtifa, filtre_yer_gizle
    metin = havayolu_kutusu.get().upper().replace(" ", ",")
    filtre_havayollari = [x.strip() for x in metin.split(",") if x.strip()]
    secim = irtifa_secimi.get()
    filtre_min_irtifa = next((d for d, ad in IRTIFA_SECENEKLERI if t(ad) == secim), 0)
    filtre_yer_gizle = bool(yer_gizle_degisken.get())
    ayar_kaydet(filtre_havayolu=filtre_havayollari, filtre_irtifa=filtre_min_irtifa,
                filtre_yer=filtre_yer_gizle)
    haritayi_guncelle(list(son_ucaklar.values()))


def filtreyi_temizle():
    havayolu_kutusu.delete(0, "end")
    irtifa_secimi.set(t(IRTIFA_SECENEKLERI[0][1]))
    yer_gizle_degisken.set(False)
    filtreyi_uygula()


# ================== GÜNCELLEME ==================
def surum_sayilari(s):
    return tuple(int(x) for x in re.findall(r"\d+", s or "")[:3]) or (0,)


def guncelleme_denetle(elle=False):
    try:
        if not GITHUB_DEPO:
            raise Exception(t("Güncelleme adresi henüz ayarlanmamış."))
        c = requests.get(f"https://api.github.com/repos/{GITHUB_DEPO}/releases/latest",
                         headers={"Accept": "application/vnd.github+json", **UA}, timeout=15)
        if c.status_code == 404:
            raise Exception(t("Henüz yayınlanmış bir sürüm yok."))
        c.raise_for_status()
        j = c.json()
        exe = next((a for a in j.get("assets") or [] if str(a.get("name", "")).lower().endswith(".exe")), None)
        bilgi = {"surum": j.get("tag_name") or "", "notlar": (j.get("body") or "").strip(),
                 "sayfa": j.get("html_url") or "",
                 "url": exe.get("browser_download_url") if exe else None,
                 "boyut": exe.get("size") if exe else None}
        guncelleme_kuyrugu.put(("sonuc", elle, bilgi))
    except Exception as hata:
        guncelleme_kuyrugu.put(("hata", elle, hata))


def guncellemeyi_kontrol_et():
    guncelleme_durum.configure(text=t("Kontrol ediliyor..."), text_color=SOLUK)
    threading.Thread(target=guncelleme_denetle, args=(True,), daemon=True).start()


def guncelleme_sonucunu_isle(tur, elle, veri):
    global guncelleme_bilgi
    if tur == "hata":
        guncelleme_durum.configure(text=f"{t('Kontrol edilemedi')}: {veri}", text_color="#fb8c00")
        if elle:
            bildir(f"{t('Güncelleme kontrol edilemedi')}: {veri}")
        return
    if surum_sayilari(veri["surum"]) > surum_sayilari(SURUM):
        guncelleme_bilgi = veri
        guncelleme_durum.configure(text=f"{t('Yeni sürüm var')}: {veri['surum']}", text_color="#43a047")
        guncelle_dugme_ust.pack(side="right", padx=6, before=yenile_dugme)
        guncelle_dugme_ayar.pack(fill="x", padx=14, pady=(0, 12))
        guncelleme_penceresini_ac()
    else:
        guncelleme_durum.configure(text=t("En güncel sürümü kullanıyorsun ✓"), text_color="#43a047")
        if elle:
            bildir(t("En güncel sürümü kullanıyorsun."))


def _temiz_ortam():
    """Yeni açılacak programın bu programın geçici dosyalarına bağlanmaması için."""
    ortam = os.environ.copy()
    ortam["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    for k in list(ortam):
        if k.startswith("_PYI") or k.startswith("_MEI"):
            ortam.pop(k, None)
    return ortam


# ---------- Program kapalıyken güncelleme bildirimi (Windows) ----------
BILDIRIM_KIMLIGI = "ArifEser.UcakTakip"
PROTOKOL = "arifeser-ucaktakip"
GOREV_ADI = "ArifEserUcakTakip Guncelleme"


def _gizli_calistir(komut):
    return subprocess.run(komut, capture_output=True, text=True, timeout=60,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def bildirim_kaydi_yap():
    """Windows bildirimlerinde programın adı/simgesi görünsün, bildirime tıklayınca program açılsın."""
    import winreg
    exe = sys.executable
    ikon = os.path.join(KLASOR, "bildirim_ikon.png")
    try:
        if not os.path.exists(ikon):
            Image.open(os.path.join(KAYNAK_KLASOR, "ikon.ico")).save(ikon)
    except Exception:
        ikon = ""
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, rf"Software\Classes\AppUserModelId\{BILDIRIM_KIMLIGI}") as k:
        winreg.SetValueEx(k, "DisplayName", 0, winreg.REG_SZ, "Arif ESER " + t("Uçak Takip Sistemi"))
        if ikon:
            winreg.SetValueEx(k, "IconUri", 0, winreg.REG_SZ, ikon)
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, rf"Software\Classes\{PROTOKOL}") as k:
        winreg.SetValueEx(k, "", 0, winreg.REG_SZ, "URL:Arif ESER Ucak Takip")
        winreg.SetValueEx(k, "URL Protocol", 0, winreg.REG_SZ, "")
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, rf"Software\Classes\{PROTOKOL}\shell\open\command") as k:
        winreg.SetValueEx(k, "", 0, winreg.REG_SZ, f'"{exe}" "%1"')


def windows_bildirimi(baslik, metin, dugme):
    """PowerShell ile Windows bildirimi gösterir (Windows 10/11)."""
    from xml.sax.saxutils import escape
    xml = (f'<toast launch="{PROTOKOL}:guncelle" activationType="protocol"><visual><binding template="ToastGeneric">'
           f'<text>{escape(baslik)}</text><text>{escape(metin)}</text></binding></visual>'
           f'<actions><action content="{escape(dugme)}" arguments="{PROTOKOL}:guncelle" activationType="protocol"/>'
           f'</actions></toast>')
    betik = (
        "[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] | Out-Null\r\n"
        "[Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime] | Out-Null\r\n"
        "$x = New-Object Windows.Data.Xml.Dom.XmlDocument\r\n"
        f"$x.LoadXml('{xml.replace(chr(39), chr(39) * 2)}')\r\n"
        "$b = New-Object Windows.UI.Notifications.ToastNotification $x\r\n"
        f"[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('{BILDIRIM_KIMLIGI}').Show($b)\r\n"
    )
    yol = os.path.join(KLASOR, "bildirim.ps1")
    with open(yol, "w", encoding="utf-8-sig") as f:
        f.write(betik)
    _gizli_calistir(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-WindowStyle", "Hidden", "-File", yol])


def arka_plan_gorevini_ayarla(acik):
    """Zamanlanmış görev: program kapalıyken 3 saatte bir güncelleme var mı diye bakar."""
    if not getattr(sys, "frozen", False) or os.name != "nt":
        return
    try:
        if acik:
            bildirim_kaydi_yap()
            _gizli_calistir(["schtasks", "/Create", "/F", "/TN", GOREV_ADI, "/SC", "HOURLY", "/MO", "3",
                             "/TR", f'"{sys.executable}" --guncelleme-kontrol'])
        else:
            _gizli_calistir(["schtasks", "/Delete", "/F", "/TN", GOREV_ADI])
    except Exception:
        pass


def arka_plan_guncelleme_kontrol():
    """'--guncelleme-kontrol' ile açılınca: pencere açmadan kontrol eder, yeni sürüm varsa bildirim gösterir."""
    if not GITHUB_DEPO or ayarlar.get("arka_plan_bildirim", True) is False:
        return
    try:
        c = requests.get(f"https://api.github.com/repos/{GITHUB_DEPO}/releases/latest",
                         headers={"Accept": "application/vnd.github+json", **UA}, timeout=20)
        if c.status_code != 200:
            return
        yeni = c.json().get("tag_name") or ""
        if surum_sayilari(yeni) <= surum_sayilari(SURUM) or ayarlar.get("bildirilen_surum") == yeni:
            return
        windows_bildirimi(t("Yeni güncelleme var!"), f"{SURUM} → {yeni}  ·  {t('Güncellemek için tıkla.')}",
                          t("Güncelle"))
        ayar_kaydet(bildirilen_surum=yeni)
    except Exception:
        pass


def arka_plan_ayari_degisti():
    acik = bool(arka_plan_degisken.get())
    ayar_kaydet(arka_plan_bildirim=acik)
    threading.Thread(target=arka_plan_gorevini_ayarla, args=(acik,), daemon=True).start()


def guncelleme_penceresini_ac():
    global guncelleme_penceresi
    b = guncelleme_bilgi
    if not b:
        return
    if guncelleme_penceresi is not None and guncelleme_penceresi.winfo_exists():
        guncelleme_penceresi.lift()
        return
    p = yeni_pencere(t("Güncelleme var"), "480x470")
    guncelleme_penceresi = p
    ayar_kaydet(bildirilen_surum=b["surum"])
    p.attributes("-topmost", True)
    ctk.CTkLabel(p, text="⬆", font=F(36, True), text_color=VURGU).pack(pady=(16, 0))
    ctk.CTkLabel(p, text=t("Yeni güncelleme var!"), font=F(20, True), text_color=YAZI).pack()
    ctk.CTkLabel(p, text=f"{SURUM}   →   {b['surum']}", font=F(15, True), text_color=VURGU).pack(pady=(2, 8))
    ctk.CTkLabel(p, text=t("YENİLİKLER"), font=F(9, True), text_color=SOLUK).pack(anchor="w", padx=22)
    notlar = ctk.CTkTextbox(p, height=150, fg_color=KART, font=F(12), wrap="word")
    notlar.insert("1.0", b["notlar"] or t("Bu sürüm için not yazılmamış."))
    notlar.configure(state="disabled")
    notlar.pack(fill="x", padx=20)
    durum = ctk.CTkLabel(p, text="", font=F(11), text_color=SOLUK, wraplength=430)
    durum.pack(pady=(8, 0))
    ilerleme = ctk.CTkProgressBar(p, progress_color=VURGU)
    ilerleme.set(0)
    dugme = ctk.CTkButton(p, text=t("⬇  Şimdi güncelle"), height=42, fg_color=VURGU, hover_color=VURGU_KOYU,
                          text_color="#111", font=F(14, True))
    dugme.configure(command=lambda: guncellemeyi_baslat(dugme, ilerleme, durum))
    dugme.pack(fill="x", padx=20, pady=(8, 4))
    ctk.CTkButton(p, text=t("Sonra"), height=30, fg_color=PANEL, hover_color=KENAR, font=F(12),
                  command=p.destroy).pack(fill="x", padx=20, pady=(0, 14))
    if guncelleme_inis is not None:      # indirme sürüyorsa düğmeyi kilitle
        dugme.configure(state="disabled", text=t("İndiriliyor..."))


def guncellemeyi_baslat(dugme, ilerleme, durum):
    global guncelleme_inis
    b = guncelleme_bilgi
    if not getattr(sys, "frozen", False) or not b.get("url"):
        webbrowser.open(b.get("sayfa") or f"https://github.com/{GITHUB_DEPO}/releases/latest")
        durum.configure(text=t("Program EXE olarak çalışmıyor; yayın sayfası tarayıcıda açıldı."))
        return
    if guncelleme_inis is not None:
        return
    dugme.configure(state="disabled", text=t("İndiriliyor..."))
    ilerleme.pack(fill="x", padx=20, pady=(6, 0), before=dugme)
    kutu = {"oran": 0.0, "sonuc": None}
    guncelleme_inis = kutu

    def indir():
        try:
            klasor = os.path.join(KLASOR, "guncelleme")
            os.makedirs(klasor, exist_ok=True)
            yeni = os.path.join(klasor, "yeni.exe")
            with requests.get(b["url"], stream=True, timeout=60, headers=UA) as c:
                c.raise_for_status()
                toplam = int(c.headers.get("Content-Length") or b.get("boyut") or 0)
                inen = 0
                with open(yeni, "wb") as f:
                    for parca in c.iter_content(256 * 1024):
                        f.write(parca)
                        inen += len(parca)
                        if toplam:
                            kutu["oran"] = inen / toplam
            if toplam and os.path.getsize(yeni) < toplam:
                raise Exception(t("İndirme yarım kaldı."))
            kutu["sonuc"] = yeni
        except Exception as hata:
            kutu["sonuc"] = hata

    threading.Thread(target=indir, daemon=True).start()

    def izle():
        global guncelleme_inis
        canli = durum.winfo_exists()
        if kutu["sonuc"] is None:
            if canli:
                ilerleme.set(kutu["oran"])
                durum.configure(text=f"{t('İndiriliyor')}  %{kutu['oran'] * 100:.0f}")
            pencere.after(200, izle)
            return
        if isinstance(kutu["sonuc"], Exception):
            guncelleme_inis = None
            if canli:
                durum.configure(text=f"{t('İndirilemedi')}: {kutu['sonuc']}", text_color="#fb8c00")
                dugme.configure(state="normal", text=t("⬇  Tekrar dene"))
            bildir(f"{t('Güncelleme indirilemedi')}: {kutu['sonuc']}")
            return
        if canli:
            ilerleme.set(1)
            durum.configure(text=t("Kuruluyor... Program kapanıp yeni sürümle açılacak."))
        pencere.after(800, lambda: exe_degistir(kutu["sonuc"]))

    pencere.after(200, izle)


def exe_degistir(yeni):
    """Program kapanınca yeni EXE'yi eskisinin yerine koyar ve yeniden açar."""
    eski = sys.executable
    betik_yol = os.path.join(KLASOR, "guncelleme", "guncelle.ps1")
    tirnak = lambda x: x.replace("'", "''")
    kimlikler = {os.getpid()}
    if os.path.dirname(os.path.abspath(sys.executable)) != os.path.abspath(getattr(sys, "_MEIPASS", "")):
        kimlikler.add(os.getppid())     # tek dosyalı EXE'de asıl EXE üst süreçtir
    betik = (
        "$ErrorActionPreference = 'SilentlyContinue'\r\n"
        f"Wait-Process -Id {','.join(str(k) for k in kimlikler)} -Timeout 60\r\n"
        "Start-Sleep -Milliseconds 800\r\n"
        "for ($i = 0; $i -lt 40; $i++) {\r\n"
        f"  try {{ Move-Item -LiteralPath '{tirnak(yeni)}' -Destination '{tirnak(eski)}' -Force -ErrorAction Stop; break }}\r\n"
        "  catch { Start-Sleep -Milliseconds 500 }\r\n"
        "}\r\n"
        f"Start-Process -FilePath '{tirnak(eski)}'\r\n"
        "Remove-Item -LiteralPath $PSCommandPath -Force\r\n"
    )
    try:
        with open(betik_yol, "w", encoding="utf-8-sig") as f:
            f.write(betik)
        subprocess.Popen(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-WindowStyle", "Hidden",
                          "-File", betik_yol], env=_temiz_ortam(), close_fds=True,
                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except Exception as hata:
        bildir(f"{t('Güncelleme kurulamadı')}: {hata}")
        return
    pencere.after(300, _kapat)


def _kapat():
    try:
        pencere.destroy()
    finally:
        os._exit(0)


def yeniden_baslat():
    try:
        if getattr(sys, "frozen", False):
            subprocess.Popen([sys.executable], env=_temiz_ortam(), close_fds=True)
        else:
            subprocess.Popen([sys.executable, os.path.abspath(__file__)], close_fds=True)
    except Exception as hata:
        bildir(f"{t('Yeniden başlatılamadı')}: {hata}")
        return
    pencere.after(200, _kapat)


def dil_degisti(secim):
    kod = next((k for k, ad in DILLER.items() if ad == secim), "tr")
    if kod == DIL:
        return
    ayar_kaydet(dil=kod)
    dil_durum.configure(text=CEVIRI.get("Dil değişti, program yeniden açılıyor...", {}).get(kod,
                             "Dil değişti, program yeniden açılıyor..."))
    pencere.after(700, yeniden_baslat)


# ================== HAVALİMANLARI ==================
def havalimanlarini_yukle():
    """İlk açılışta havalimanı listesini indirir, sonra dosyadan okur."""
    try:
        eski = (os.path.exists(HAVALIMANI_DOSYA) and
                time.time() - os.path.getmtime(HAVALIMANI_DOSYA) > HAVALIMANI_TAZELE_GUN * 86400)
        if not os.path.exists(HAVALIMANI_DOSYA) or eski:
            try:
                cevap = requests.get(HAVALIMANI_URL, timeout=90)
                cevap.raise_for_status()
                if b"ident" not in cevap.content[:200]:
                    raise Exception("CSV değil")
                with open(HAVALIMANI_DOSYA + ".yeni", "wb") as f:
                    f.write(cevap.content)
                os.replace(HAVALIMANI_DOSYA + ".yeni", HAVALIMANI_DOSYA)
            except Exception:
                if not os.path.exists(HAVALIMANI_DOSYA):
                    raise        # hiç liste yoksa hatayı göster; varsa eskisiyle devam
        liste = []   # haritada gösterilenler (tarifeli, orta ve büyük)
        tum = []     # aramada bulunabilenler (küçükler dahil)
        with open(HAVALIMANI_DOSYA, encoding="utf-8") as f:
            for s in csv.DictReader(f):
                if s["type"] not in ("large_airport", "medium_airport", "small_airport"):
                    continue
                a = {
                    "kod": s["iata_code"] or s["ident"], "icao": s["ident"], "iata": s["iata_code"],
                    "ad": s["name"], "sehir": s["municipality"], "ulke": s["iso_country"],
                    "tip": s["type"], "lat": float(s["latitude_deg"]), "lon": float(s["longitude_deg"]),
                    "buyuk": s["type"] == "large_airport",
                }
                tum.append(a)
                if s["type"] != "small_airport" and s["scheduled_service"] == "yes":
                    liste.append(a)
        tum_havalimanlari[:] = tum
        havalimani_kuyrugu.put(liste)
    except Exception as hata:
        havalimani_kuyrugu.put(hata)


def havalimanlarini_ciz():
    global son_havalimani_cizim
    son_havalimani_cizim = time.time()
    for isaret in havalimani_isaretleri:
        isaret.delete()
    havalimani_isaretleri.clear()
    if not havalimanlari:
        return
    z = round(harita.zoom)
    if z < 5:
        return
    sinir = gorunen_sinirlar()
    for a in havalimanlari:
        if z < 8 and not a["buyuk"]:
            continue
        if sinir and not (sinir[0] <= a["lat"] <= sinir[2] and sinir[1] <= a["lon"] <= sinir[3]):
            continue
        isaret = harita.set_marker(a["lat"], a["lon"], icon=havalimani_simgesi_al(),
                                   data=a, command=havalimanina_tiklandi)
        havalimani_isaretleri.append(isaret)
        if len(havalimani_isaretleri) >= MAKS_HAVALIMANI:
            break


def havalimanina_tiklandi(isaret):
    global aktif_havalimani
    aktif_havalimani = isaret.data
    havalimani_penceresini_ac()


def havalimani_penceresini_ac():
    global havalimani_penceresi
    if havalimani_penceresi is not None and havalimani_penceresi.winfo_exists():
        havalimani_penceresi.destroy()
    a = aktif_havalimani
    p = yeni_pencere(f"{a['kod']} · {a['ad']}", "820x580")
    havalimani_penceresi = p

    bas = ctk.CTkFrame(p, fg_color=PANEL, corner_radius=0)
    bas.pack(fill="x")
    ctk.CTkLabel(bas, text=a["kod"], font=F(28, True), text_color=VURGU).pack(side="left", padx=18, pady=12)
    yazi = ctk.CTkFrame(bas, fg_color="transparent")
    yazi.pack(side="left")
    ctk.CTkLabel(yazi, text=a["ad"], font=F(15, True), text_color=YAZI).pack(anchor="w")
    ctk.CTkLabel(yazi, text=f"{a['icao']}  ·  {a['sehir']}", font=F(11), text_color=SOLUK).pack(anchor="w")
    ctk.CTkButton(bas, text="📄  " + t("Chartlar"), width=120, height=34, fg_color=VURGU, hover_color=VURGU_KOYU,
                  text_color="#111", font=F(12, True),
                  command=lambda: chart_ac(a["icao"])).pack(side="right", padx=18)

    global metar_ozet_etiket, metar_ham_etiket
    metar_kutu = ctk.CTkFrame(p, fg_color=KART, corner_radius=12)
    metar_kutu.pack(fill="x", padx=17, pady=(12, 0))
    ctk.CTkLabel(metar_kutu, text=t("HAVA DURUMU (METAR)"), font=F(9, True), text_color=SOLUK).pack(
        anchor="w", padx=14, pady=(8, 0))
    metar_ozet_etiket = ctk.CTkLabel(metar_kutu, text=t("Yükleniyor..."), font=F(13, True), text_color=YAZI,
                                     wraplength=760, justify="left")
    metar_ozet_etiket.pack(anchor="w", padx=14)
    metar_ham_etiket = ctk.CTkLabel(metar_kutu, text="", font=("Consolas", 10), text_color=SOLUK,
                                    wraplength=760, justify="left")
    metar_ham_etiket.pack(anchor="w", padx=14, pady=(0, 8))
    threading.Thread(target=metar_getir, args=(a["icao"],), daemon=True).start()

    ctk.CTkLabel(p, text=f"{t('Çevredeki canlı trafik')} ({HAVALIMANI_YARICAP_KM} km, {t('15.000 ft altı')})  ·  "
                         f"{t('Uçağa çift tıkla: haritada seç')}",
                 font=F(11), text_color=SOLUK).pack(anchor="w", padx=18, pady=(10, 0))

    govde = ctk.CTkFrame(p, fg_color="transparent")
    govde.pack(fill="both", expand=True, padx=12, pady=12)
    hv_listeler.clear()
    for anahtar, baslik in (("kalkan", t("🛫 Kalkanlar")), ("inen", t("🛬 İnenler")), ("yerde", t("🅿 Yerde"))):
        kutu = ctk.CTkFrame(govde, fg_color=PANEL, corner_radius=12)
        kutu.pack(side="left", fill="both", expand=True, padx=5)
        ctk.CTkLabel(kutu, text=baslik, font=F(13, True), text_color=YAZI).pack(anchor="w", padx=12, pady=(10, 4))
        lb = koyu_liste(kutu)
        lb.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        lb.bind("<Double-Button-1>", lambda e, k=anahtar: listeden_sec(k))
        hv_listeler[anahtar] = (lb, [])
    havalimani_listesini_guncelle()


def havalimani_listesini_guncelle():
    if havalimani_penceresi is None or not havalimani_penceresi.winfo_exists():
        return
    a = aktif_havalimani
    gruplar = {"kalkan": [], "inen": [], "yerde": []}
    for hex_kod, u in son_ucaklar.items():
        d = mesafe_km(a["lat"], a["lon"], u["lat"], u["lon"])
        if d > HAVALIMANI_YARICAP_KM:
            continue
        irtifa = u.get("alt_baro")
        hiz = u.get("baro_rate") or u.get("geom_rate")
        cagri = (u.get("flight") or "?").strip() or "?"
        if irtifa == "ground":
            gruplar["yerde"].append((d, hex_kod, f" {cagri:<9} {d:4.0f} km"))
        elif isinstance(irtifa, (int, float)) and irtifa < 15000:
            satir = f" {cagri:<9}{irtifa:>6} ft {d:3.0f} km"
            if hiz is not None and hiz > 300:
                gruplar["kalkan"].append((d, hex_kod, satir))
            elif hiz is not None and hiz < -300:
                gruplar["inen"].append((d, hex_kod, satir))
    for anahtar, (lb, hexler) in hv_listeler.items():
        lb.delete(0, "end")
        hexler.clear()
        for d, hex_kod, satir in sorted(gruplar[anahtar]):
            lb.insert("end", satir)
            hexler.append(hex_kod)
        if not hexler:
            lb.insert("end", " —")


def listeden_sec(anahtar):
    lb, hexler = hv_listeler[anahtar]
    secim = lb.curselection()
    if not secim or secim[0] >= len(hexler):
        return
    hex_kod = hexler[secim[0]]
    if hex_kod in son_ucaklar:
        u = son_ucaklar[hex_kod]
        harita.set_position(u["lat"], u["lon"])
        ucagi_sec(hex_kod)


# ================== TAKİP LİSTESİ ==================
def takip_yukle():
    global takip_listesi
    if os.path.exists(TAKIP_DOSYA):
        with open(TAKIP_DOSYA, encoding="utf-8") as f:
            takip_listesi = [s.strip().upper() for s in f.read().split(",") if s.strip()]


def takip_dosyaya_yaz():
    with open(TAKIP_DOSYA, "w", encoding="utf-8") as f:
        f.write(",".join(takip_listesi))


def takip_kaydet():
    global takip_listesi, son_takip
    metin = takip_kutusu.get().replace(" ", ",")
    takip_listesi = [s.strip().upper() for s in metin.split(",") if s.strip()]
    takip_dosyaya_yaz()
    havadaki_takipler.clear()
    takip_durumlari.clear()
    son_takip = 0.0
    takip_satirlarini_ciz()
    bildir(t("Takip listesi kaydedildi, kontrol ediliyor..."))


def secili_takibe_ekle():
    global son_takip
    u = son_ucaklar.get(secili_hex)
    if not u:
        return
    cagri = (u.get("flight") or "").strip().upper()
    if not cagri:
        bildir(t("Bu uçağın çağrı kodu yok, takibe eklenemedi."))
        return
    if cagri not in takip_listesi:
        takip_listesi.append(cagri)
        takip_dosyaya_yaz()
        takip_kutusu.delete(0, "end")
        takip_kutusu.insert(0, ", ".join(takip_listesi))
        son_takip = 0.0
        takip_satirlarini_ciz()
    bildir(f"{cagri} {t('takip listesine eklendi.')}")


def takip_satirlarini_ciz():
    for w in takip_cerceve.winfo_children():
        w.destroy()
    if not takip_listesi:
        ctk.CTkLabel(takip_cerceve, text=t("Liste boş. Çağrı kodlarını yukarıya\nvirgülle yazıp Kaydet'e bas."),
                     font=F(11), text_color=SOLUK, justify="left").pack(anchor="w", pady=6)
        return
    for cagri in takip_listesi:
        d = takip_durumlari.get(cagri)
        if d == "hava":
            yazi, renk = "● " + t("Havada"), "#43a047"
        elif d == "yok":
            yazi, renk = "○ " + t("Havada değil"), SOLUK
        elif d == "hata":
            yazi, renk = "? " + t("Bilinmiyor"), "#fb8c00"
        else:
            yazi, renk = "… " + t("kontrol"), SOLUK
        satir = ctk.CTkFrame(takip_cerceve, fg_color=KART, corner_radius=8)
        satir.pack(fill="x", pady=3)
        ctk.CTkLabel(satir, text=cagri, font=F(13, True), text_color=YAZI).pack(side="left", padx=12, pady=7)
        ctk.CTkLabel(satir, text=yazi, font=F(11), text_color=renk).pack(side="right", padx=12)


def takip_kontrol(liste):
    sonuclar = {}
    for cagri in liste:
        try:
            ac = _kaynaktan_cek(lambda k: k[2].format(c=cagri)) or []
            sonuclar[cagri] = next((u for u in ac if u.get("lat") is not None), None)
        except Exception:
            sonuclar[cagri] = "hata"
        time.sleep(1)
    takip_kuyrugu.put(sonuclar)


def takip_sonuclarini_isle(sonuclar):
    global takip_calisiyor
    takip_calisiyor = False
    for cagri, u in sonuclar.items():
        if isinstance(u, dict):
            takip_durumlari[cagri] = "hava"
            if cagri not in havadaki_takipler:
                havadaki_takipler.add(cagri)
                bildirim_goster(cagri, u)
        elif u is None:
            takip_durumlari[cagri] = "yok"
            havadaki_takipler.discard(cagri)
        else:
            takip_durumlari[cagri] = "hata"
    takip_satirlarini_ciz()


def bildirim_goster(cagri, u):
    pencere.bell()
    b = yeni_pencere(t("Takip bildirimi"), "400x190")
    b.attributes("-topmost", True)
    ctk.CTkLabel(b, text=t("TAKİP BİLDİRİMİ"), font=F(11, True), text_color=SOLUK).pack(pady=(16, 0))
    ctk.CTkLabel(b, text=f"✈  {cagri} {t('havada')}", font=F(20, True), text_color=VURGU).pack(pady=(2, 4))
    ctk.CTkLabel(b, text=f"{u.get('t') or '?'}  ·  {u.get('r') or '?'}  ·  "
                         f"{u.get('alt_baro', '?')} ft", font=F(12), text_color=YAZI).pack()

    def goster():
        global secili_hex
        harita.set_position(u["lat"], u["lon"])
        harita.set_zoom(9)
        secili_hex = u.get("hex")
        b.destroy()

    ctk.CTkButton(b, text=t("Haritada göster"), fg_color=VURGU, hover_color=VURGU_KOYU, text_color="#111",
                  font=F(12, True), command=goster).pack(pady=14)


# ================== MSFS ==================
def _metin(x):
    if isinstance(x, bytes):
        x = x.decode("utf-8", errors="ignore")
    return x.strip("\x00 ").strip() if isinstance(x, str) else ""


def _oku(aq, ad):
    try:
        return aq.get(ad)
    except Exception:
        return None


def msfs_dongusu():
    """Arka planda simülatöre bağlanır ve uçağın bilgilerini okur."""
    global msfs_veri, msfs_durum_yazi
    while True:
        sm = None
        try:
            sm = SimConnect()
            aq = AircraftRequests(sm, _time=500)
            msfs_durum_yazi = t("Bağlı ✓")
            ek = {}
            son_ek = 0.0
            onceki = None
            dikey = None
            while True:
                lat = aq.get("PLANE_LATITUDE")
                lon = aq.get("PLANE_LONGITUDE")
                if lat is None or lon is None:
                    raise Exception("veri yok")
                irtifa = _oku(aq, "PLANE_ALTITUDE")
                yon = _oku(aq, "PLANE_HEADING_DEGREES_TRUE") or 0
                if abs(yon) <= 2 * math.pi + 0.01:
                    yon = math.degrees(yon)
                simdi = time.time()
                if irtifa is not None:
                    if onceki and simdi - onceki[0] > 0.5:
                        dikey = round((irtifa - onceki[1]) / (simdi - onceki[0]) * 60 / 50) * 50
                    onceki = (simdi, irtifa)
                if simdi - son_ek > 5:
                    son_ek = simdi
                    ek = {
                        "model": _metin(_oku(aq, "TITLE")),
                        "atc_id": _metin(_oku(aq, "ATC_ID")),
                        "havayolu": _metin(_oku(aq, "ATC_AIRLINE")),
                        "sefer": _metin(_oku(aq, "ATC_FLIGHT_NUMBER")),
                        "sonraki": _metin(_oku(aq, "GPS_WP_NEXT_ID")),
                    }
                hiz = _oku(aq, "GROUND_VELOCITY")
                ias = _oku(aq, "AIRSPEED_INDICATED")
                v = {"lat": lat, "lon": lon,
                     "alt": int(irtifa) if irtifa is not None else None,
                     "yon": yon % 360,
                     "hiz": int(hiz) if hiz is not None else None,
                     "ias": int(ias) if ias is not None else None,
                     "dikey": dikey,
                     "yerde": bool(_oku(aq, "SIM_ON_GROUND"))}
                v.update(ek)
                with msfs_kilit:
                    msfs_veri = v
                time.sleep(1)
        except Exception:
            with msfs_kilit:
                msfs_veri = None
            msfs_durum_yazi = t("Bağlı değil (simülatör kapalı mı?)")
            try:
                if sm is not None:
                    sm.exit()
            except Exception:
                pass
            time.sleep(10)


def msfs_ciz():
    global msfs_isaret, msfs_iz_cizgisi
    with msfs_kilit:
        v = msfs_veri
    if msfs_isaret is not None:
        msfs_isaret.delete()
        msfs_isaret = None
    yayin_etiket.configure(text=yayin_durum)
    if v is None:
        msfs_baslik.configure(text="—")
        msfs_alt.configure(text=t("Simülatörde bir uçuş başlatınca bilgiler burada görünecek."))
        msfs_durum_etiket.configure(text=msfs_durum_yazi, text_color=SOLUK)
        for etiket in msfs_degerler.values():
            etiket.configure(text="—")
        ust_msfs.configure(text="MSFS ○", text_color=SOLUK)
        return

    msfs_baslik.configure(text=v.get("atc_id") or t("Uçağım"))
    sefer = " ".join(x for x in (v.get("havayolu"), v.get("sefer")) if x)
    alt_satir = "  ·  ".join(x for x in (sefer, v.get("model")) if x)
    msfs_alt.configure(text=alt_satir or t("Uçak bilgisi yok"))
    msfs_durum_etiket.configure(text=t("Bağlı ✓") + "  ·  " + (t("Yerde") if v["yerde"] else t("Havada")),
                                text_color="#43a047")
    ust_msfs.configure(text="MSFS ●", text_color="#43a047")

    msfs_degerler["irtifa"].configure(text=sayi(v["alt"]) + " ft" if v["alt"] is not None else "—")
    msfs_degerler["ias"].configure(text=f"{v['ias']} kt" if v["ias"] is not None else "—")
    msfs_degerler["hiz"].configure(text=f"{v['hiz']} kt" if v["hiz"] is not None else "—")
    msfs_degerler["yon"].configure(text=f"{v['yon']:.0f}°")
    msfs_degerler["dikey"].configure(
        text=f"{v['dikey']:+,} {t('ft/dk')}".replace(",", ".") if v["dikey"] is not None else "—")
    msfs_degerler["sonraki"].configure(text=v.get("sonraki") or "—")

    if not msfs_iz or msfs_iz[-1] != (v["lat"], v["lon"]):
        msfs_iz.append((v["lat"], v["lon"]))
        if len(msfs_iz) > 2000:
            msfs_iz.pop(0)
    if msfs_iz_cizgisi is not None:
        msfs_iz_cizgisi.delete()
        msfs_iz_cizgisi = None
    if len(msfs_iz) >= 2:
        msfs_iz_cizgisi = harita.set_path(msfs_iz, color=MSFS_RENK, width=3)
    msfs_isaret = harita.set_marker(v["lat"], v["lon"], icon=simge_al(MSFS_RENK, v["yon"]),
                                    command=lambda m: sekmeler.set("MSFS"))
    if ucagimi_takip.get():
        harita.set_position(v["lat"], v["lon"])


# ================== TELEFONA YAYIN ==================
def yerel_ip():
    """Bilgisayarın ev ağındaki adresini bulur (192.168.x.x gibi)."""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "?"


class _YayinIstegi(BaseHTTPRequestHandler):
    """Telefon http://BILGISAYAR:8765/msfs adresine sorunca uçağın bilgilerini verir."""

    def do_GET(self):
        if self.path.startswith("/msfs"):
            with msfs_kilit:
                v = dict(msfs_veri) if msfs_veri else None
            govde = json.dumps({"bagli": v is not None, "ucak": v}, ensure_ascii=False).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(govde)))
            self.end_headers()
            self.wfile.write(govde)
        else:
            self.send_response(404)
            self.end_headers()

    def log_message(self, *args):
        pass


def yayin_sunucusu():
    global yayin_durum
    try:
        for deneme in range(15):
            try:
                sunucu = ThreadingHTTPServer(("0.0.0.0", YAYIN_PORT), _YayinIstegi)
                break
            except OSError:
                if deneme == 14:
                    raise
                time.sleep(1)
        yayin_durum = f"📱 {t('Telefon yayını açık')}  ·  {t('adres')}: {yerel_ip()}:{YAYIN_PORT}"
        sunucu.serve_forever()
    except Exception as hata:
        yayin_durum = f"📱 {t('Telefon yayını başlatılamadı')}: {hata}"


def kesif_yayini():
    """Telefonun bilgisayarı kendiliğinden bulması için 2 saniyede bir ağa sinyal gönderir."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    while True:
        mesaj = json.dumps({"app": "arif-eser-ucak-takip", "port": YAYIN_PORT, "ip": yerel_ip()}).encode()
        for hedef in ("255.255.255.255", "<broadcast>"):
            try:
                s.sendto(mesaj, (hedef, KESIF_PORT))
            except Exception:
                pass
        time.sleep(2)


# ================== CHARTLAR (DHMİ AIP + FAA d-TPP) ==================
FAA_SIRA = {"APD": 0, "HOT": 1, "LAH": 2, "DP": 3, "ODP": 4, "STAR": 5, "IAP": 6, "MIN": 7}
TUMU = t("Tümü")
FILTRELER = [TUMU, "ADC", "SID", "STAR", "APP"]
ABD_FILTRE = {"ADC": ["[APD]", "[HOT]", "[LAH]"], "SID": ["[DP]", "[ODP]"],
              "STAR": ["[STAR]"], "APP": ["[IAP]"]}
TR_ARAMA = {"ADC": "ADC", "SID": "SID", "STAR": "STAR", "APP": "APPROACH"}


def airac_dongusu(gun=None):
    referans = datetime.date(2026, 1, 22)
    gun = gun or datetime.date.today()
    n = (gun - referans).days // 28
    baslangic = referans + datetime.timedelta(days=28 * n)
    yil_basi = datetime.date(baslangic.year, 1, 1)
    k = -((referans - yil_basi).days // 28)
    ilk = referans + datetime.timedelta(days=28 * k)
    sira = (baslangic - ilk).days // 28 + 1
    return f"{baslangic.year % 100:02d}{sira:02d}"


def faa_dizini_yukle():
    global faa_dizin, faa_dongu
    dongu = airac_dongusu()
    if faa_dongu == dongu and faa_dizin:
        return
    os.makedirs(CHART_KLASOR, exist_ok=True)
    yol = os.path.join(CHART_KLASOR, f"faa_{dongu}.xml")
    if not os.path.exists(yol):
        url = f"https://aeronav.faa.gov/d-tpp/{dongu}/xml_data/d-tpp_Metafile.xml"
        cevap = requests.get(url, timeout=180, headers=UA)
        cevap.raise_for_status()
        with open(yol, "wb") as f:
            f.write(cevap.content)
    dizin = {}
    for _, el in ET.iterparse(yol):
        if el.tag == "airport_name":
            liste = []
            for r in el.findall("record"):
                pdf = (r.findtext("pdf_name") or "").strip()
                if pdf:
                    liste.append(((r.findtext("chart_code") or "").strip(),
                                  (r.findtext("chart_name") or "").strip(), pdf))
            for anahtar in ((el.get("icao_ident") or "").upper(), (el.get("apt_ident") or "").upper()):
                if anahtar:
                    dizin[anahtar] = liste
            el.clear()
    faa_dizin, faa_dongu = dizin, dongu


def chart_listesi_hazirla(icao):
    if icao.startswith("LT") and len(icao) == 4:
        url = f"https://www.dhmi.gov.tr/AIPDocuments/LT_AD_2_{icao}_en.pdf"
        yol = os.path.join(CHART_KLASOR, "tr", f"{icao}.pdf")
        return [(f"AIP AD 2 {icao} ({t('tüm sayfalar')})", url, yol, True)], "DHMİ AIP Türkiye"
    faa_dizini_yukle()
    liste = faa_dizin.get(icao)
    if not liste and len(icao) == 4 and icao.startswith("K"):
        liste = faa_dizin.get(icao[1:])
    if not liste:
        raise Exception(f"{icao}: {t('Ücretsiz chart kaynağı bulunamadı. Şimdilik Türkiye (LT..) ve ABD havalimanları destekleniyor.')}")
    klasor = os.path.join(CHART_KLASOR, "faa", faa_dongu)
    sirali = sorted(liste, key=lambda x: (FAA_SIRA.get(x[0], 9), x[1]))
    girdiler = [(f"[{kod}] {ad}", f"https://aeronav.faa.gov/d-tpp/{faa_dongu}/{pdf}",
                 os.path.join(klasor, pdf), False) for kod, ad, pdf in sirali]
    return girdiler, f"FAA d-TPP · AIRAC {faa_dongu}"


def pdf_indir(url, yol, tazele, zorla=False):
    eski = tazele and os.path.exists(yol) and (time.time() - os.path.getmtime(yol) > 28 * 86400)
    if os.path.exists(yol) and not eski and not zorla:
        return yol
    try:
        os.makedirs(os.path.dirname(yol), exist_ok=True)
        cevap = requests.get(url, timeout=120, headers=UA)
        if cevap.status_code == 404:
            raise Exception(t("Dosya bulunamadı (404)."))
        cevap.raise_for_status()
        if not cevap.content.startswith(b"%PDF"):
            raise Exception(t("Gelen dosya PDF değil."))
        with open(yol, "wb") as f:
            f.write(cevap.content)
        return yol
    except Exception:
        if os.path.exists(yol):
            return yol
        raise


def chart_ac(icao):
    icao = (icao or "").strip().upper()
    if len(icao) < 3:
        bildir(t("Chart için havalimanı kodunu yaz (örn. LTAC, KJFK)."))
        return
    ChartPenceresi(icao)


class ChartPenceresi:
    def __init__(self, icao):
        self.icao = icao
        self.girdiler = []
        self.gorunen = []
        self.kaynak = ""
        self.secili = -1
        self.belge = None
        self.fitz = None
        self.sayfa = 0
        self.olcek = 1.5
        self.resim = None
        self._is_no = 0

        self.p = yeni_pencere(f"{icao} · {t('Chartlar')}", "1340x900")

        # ---- Sol kenar çubuğu ----
        sol = ctk.CTkFrame(self.p, width=350, corner_radius=0, fg_color=PANEL)
        sol.pack(side="left", fill="y")
        sol.pack_propagate(False)
        ctk.CTkLabel(sol, text=icao, font=F(30, True), text_color=VURGU).pack(anchor="w", padx=18, pady=(18, 0))
        self.kaynak_yazi = ctk.CTkLabel(sol, text=t("Chart listesi hazırlanıyor..."), font=F(11), text_color=SOLUK)
        self.kaynak_yazi.pack(anchor="w", padx=18)
        self.filtre = ctk.CTkSegmentedButton(sol, values=FILTRELER, command=self.filtre_degisti,
                                             selected_color=VURGU_KOYU, selected_hover_color=VURGU,
                                             font=F(12, True))
        self.filtre.set(TUMU)
        self.filtre.pack(fill="x", padx=14, pady=(16, 8))
        self.arama = ctk.CTkEntry(sol, placeholder_text=t("Ara (RWY, ILS, RNAV...)"), height=34,
                                  fg_color=KART, border_color=KENAR)
        self.arama.pack(fill="x", padx=14)
        self.arama.bind("<Return>", self.bul)
        liste_kutu = tk.Frame(sol, bg=PANEL)
        liste_kutu.pack(fill="both", expand=True, padx=14, pady=14)
        self.liste = koyu_liste(liste_kutu, exportselection=False)
        lsb = ctk.CTkScrollbar(liste_kutu, command=self.liste.yview)
        self.liste.configure(yscrollcommand=lsb.set)
        lsb.pack(side="right", fill="y")
        self.liste.pack(side="left", fill="both", expand=True)
        self.liste.bind("<<ListboxSelect>>", lambda e: self._listeden())

        # ---- Sağ: araç çubuğu + chart ----
        sag = ctk.CTkFrame(self.p, corner_radius=0, fg_color=ARKA)
        sag.pack(side="left", fill="both", expand=True)
        arac = ctk.CTkFrame(sag, height=52, corner_radius=0, fg_color=PANEL)
        arac.pack(fill="x")

        def dugme(metin, komut, gen=40):
            return ctk.CTkButton(arac, text=metin, width=gen, height=32, fg_color=KART, hover_color=KENAR,
                                 font=F(13, True), command=komut)

        dugme("◀", lambda: self.git(self.sayfa - 1)).pack(side="left", padx=(12, 4), pady=10)
        self.sayfa_yazi = ctk.CTkLabel(arac, text="—", width=110, font=F(12), text_color=YAZI)
        self.sayfa_yazi.pack(side="left")
        dugme("▶", lambda: self.git(self.sayfa + 1)).pack(side="left", padx=4)
        dugme("−", lambda: self.yakinlastir(1 / 1.25)).pack(side="left", padx=(24, 4))
        self.olcek_yazi = ctk.CTkLabel(arac, text="150%", width=60, font=F(12), text_color=YAZI)
        self.olcek_yazi.pack(side="left")
        dugme("+", lambda: self.yakinlastir(1.25)).pack(side="left", padx=4)
        dugme(t("Yeniden indir"), self.yeniden_indir, 120).pack(side="right", padx=12)

        tuval_kutu = tk.Frame(sag, bg="#2b3038")
        tuval_kutu.pack(fill="both", expand=True)
        self.tuval = tk.Canvas(tuval_kutu, bg="#2b3038", highlightthickness=0)
        dikey = ctk.CTkScrollbar(tuval_kutu, orientation="vertical", command=self.tuval.yview)
        yatay = ctk.CTkScrollbar(tuval_kutu, orientation="horizontal", command=self.tuval.xview)
        self.tuval.configure(yscrollcommand=dikey.set, xscrollcommand=yatay.set)
        yatay.pack(side="bottom", fill="x")
        dikey.pack(side="right", fill="y")
        self.tuval.pack(fill="both", expand=True)
        self.tuval.bind("<MouseWheel>", lambda e: self.tuval.yview_scroll(int(-e.delta / 120), "units"))
        self.tuval.bind("<ButtonPress-1>", lambda e: self.tuval.scan_mark(e.x, e.y))
        self.tuval.bind("<B1-Motion>", lambda e: self.tuval.scan_dragto(e.x, e.y, gain=1))

        self.durum = ctk.CTkLabel(sag, text="", anchor="w", font=F(11), text_color=SOLUK)
        self.durum.pack(fill="x", padx=12, pady=4)
        self._calistir(lambda: chart_listesi_hazirla(icao), self._liste_geldi)

    def _calistir(self, is_fn, bitince):
        self._is_no += 1
        no = self._is_no
        kutu = {}

        def is_():
            try:
                kutu["s"] = is_fn()
            except Exception as hata:
                kutu["s"] = hata
        threading.Thread(target=is_, daemon=True).start()

        def bekle():
            if not self.p.winfo_exists() or no != self._is_no:
                return
            if "s" not in kutu:
                self.p.after(200, bekle)
                return
            if isinstance(kutu["s"], Exception):
                self.durum.configure(text=f"{t('Hata')}: {kutu['s']}")
                self.kaynak_yazi.configure(text=t("Chart bulunamadı"))
                return
            bitince(kutu["s"])
        self.p.after(200, bekle)

    def _liste_geldi(self, sonuc):
        self.girdiler, self.kaynak = sonuc
        self.kaynak_yazi.configure(text=f"{self.kaynak}  ·  {len(self.girdiler)} chart")
        self.listeyi_doldur()
        self.sec(0)

    def listeyi_doldur(self):
        filtre = self.filtre.get()
        metin = self.arama.get().strip().upper()
        self.gorunen = []
        for i, g in enumerate(self.girdiler):
            ad = g[0].upper()
            if len(self.girdiler) > 1 and filtre != TUMU and not any(e in ad for e in ABD_FILTRE[filtre]):
                continue
            if len(self.girdiler) > 1 and metin and metin not in ad:
                continue
            self.gorunen.append(i)
        self.liste.delete(0, "end")
        for i in self.gorunen:
            self.liste.insert("end", " " + self.girdiler[i][0])
        self._isaretle()

    def _isaretle(self):
        self.liste.selection_clear(0, "end")
        if self.secili in self.gorunen:
            satir = self.gorunen.index(self.secili)
            self.liste.selection_set(satir)
            self.liste.see(satir)

    def sec(self, i, zorla=False):
        if not self.girdiler:
            return
        self.secili = i
        self._isaretle()
        ad, url, yol, tazele = self.girdiler[i]
        self.durum.configure(text=f"{t('İndiriliyor')}: {ad}")
        self._calistir(lambda: pdf_indir(url, yol, tazele, zorla), self._pdf_geldi)

    def _listeden(self):
        secim = self.liste.curselection()
        if secim:
            i = self.gorunen[secim[0]]
            if i != self.secili:
                self.sec(i)

    def yeniden_indir(self):
        if self.secili >= 0:
            self.sec(self.secili, zorla=True)

    def filtre_degisti(self, deger):
        if len(self.girdiler) > 1:
            self.listeyi_doldur()
            if self.gorunen:
                self.sec(self.gorunen[0])
            else:
                self.durum.configure(text=f"{t('Bu havalimanında bu türde chart yok')}: {deger}")
        elif self.belge:
            if deger == TUMU:
                self.git(0)
            else:
                self.sayfada_bul(TR_ARAMA[deger])

    def bul(self, event=None):
        if len(self.girdiler) > 1:
            self.listeyi_doldur()
            if self.gorunen:
                self.sec(self.gorunen[0])
            else:
                self.durum.configure(text=t("Aramaya uyan chart yok."))
        else:
            self.sayfada_bul(self.arama.get().strip())

    def sayfada_bul(self, aranan):
        if not self.belge or not aranan:
            return
        n = len(self.belge)
        for i in range(1, n + 1):
            j = (self.sayfa + i) % n
            if aranan.lower() in self.belge[j].get_text().lower():
                self.git(j)
                self.durum.configure(text=f"'{aranan.upper()}' → {t('sayfa')} {j + 1}. {t('Tekrar basarsan sonrakine geçer.')}")
                return
        self.durum.configure(text=f"'{aranan.upper()}': {t('bu dosyada bulunamadı.')}")

    def _pdf_geldi(self, yol):
        try:
            import fitz
        except ImportError:
            self.durum.configure(text=t("PDF gösterici kurulu değil. Komut İstemi'ne yaz: pip install pymupdf"))
            return
        self.fitz = fitz
        with open(yol, "rb") as f:
            self.belge = fitz.open(stream=f.read(), filetype="pdf")
        self.git(0)
        self.durum.configure(text=f"{self.girdiler[self.secili][0]}  ·  {len(self.belge)} {t('sayfa')}  ·  {self.kaynak}")

    def git(self, n):
        if not self.belge:
            return
        n = max(0, min(n, len(self.belge) - 1))
        self.sayfa = n
        pix = self.belge[n].get_pixmap(matrix=self.fitz.Matrix(self.olcek, self.olcek))
        resim = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
        self.resim = ImageTk.PhotoImage(resim)
        self.tuval.delete("all")
        self.tuval.create_image(0, 0, anchor="nw", image=self.resim)
        self.tuval.configure(scrollregion=(0, 0, pix.width, pix.height))
        self.tuval.yview_moveto(0)
        self.tuval.xview_moveto(0)
        self.sayfa_yazi.configure(text=f"{t('Sayfa')} {n + 1} / {len(self.belge)}")

    def yakinlastir(self, kat):
        self.olcek = max(0.5, min(5.0, self.olcek * kat))
        self.olcek_yazi.configure(text=f"{self.olcek * 100:.0f}%")
        self.git(self.sayfa)


# ================== HAVALİMANI ARAMA ==================
_hv_arama_gecikme = None
TR_HARF = str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU")
HV_ONCELIK = {"large_airport": 0, "medium_airport": 1, "small_airport": 2}


def _sade(x):
    return (x or "").translate(TR_HARF).lower()


def havalimani_ara(metin):
    q = _sade(metin.strip())
    if len(q) < 2:
        return []
    tam, bas, icinde = [], [], []
    for a in tum_havalimanlari:
        icao = a["icao"].lower()
        iata = (a["iata"] or "").lower()
        if q == icao or q == iata:
            tam.append(a)
        elif icao.startswith(q):
            bas.append(a)
        elif q in _sade(a["ad"]) or q in _sade(a["sehir"]):
            icinde.append(a)
    sira = lambda a: HV_ONCELIK.get(a["tip"], 3)
    return (sorted(tam, key=sira) + sorted(bas, key=sira) + sorted(icinde, key=sira))[:30]


def havalimani_arama_yap(event=None):
    global _hv_arama_gecikme
    if _hv_arama_gecikme:
        pencere.after_cancel(_hv_arama_gecikme)
    _hv_arama_gecikme = pencere.after(300, havalimani_sonuclarini_goster)


def havalimani_sonuclarini_goster():
    global _hv_arama_gecikme
    _hv_arama_gecikme = None
    for w in hv_sonuc_cerceve.winfo_children():
        w.destroy()
    metin = hv_arama_kutusu.get().strip()
    if not tum_havalimanlari:
        ctk.CTkLabel(hv_sonuc_cerceve, text=t("Havalimanı listesi yükleniyor..."),
                     font=F(11), text_color=SOLUK).pack(anchor="w", pady=6)
        return
    if len(metin) < 2:
        ctk.CTkLabel(hv_sonuc_cerceve, text=t("En az 2 harf yaz."), font=F(11), text_color=SOLUK).pack(anchor="w", pady=6)
        return
    sonuclar = havalimani_ara(metin)
    if not sonuclar:
        ctk.CTkLabel(hv_sonuc_cerceve, text=t("Sonuç bulunamadı."), font=F(11), text_color=SOLUK).pack(anchor="w", pady=6)
        return
    for a in sonuclar:
        kod = a["icao"] + (f"  /  {a['iata']}" if a["iata"] else "")
        alt = a["ad"] + (f"  ·  {a['sehir']}" if a["sehir"] else "") + f"  ·  {a['ulke']}"
        satir = ctk.CTkFrame(hv_sonuc_cerceve, fg_color=KART, corner_radius=8)
        satir.pack(fill="x", pady=3)
        l1 = ctk.CTkLabel(satir, text=kod, font=F(13, True), text_color=VURGU)
        l1.pack(anchor="w", padx=12, pady=(6, 0))
        l2 = ctk.CTkLabel(satir, text=alt, font=F(11), text_color=YAZI, wraplength=250, justify="left")
        l2.pack(anchor="w", padx=12, pady=(0, 6))
        for w in (satir, l1, l2):
            w.bind("<Button-1>", lambda e, a=a: havalimanina_git(a))


def ilk_sonuca_git(event=None):
    sonuclar = havalimani_ara(hv_arama_kutusu.get())
    if sonuclar:
        havalimanina_git(sonuclar[0])


def havalimanina_git(a):
    global aktif_havalimani
    harita.set_position(a["lat"], a["lon"])
    harita.set_zoom(11)
    aktif_havalimani = a
    havalimani_penceresini_ac()


# ================== ANA DÖNGÜ ==================
def dongu():
    global son_gorunum, degisim_zamani, bekleyen_yukleme, havalimani_bekleyen
    global takip_calisiyor, son_takip
    simdi = time.time()
    enlem, boylam = harita.get_position()
    gorunum = (round(enlem, 2), round(boylam, 2), round(harita.zoom))
    if gorunum != son_gorunum:
        son_gorunum = gorunum
        degisim_zamani = simdi
        bekleyen_yukleme = True
        havalimani_bekleyen = True

    dunya = dunya_gorunumu_mu()
    aralik = DUNYA_ARALIK if dunya else BOLGE_ARALIK
    gerek = (bekleyen_yukleme and simdi - degisim_zamani >= 1.0) or (simdi - son_istek >= aralik)
    if gerek and not veri_cekiliyor:
        if not (dunya and simdi - son_opensky < OPENSKY_MIN_ARALIK):
            bekleyen_yukleme = False
            yenile()

    if havalimani_bekleyen and (simdi - degisim_zamani >= 1.0 or simdi - son_havalimani_cizim >= 20):
        havalimani_bekleyen = False
        havalimanlarini_ciz()

    if takip_listesi and not takip_calisiyor and simdi - son_takip >= TAKIP_ARALIK:
        takip_calisiyor = True
        son_takip = simdi
        threading.Thread(target=takip_kontrol, args=(list(takip_listesi),), daemon=True).start()

    msfs_ciz()
    pencere.after(1000, dongu)


def kuyrugu_kontrol_et():
    global veri_cekiliyor, son_kaynak_dunya, havalimanlari, havalimani_bekleyen
    try:
        dunya, sonuc = veri_kuyrugu.get_nowait()
        veri_cekiliyor = False
        if isinstance(sonuc, Exception):
            durum_etiket.configure(text=f"{t('Veri alınamadı')}: {sonuc}")
        else:
            son_kaynak_dunya = dunya
            haritayi_guncelle(sonuc)
    except queue.Empty:
        pass
    try:
        sonuc = havalimani_kuyrugu.get_nowait()
        if isinstance(sonuc, Exception):
            bildir(f"{t('Havalimanı listesi yüklenemedi')}: {sonuc}")
        else:
            havalimanlari = sonuc
            havalimani_bekleyen = True
    except queue.Empty:
        pass
    try:
        takip_sonuclarini_isle(takip_kuyrugu.get_nowait())
    except queue.Empty:
        pass
    try:
        while True:
            cagri, yazi = rota_kuyrugu.get_nowait()
            rota_soruluyor.discard(cagri)
            if yazi is not False:
                rota_onbellek[cagri] = yazi
            u = son_ucaklar.get(secili_hex)
            if u and (u.get("flight") or "").strip().upper() == cagri:
                if yazi is False:
                    p_rota.configure(text=t("Rota alınamadı (bağlantı), tekrar denenecek"))
                else:
                    p_rota.configure(text=yazi["yazi"] if yazi else t("Rota bilinmiyor"))
                    rotayi_ciz()
    except queue.Empty:
        pass
    try:
        while True:
            hex_kod, f = foto_kuyrugu.get_nowait()
            foto_soruluyor.discard(hex_kod)
            if f is not False:
                foto_onbellek[hex_kod] = f
            if hex_kod == foto_aktif and f:
                _foto_yerlestir(f)
    except queue.Empty:
        pass
    try:
        while True:
            icao, m = metar_kuyrugu.get_nowait()
            if (havalimani_penceresi is not None and havalimani_penceresi.winfo_exists()
                    and aktif_havalimani and aktif_havalimani["icao"] == icao):
                if m is False:
                    metar_ozet_etiket.configure(text=t("Hava durumu alınamadı (bağlantı)."))
                elif not m:
                    metar_ozet_etiket.configure(text=t("Bu havalimanı METAR yayınlamıyor."))
                else:
                    metar_ozet_etiket.configure(text=metar_ozeti(m) or "—")
                    metar_ham_etiket.configure(text=m.get("rawOb") or "")
    except queue.Empty:
        pass
    try:
        while True:
            guncelleme_sonucunu_isle(*guncelleme_kuyrugu.get_nowait())
    except queue.Empty:
        pass
    pencere.after(300, kuyrugu_kontrol_et)


# ================== HARİTA ==================
def haritayi_guncelle(ucaklar):
    global son_toplam
    for isaret in isaretler:
        isaret.delete()
    isaretler.clear()
    son_ucaklar.clear()

    gecerli = [u for u in ucaklar
               if u.get("lat") is not None and u.get("lon") is not None and u.get("hex")]
    son_toplam = len(gecerli)
    gecerli.sort(key=lambda u: u["hex"] != secili_hex)
    gizlenen = 0
    for ucak in gecerli[:MAKS_CIZIM]:
        hex_kod = ucak["hex"]
        lat, lon = ucak["lat"], ucak["lon"]
        son_ucaklar[hex_kod] = ucak
        iz = izler.setdefault(hex_kod, [])
        if not iz or iz[-1] != (lat, lon):
            iz.append((lat, lon))
            if len(iz) > MAKS_IZ_NOKTASI:
                iz.pop(0)
        if not filtreden_gecer(ucak):
            gizlenen += 1
            continue
        yon = ucak.get("track") or ucak.get("true_heading") or 0
        renk = SECILI_RENK if hex_kod == secili_hex else irtifa_rengi(ucak.get("alt_baro"))
        isaret = harita.set_marker(lat, lon, icon=simge_al(renk, yon),
                                   data=hex_kod, command=ucaga_tiklandi)
        isaretler.append(isaret)

    if secili_hex in son_ucaklar:
        panel_goster(son_ucaklar[secili_hex])
        izi_ciz()
        rotayi_ciz()
    else:
        rotayi_temizle()
    havalimani_listesini_guncelle()

    kaynak = t("OpenSky · dünya görünümü") if son_kaynak_dunya else t("adsb.lol · bölge görünümü").replace("adsb.lol", son_bolge_adi)
    sayi_yazi = f"{len(son_ucaklar)} {t('uçak')}"
    if son_toplam > len(son_ucaklar):
        sayi_yazi += f" / {son_toplam} ({t('hepsi için yakınlaştır')})"
    if gizlenen:
        sayi_yazi += f"  ·  {t('filtre')}: {gizlenen} {t('gizli')}"
    durum_etiket.configure(text=f"{sayi_yazi}   ·   {kaynak}")
    istatistik.configure(text=f"{t('Ekranda')} {sayi_yazi}\n{t('Kaynak')}: {kaynak}")
    filtre_ozet.configure(text=f"{gizlenen} {t('uçak gizlendi')}" if gizlenen else "")


def izi_ciz():
    global iz_cizgisi
    if iz_cizgisi is not None:
        iz_cizgisi.delete()
        iz_cizgisi = None
    iz = izler.get(secili_hex, [])
    if len(iz) >= 2:
        iz_cizgisi = harita.set_path(iz, color=SECILI_RENK, width=3)


def panel_goster(u):
    bos_kart.pack_forget()
    ucus_kart.pack(fill="x", padx=12, pady=(12, 6))
    cagri = (u.get("flight") or "").strip() or t("Çağrı kodu yok")
    p_cagri.configure(text=cagri)
    if u.get("ulke"):
        p_alt.configure(text=f"{u['ulke']}  ·  {t('OpenSky verisi')}")
    else:
        p_alt.configure(text=f"{u.get('t') or '?'}  ·  {u.get('r') or '?'}")
    rota_goster((u.get("flight") or "").strip().upper())
    foto_goster(u.get("hex"))
    irtifa = u.get("alt_baro")
    if irtifa == "ground":
        irt = t("Yerde")
    elif isinstance(irtifa, (int, float)):
        irt = f"{sayi(irtifa)} ft"
    else:
        irt = "—"
    hiz = u.get("gs")
    yon = u.get("track")
    dikey = u.get("baro_rate") or u.get("geom_rate")
    degerler["irtifa"].configure(text=irt)
    degerler["hiz"].configure(text=f"{hiz:.0f} kt" if isinstance(hiz, (int, float)) else "—")
    degerler["yon"].configure(text=f"{yon:.0f}°" if isinstance(yon, (int, float)) else "—")
    degerler["dikey"].configure(text=f"{dikey:+,} {t('ft/dk')}".replace(",", ".") if isinstance(dikey, (int, float)) else "—")
    degerler["squawk"].configure(text=u.get("squawk") or "—")
    degerler["hex"].configure(text=(u.get("hex") or "—").upper())


def panel_temizle():
    global foto_aktif
    foto_aktif = None
    rotayi_temizle()
    ucus_kart.pack_forget()
    bos_kart.pack(fill="x", padx=12, pady=(12, 6))


def ucagi_sec(hex_kod):
    global secili_hex
    secili_hex = hex_kod
    sekmeler.set(t("Uçuş"))
    haritayi_guncelle(list(son_ucaklar.values()))


def ucaga_tiklandi(isaret):
    ucagi_sec(isaret.data)


def secimi_kaldir():
    global secili_hex, iz_cizgisi
    secili_hex = None
    if iz_cizgisi is not None:
        iz_cizgisi.delete()
        iz_cizgisi = None
    panel_temizle()
    haritayi_guncelle(list(son_ucaklar.values()))


def ara(event=None):
    aranan = arama_kutusu.get().strip().upper().replace(" ", "")
    if not aranan:
        return
    for hex_kod, u in son_ucaklar.items():
        cagri = (u.get("flight") or "").strip().upper()
        tescil = (u.get("r") or "").upper().replace("-", "")
        if aranan in (cagri, hex_kod.upper()) or aranan.replace("-", "") == tescil:
            harita.set_position(u["lat"], u["lon"])
            harita.set_zoom(9)
            ucagi_sec(hex_kod)
            bildir(f"{aranan} {t('bulundu.')}")
            return
    bildir(f"'{aranan}' {t('ekranda bulunamadı. Takip listesine eklersen nerede olursa bulunur.')}")


def harita_modu_degisti(deger):
    url, maks_zoom = HARITA_MODLARI[deger]
    harita.set_tile_server(url, max_zoom=maks_zoom)


# ================== PENCERE ==================
if "--guncelleme-kontrol" in sys.argv:      # zamanlanmış görev: pencere açmadan kontrol et ve çık
    arka_plan_guncelleme_kontrol()
    sys.exit(0)

pencere = ctk.CTk()
pencere.title(f"Arif ESER {t('Uçak Takip Sistemi')}  ·  {SURUM}")
pencere.geometry("1500x920")
pencere.minsize(1100, 650)
# İlk açılışta pencereli tam ekran (görev çubuğu görünür kalır)
def _tam_ekran():
    try:
        pencere.state("zoomed")          # Windows
    except Exception:
        try:
            pencere.attributes("-zoomed", True)   # Linux
        except Exception:
            pass
pencere.after(0, _tam_ekran)
pencere.configure(fg_color=ARKA)
_ikon = os.path.join(KAYNAK_KLASOR, "ikon.ico")
if os.path.exists(_ikon):
    pencere.after(300, lambda: pencere.iconbitmap(_ikon))

# ---- Üst çubuk ----
ust = ctk.CTkFrame(pencere, height=60, corner_radius=0, fg_color=PANEL)
ust.pack(fill="x")
ust.pack_propagate(False)
ctk.CTkLabel(ust, text="✈", font=F(26, True), text_color=VURGU).pack(side="left", padx=(18, 6))
ctk.CTkLabel(ust, text="ARİF ESER", font=F(17, True), text_color=YAZI).pack(side="left")
ctk.CTkLabel(ust, text="  " + t("Uçak Takip Sistemi"), font=F(13), text_color=SOLUK).pack(side="left")

arama_kutusu = ctk.CTkEntry(ust, width=300, height=36, placeholder_text="🔍  " + t("Uçuş veya tescil ara"),
                            fg_color=KART, border_color=KENAR, font=F(12))
arama_kutusu.pack(side="left", padx=(30, 6))
arama_kutusu.bind("<Return>", ara)

chart_kutusu = ctk.CTkEntry(ust, width=130, height=36, placeholder_text=t("Chart (ICAO)"),
                            fg_color=KART, border_color=KENAR, font=F(12))
chart_kutusu.pack(side="left", padx=(16, 6))
chart_kutusu.bind("<Return>", lambda e: chart_ac(chart_kutusu.get()))
ctk.CTkButton(ust, text="📄  " + t("Chart Aç"), width=110, height=36, fg_color=VURGU, hover_color=VURGU_KOYU,
              text_color="#111", font=F(12, True),
              command=lambda: chart_ac(chart_kutusu.get())).pack(side="left")

ust_msfs = ctk.CTkLabel(ust, text="MSFS ○", font=F(12, True), text_color=SOLUK)
ust_msfs.pack(side="right", padx=(10, 18))
yenile_dugme = ctk.CTkButton(ust, text="⟳", width=40, height=36, fg_color=KART, hover_color=KENAR,
                             font=F(16, True), command=buton_yenile)
yenile_dugme.pack(side="right", padx=6)
guncelle_dugme_ust = ctk.CTkButton(ust, text=t("⬆  Güncelleme var"), height=36, fg_color="#2e7d32",
                                   hover_color="#388e3c", font=F(12, True),
                                   command=lambda: guncelleme_penceresini_ac())
mod_secimi = ctk.CTkSegmentedButton(ust, values=[t(k) for k in HARITA_MODLARI],
                                    command=lambda d: harita_modu_degisti(next(k for k in HARITA_MODLARI if t(k) == d)),
                                    selected_color=VURGU_KOYU, selected_hover_color=VURGU, font=F(12, True),
                                    height=36)
mod_secimi.set(t("Uydu"))
mod_secimi.pack(side="right", padx=6)

# ---- Alt durum çubuğu ----
alt = ctk.CTkFrame(pencere, height=30, corner_radius=0, fg_color=PANEL)
alt.pack(side="bottom", fill="x")
alt.pack_propagate(False)
ileti_etiket = ctk.CTkLabel(alt, text=f"{t('Hazır.')}  ·  {SURUM}", font=F(11), text_color=SOLUK, anchor="w")
ileti_etiket.pack(side="left", padx=14)
durum_etiket = ctk.CTkLabel(alt, text=t("Veri çekiliyor..."), font=F(11), text_color=SOLUK, anchor="e")
durum_etiket.pack(side="right", padx=14)

# ---- Gövde: sol panel + harita ----
govde = ctk.CTkFrame(pencere, corner_radius=0, fg_color=ARKA)
govde.pack(fill="both", expand=True)

sol_panel = ctk.CTkFrame(govde, width=360, corner_radius=0, fg_color=PANEL)
sol_panel.pack(side="left", fill="y")
sol_panel.pack_propagate(False)

sekmeler = ctk.CTkTabview(sol_panel, fg_color=PANEL, segmented_button_fg_color=KART,
                          segmented_button_selected_color=VURGU_KOYU,
                          segmented_button_selected_hover_color=VURGU,
                          segmented_button_unselected_color=KART)
sekmeler.pack(fill="both", expand=True, padx=8, pady=(4, 8))
s_ucus = sekmeler.add(t("Uçuş"))
s_takip = sekmeler.add(t("Takip"))
s_msfs = sekmeler.add("MSFS")
s_hav = sekmeler.add(t("Havalimanı"))
s_ayar = sekmeler.add(t("Ayarlar"))

# Sekmelerin içi alta taşarsa kaydırılabilsin
ucus_kaydir = ctk.CTkScrollableFrame(s_ucus, fg_color="transparent")
ucus_kaydir.pack(fill="both", expand=True)
msfs_kaydir = ctk.CTkScrollableFrame(s_msfs, fg_color="transparent")
msfs_kaydir.pack(fill="both", expand=True)

# Uçuş sekmesi
kart_alani = ctk.CTkFrame(ucus_kaydir, fg_color="transparent")
kart_alani.pack(fill="x")

bos_kart = ctk.CTkFrame(kart_alani, fg_color=KART, corner_radius=12)
ctk.CTkLabel(bos_kart, text="✈", font=F(34, True), text_color=KENAR).pack(pady=(18, 0))
ctk.CTkLabel(bos_kart, text=t("Haritadan bir uçak seç"), font=F(14, True), text_color=YAZI).pack()
ctk.CTkLabel(bos_kart, text=t("Uçuş bilgileri burada görünecek."), font=F(11), text_color=SOLUK).pack(pady=(0, 18))
bos_kart.pack(fill="x", padx=12, pady=(12, 6))

ucus_kart = ctk.CTkFrame(kart_alani, fg_color=KART, corner_radius=12)
p_cagri = ctk.CTkLabel(ucus_kart, text="", font=F(26, True), text_color=VURGU)
p_cagri.pack(anchor="w", padx=16, pady=(14, 0))
p_alt = ctk.CTkLabel(ucus_kart, text="", font=F(12), text_color=SOLUK)
p_alt.pack(anchor="w", padx=16)
p_foto = ctk.CTkLabel(ucus_kart, text="", cursor="hand2")
p_foto.bind("<Button-1>", foto_sayfasini_ac)
p_foto_yazi = ctk.CTkLabel(ucus_kart, text="", font=F(10), text_color=SOLUK, cursor="hand2")
p_foto_yazi.bind("<Button-1>", foto_sayfasini_ac)
p_rota = ctk.CTkLabel(ucus_kart, text="", font=F(12, True), text_color=YAZI, wraplength=270, justify="left")
p_rota.pack(anchor="w", padx=16, pady=(2, 10))
izgara = ctk.CTkFrame(ucus_kart, fg_color="transparent")
izgara.pack(fill="x", padx=10, pady=(0, 10))
degerler = {}
for i, (anahtar, baslik) in enumerate((("irtifa", t("İRTİFA")), ("hiz", t("YER HIZI")), ("yon", t("YÖN")),
                                      ("dikey", t("DİKEY HIZ")), ("squawk", "SQUAWK"), ("hex", "HEX"))):
    hucre = ctk.CTkFrame(izgara, fg_color=PANEL, corner_radius=8)
    hucre.grid(row=i // 2, column=i % 2, sticky="nsew", padx=4, pady=4)
    ctk.CTkLabel(hucre, text=baslik, font=F(9, True), text_color=SOLUK).pack(anchor="w", padx=10, pady=(6, 0))
    degerler[anahtar] = ctk.CTkLabel(hucre, text="—", font=F(15, True), text_color=YAZI)
    degerler[anahtar].pack(anchor="w", padx=10, pady=(0, 6))
izgara.grid_columnconfigure((0, 1), weight=1)
dugmeler = ctk.CTkFrame(ucus_kart, fg_color="transparent")
dugmeler.pack(fill="x", padx=12, pady=(0, 14))
ctk.CTkButton(dugmeler, text="★  " + t("Takibe ekle"), height=32, fg_color=VURGU, hover_color=VURGU_KOYU,
              text_color="#111", font=F(12, True), command=secili_takibe_ekle).pack(side="left", expand=True,
                                                                                    fill="x", padx=(0, 4))
ctk.CTkButton(dugmeler, text="✕  " + t("Kapat"), height=32, fg_color=PANEL, hover_color=KENAR,
              font=F(12, True), command=secimi_kaldir).pack(side="left", expand=True, fill="x", padx=(4, 0))

filtre_kart = ctk.CTkFrame(ucus_kaydir, fg_color=KART, corner_radius=12)
filtre_kart.pack(fill="x", padx=12, pady=6)
ctk.CTkLabel(filtre_kart, text=t("FİLTRE"), font=F(9, True), text_color=SOLUK).pack(anchor="w", padx=14, pady=(10, 2))
havayolu_kutusu = ctk.CTkEntry(filtre_kart, height=32, fg_color=PANEL, border_color=KENAR,
                               placeholder_text=t("Havayolu kodu: THY, PGT, TKJ..."))
havayolu_kutusu.pack(fill="x", padx=12, pady=(2, 4))
havayolu_kutusu.bind("<Return>", filtreyi_uygula)
if filtre_havayollari:
    havayolu_kutusu.insert(0, ", ".join(filtre_havayollari))
ctk.CTkLabel(filtre_kart, text=t("THY = Türk Hava Yolları · PGT = Pegasus · TKJ = AJet · SXS = SunExpress"),
             font=F(10), text_color=SOLUK, wraplength=250, justify="left").pack(anchor="w", padx=14)
irtifa_secimi = ctk.CTkOptionMenu(filtre_kart, values=[t(ad) for _, ad in IRTIFA_SECENEKLERI], height=30,
                                  fg_color=PANEL, button_color=KENAR, button_hover_color=VURGU_KOYU,
                                  command=lambda _: filtreyi_uygula())
irtifa_secimi.set(t(next((ad for d, ad in IRTIFA_SECENEKLERI if d == filtre_min_irtifa), IRTIFA_SECENEKLERI[0][1])))
irtifa_secimi.pack(fill="x", padx=12, pady=(6, 4))
yer_gizle_degisken = tk.BooleanVar(value=filtre_yer_gizle)
ctk.CTkSwitch(filtre_kart, text=t("Yerdekileri gizle"), variable=yer_gizle_degisken, progress_color=VURGU_KOYU,
              font=F(12), command=filtreyi_uygula).pack(anchor="w", padx=14, pady=4)
filtre_alt = ctk.CTkFrame(filtre_kart, fg_color="transparent")
filtre_alt.pack(fill="x", padx=12, pady=(2, 10))
ctk.CTkButton(filtre_alt, text=t("Uygula"), height=28, width=90, fg_color=VURGU, hover_color=VURGU_KOYU,
              text_color="#111", font=F(12, True), command=filtreyi_uygula).pack(side="left")
ctk.CTkButton(filtre_alt, text=t("Temizle"), height=28, width=80, fg_color=PANEL, hover_color=KENAR,
              font=F(12), command=filtreyi_temizle).pack(side="left", padx=6)
filtre_ozet = ctk.CTkLabel(filtre_alt, text="", font=F(10), text_color=VURGU)
filtre_ozet.pack(side="left", padx=4)

aciklama = ctk.CTkFrame(ucus_kaydir, fg_color=KART, corner_radius=12)
aciklama.pack(fill="x", padx=12, pady=6)
ctk.CTkLabel(aciklama, text=t("RENKLER"), font=F(9, True), text_color=SOLUK).pack(anchor="w", padx=14, pady=(10, 2))
for renk, yazi in (("#43a047", "10.000 ft altı"), ("#fb8c00", "10.000 – 25.000 ft"),
                   ("#fdd835", "25.000 ft üstü"), ("#9e9e9e", "Yerde / bilinmiyor"),
                   (SECILI_RENK, "Seçili uçak"), (MSFS_RENK, "Senin uçağın (MSFS)")):
    satir = ctk.CTkFrame(aciklama, fg_color="transparent")
    satir.pack(anchor="w", padx=14)
    ctk.CTkLabel(satir, text="●", font=F(14, True), text_color=renk, width=18).pack(side="left")
    ctk.CTkLabel(satir, text=t(yazi), font=F(11), text_color=YAZI).pack(side="left", padx=4)
ctk.CTkLabel(aciklama, text="", height=6).pack()

istatistik = ctk.CTkLabel(ucus_kaydir, text="", font=F(11), text_color=SOLUK, justify="left")
istatistik.pack(anchor="w", padx=16, pady=8)

# Takip sekmesi
ctk.CTkLabel(s_takip, text=t("TAKİP LİSTESİ"), font=F(9, True), text_color=SOLUK).pack(anchor="w", padx=12, pady=(12, 2))
ctk.CTkLabel(s_takip, text=t("Çağrı kodlarını virgülle yaz. Biri havalanınca\nses ve pencereyle haber verilir."),
             font=F(11), text_color=SOLUK, justify="left").pack(anchor="w", padx=12)
takip_kutusu = ctk.CTkEntry(s_takip, height=34, placeholder_text=t("Çağrı kodlarını yaz"),
                            fg_color=KART, border_color=KENAR)
takip_kutusu.pack(fill="x", padx=12, pady=(10, 6))
ctk.CTkButton(s_takip, text=t("Kaydet"), height=32, fg_color=VURGU, hover_color=VURGU_KOYU, text_color="#111",
              font=F(12, True), command=takip_kaydet).pack(fill="x", padx=12)
takip_cerceve = ctk.CTkScrollableFrame(s_takip, fg_color="transparent")
takip_cerceve.pack(fill="both", expand=True, padx=6, pady=10)

# MSFS sekmesi
msfs_kart = ctk.CTkFrame(msfs_kaydir, fg_color=KART, corner_radius=12)
msfs_kart.pack(fill="x", padx=12, pady=(12, 6))
ctk.CTkLabel(msfs_kart, text="MICROSOFT FLIGHT SIMULATOR", font=F(9, True), text_color=SOLUK).pack(
    anchor="w", padx=16, pady=(12, 0))
msfs_baslik = ctk.CTkLabel(msfs_kart, text="—", font=F(26, True), text_color=MSFS_RENK)
msfs_baslik.pack(anchor="w", padx=16)
msfs_alt = ctk.CTkLabel(msfs_kart, text="", font=F(12), text_color=SOLUK, wraplength=280, justify="left")
msfs_alt.pack(anchor="w", padx=16)
msfs_durum_etiket = ctk.CTkLabel(msfs_kart, text=msfs_durum_yazi, font=F(11, True), text_color=SOLUK)
msfs_durum_etiket.pack(anchor="w", padx=16, pady=(0, 8))
msfs_izgara = ctk.CTkFrame(msfs_kart, fg_color="transparent")
msfs_izgara.pack(fill="x", padx=10, pady=(0, 10))
msfs_degerler = {}
for i, (anahtar, baslik) in enumerate((("irtifa", t("İRTİFA")), ("ias", "IAS"), ("hiz", t("YER HIZI")),
                                      ("yon", t("YÖN")), ("dikey", t("DİKEY HIZ")), ("sonraki", t("SONRAKİ NOKTA")))):
    hucre = ctk.CTkFrame(msfs_izgara, fg_color=PANEL, corner_radius=8)
    hucre.grid(row=i // 2, column=i % 2, sticky="nsew", padx=4, pady=4)
    ctk.CTkLabel(hucre, text=baslik, font=F(9, True), text_color=SOLUK).pack(anchor="w", padx=10, pady=(6, 0))
    msfs_degerler[anahtar] = ctk.CTkLabel(hucre, text="—", font=F(15, True), text_color=YAZI)
    msfs_degerler[anahtar].pack(anchor="w", padx=10, pady=(0, 6))
msfs_izgara.grid_columnconfigure((0, 1), weight=1)
ucagimi_takip = tk.BooleanVar(value=False)
ctk.CTkSwitch(msfs_kart, text=t("Uçağımı takip et"), variable=ucagimi_takip, progress_color=VURGU_KOYU,
              font=F(12)).pack(anchor="w", padx=16, pady=(0, 14))
ctk.CTkLabel(msfs_kaydir, text=t("Simülatör açıkken kendiliğinden bağlanır.\nKapalıyken 10 saniyede bir dener."),
             font=F(11), text_color=SOLUK, justify="left").pack(anchor="w", padx=16, pady=6)
yayin_etiket = ctk.CTkLabel(msfs_kaydir, text=yayin_durum, font=F(11), text_color=SOLUK,
                            wraplength=250, justify="left")
yayin_etiket.pack(anchor="w", padx=16, pady=6)

# Havalimanı sekmesi
ctk.CTkLabel(s_hav, text=t("HAVALİMANI ARA"), font=F(9, True), text_color=SOLUK).pack(anchor="w", padx=12, pady=(12, 2))
ctk.CTkLabel(s_hav, text=t("ICAO, IATA, isim ya da şehir yaz.\nEnter'a basarsan ilk sonuca gider."),
             font=F(11), text_color=SOLUK, justify="left").pack(anchor="w", padx=12)
hv_arama_kutusu = ctk.CTkEntry(s_hav, height=34, placeholder_text=t("ICAO, IATA, isim veya şehir"),
                               fg_color=KART, border_color=KENAR)
hv_arama_kutusu.pack(fill="x", padx=12, pady=(10, 6))
hv_arama_kutusu.bind("<KeyRelease>", havalimani_arama_yap)
hv_arama_kutusu.bind("<Return>", ilk_sonuca_git)
hv_sonuc_cerceve = ctk.CTkScrollableFrame(s_hav, fg_color="transparent")
hv_sonuc_cerceve.pack(fill="both", expand=True, padx=6, pady=6)

# Ayarlar sekmesi: güncelleme + dil
ayar_kaydir = ctk.CTkScrollableFrame(s_ayar, fg_color="transparent")
ayar_kaydir.pack(fill="both", expand=True)
gk = ctk.CTkFrame(ayar_kaydir, fg_color=KART, corner_radius=12)
gk.pack(fill="x", padx=12, pady=(12, 6))
ctk.CTkLabel(gk, text=t("GÜNCELLEME"), font=F(9, True), text_color=SOLUK).pack(anchor="w", padx=14, pady=(10, 0))
ctk.CTkLabel(gk, text=f"{t('Yüklü sürüm')}: {SURUM}", font=F(16, True), text_color=VURGU).pack(anchor="w", padx=14)
guncelleme_durum = ctk.CTkLabel(gk, text=t("Henüz kontrol edilmedi."), font=F(11), text_color=SOLUK,
                                wraplength=250, justify="left")
guncelleme_durum.pack(anchor="w", padx=14, pady=(2, 8))
ctk.CTkButton(gk, text=t("🔄  Güncellemeyi kontrol et"), height=34, fg_color=VURGU, hover_color=VURGU_KOYU,
              text_color="#111", font=F(12, True), command=guncellemeyi_kontrol_et).pack(fill="x", padx=14, pady=(0, 8))
guncelle_dugme_ayar = ctk.CTkButton(gk, text=t("⬇  Güncellemeyi yükle"), height=34, fg_color="#2e7d32",
                                    hover_color="#388e3c", font=F(12, True),
                                    command=lambda: guncelleme_penceresini_ac())
arka_plan_degisken = tk.BooleanVar(value=ayarlar.get("arka_plan_bildirim", True) is not False)
ctk.CTkSwitch(gk, text=t("Kapalıyken de bildir"), variable=arka_plan_degisken,
              progress_color=VURGU_KOYU, font=F(12), command=arka_plan_ayari_degisti).pack(anchor="w", padx=14)
ctk.CTkLabel(gk, text=t("Program kapalıyken de yeni sürümü Windows bildirimiyle haber verir."), font=F(10),
             text_color=SOLUK, wraplength=250, justify="left").pack(anchor="w", padx=14, pady=(0, 6))
ctk.CTkLabel(gk, text=t("Program her açılışta yeni sürüm var mı diye kendisi bakar."),
             font=F(10), text_color=SOLUK, wraplength=250, justify="left").pack(anchor="w", padx=14, pady=(0, 10))

dk = ctk.CTkFrame(ayar_kaydir, fg_color=KART, corner_radius=12)
dk.pack(fill="x", padx=12, pady=6)
ctk.CTkLabel(dk, text=t("DİL / LANGUAGE"), font=F(9, True), text_color=SOLUK).pack(anchor="w", padx=14, pady=(10, 4))
dil_secimi = ctk.CTkOptionMenu(dk, values=list(DILLER.values()), height=32, fg_color=PANEL, button_color=KENAR,
                               button_hover_color=VURGU_KOYU, command=dil_degisti)
dil_secimi.set(DILLER[DIL])
dil_secimi.pack(fill="x", padx=14)
dil_durum = ctk.CTkLabel(dk, text=t("Dil değişince program kendiliğinden yeniden açılır."), font=F(10),
                         text_color=SOLUK, wraplength=250, justify="left")
dil_durum.pack(anchor="w", padx=14, pady=(4, 10))

hk = ctk.CTkFrame(ayar_kaydir, fg_color=KART, corner_radius=12)
hk.pack(fill="x", padx=12, pady=6)
ctk.CTkLabel(hk, text=t("HAKKINDA"), font=F(9, True), text_color=SOLUK).pack(anchor="w", padx=14, pady=(10, 2))
ctk.CTkLabel(hk, text=f"Arif ESER {t('Uçak Takip Sistemi')}  ·  {SURUM}", font=F(12, True), text_color=YAZI,
             wraplength=250, justify="left").pack(anchor="w", padx=14)
ctk.CTkLabel(hk, text=t("Kaynaklar: adsb.lol, OpenSky (uçaklar) · adsbdb (rota) · planespotters.net (fotoğraf) · "
                        "aviationweather.gov (METAR) · OurAirports (havalimanları) · DHMİ, FAA (chartlar) · "
                        "Esri, OpenStreetMap, OpenTopoMap (harita)"),
             font=F(10), text_color=SOLUK, wraplength=250, justify="left").pack(anchor="w", padx=14, pady=(2, 10))

# Harita
harita = tkintermapview.TkinterMapView(govde, corner_radius=0)
harita.pack(side="left", fill="both", expand=True)
harita_modu_degisti("Uydu")
harita.set_position(BASLANGIC_ENLEM, BASLANGIC_BOYLAM)
harita.set_zoom(7)

# ---- Başlangıç ----
takip_yukle()
if takip_listesi:
    takip_kutusu.insert(0, ", ".join(takip_listesi))
takip_satirlarini_ciz()

threading.Thread(target=havalimanlarini_yukle, daemon=True).start()
if SIMCONNECT_VAR:
    threading.Thread(target=msfs_dongusu, daemon=True).start()
threading.Thread(target=yayin_sunucusu, daemon=True).start()
threading.Thread(target=kesif_yayini, daemon=True).start()

pencere.after(4000, lambda: threading.Thread(target=guncelleme_denetle, daemon=True).start())
pencere.after(6000, lambda: threading.Thread(target=arka_plan_gorevini_ayarla,
                                             args=(ayarlar.get("arka_plan_bildirim", True) is not False,),
                                             daemon=True).start())

dongu()
kuyrugu_kontrol_et()
pencere.mainloop()
