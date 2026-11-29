import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'dart:math' as math;

import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';
import 'package:flutter_map/flutter_map.dart';
import 'package:http/http.dart' as http;
import 'package:latlong2/latlong.dart';
import 'package:open_filex/open_filex.dart';
import 'package:flutter_local_notifications/flutter_local_notifications.dart' as fln;
import 'package:workmanager/workmanager.dart' as wm; // 'Constraints' adı Flutter'la çakışmasın
import 'package:path_provider/path_provider.dart';
import 'package:pdfrx/pdfrx.dart';
import 'package:shared_preferences/shared_preferences.dart';

void main() {
  WidgetsFlutterBinding.ensureInitialized();
  wm.Workmanager().initialize(arkaPlanGorevi);
  runApp(const UcakTakipApp());
}

// ================== KAPALIYKEN GÜNCELLEME BİLDİRİMİ ==================
const guncellemeGorevi = 'guncelleme-kontrol';
final bildirimler = fln.FlutterLocalNotificationsPlugin();

// Android bu fonksiyonu uygulama kapalıyken birkaç saatte bir çalıştırır
@pragma('vm:entry-point')
void arkaPlanGorevi() {
  wm.Workmanager().executeTask((gorev, veri) async {
    try {
      await arkaPlanGuncellemeKontrol();
    } catch (_) {}
    return true;
  });
}

Future<void> bildirimHazirla() async {
  await bildirimler.initialize(
    settings: const fln.InitializationSettings(android: fln.AndroidInitializationSettings('@mipmap/ic_launcher')),
  );
}

Future<void> arkaPlanGuncellemeKontrol() async {
  final p = await SharedPreferences.getInstance();
  if (p.getBool('arka_plan_bildirim') == false || githubDepo.isEmpty) return;
  final d = p.getString('dil');
  if (d != null && diller.containsKey(d)) dil = d;
  final r = await http.get(Uri.parse('https://api.github.com/repos/$githubDepo/releases/latest'),
      headers: {...tarayici, 'Accept': 'application/vnd.github+json'}).timeout(const Duration(seconds: 20));
  if (r.statusCode != 200) return;
  final j = jsonDecode(r.body);
  final yeni = (j is Map ? (j['tag_name'] ?? '') : '').toString();
  if (!dahaYeni(yeni, surum) || p.getString('bildirilen_surum') == yeni) return;
  await bildirimHazirla();
  await bildirimler.show(
    id: 1,
    title: t('Yeni güncelleme var!'),
    body: '$surum → $yeni  ·  ${t('Güncellemek için dokun.')}',
    notificationDetails: const fln.NotificationDetails(
      android: fln.AndroidNotificationDetails(
        'guncelleme',
        'Updates',
        channelDescription: 'New version notifications',
        importance: fln.Importance.high,
        priority: fln.Priority.high,
      ),
    ),
  );
  await p.setString('bildirilen_surum', yeni);
}

// ================== TEMA ==================
const vurgu = Color(0xFFF2B632);
const arka = Color(0xFF12151A);
const panel = Color(0xFF1A1F26);
const kart = Color(0xFF232A34);
const soluk = Color(0xFF8B949E);
const seciliRenk = Color(0xFFE53935);
const msfsRenk = Color(0xFF3B8EEA);
const yesil = Color(0xFF43A047);
const baslikStil = TextStyle(fontSize: 10, color: soluk, fontWeight: FontWeight.bold, letterSpacing: 1);
const tarayici = {'User-Agent': 'Mozilla/5.0'};
const surum = 'v1.7';
// Güncellemelerin yayınlandığı GitHub deposu: 'kullanıcıadı/depoadı'
const githubDepo = 'solo3220-png/ucak-takip';

// ================== DİL ==================
const diller = {'tr': 'Türkçe', 'en': 'English', 'de': 'Deutsch', 'ru': 'Русский'};
String dil = 'tr';

/// Metni seçili dile çevirir (Türkçe ise olduğu gibi döner).
String t(String metin) => dil == 'tr' ? metin : (ceviri[metin]?[dil] ?? metin);

const irtifaSecenekleri = [
  (0, 'Tüm irtifalar'),
  (10000, '10.000 ft üstü'),
  (20000, '20.000 ft üstü'),
  (30000, '30.000 ft üstü'),
];

const haritaModlari = <String, (String, int)>{
  'Koyu': ('https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}', 16),
  'Uydu': ('https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}', 19),
  'Normal': ('https://tile.openstreetmap.org/{z}/{x}/{y}.png', 19),
  'Arazi': ('https://tile.opentopomap.org/{z}/{x}/{y}.png', 17),
};

const renkAciklama = [
  (Color(0xFF43A047), '10.000 ft altı'),
  (Color(0xFFFB8C00), '10.000 – 25.000 ft'),
  (Color(0xFFFDD835), '25.000 ft üstü'),
  (Colors.grey, 'Yerde / bilinmiyor'),
  (seciliRenk, 'Seçili uçak'),
  (msfsRenk, 'Senin uçağın (MSFS)'),
];

String binlik(num x) {
  final s = x.round().abs().toString();
  final b = StringBuffer();
  for (var i = 0; i < s.length; i++) {
    if (i > 0 && (s.length - i) % 3 == 0) b.write('.');
    b.write(s[i]);
  }
  return (x < 0 ? '-' : '') + b.toString();
}

class UcakTakipApp extends StatelessWidget {
  const UcakTakipApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'Arif ESER Uçak Takip',
      debugShowCheckedModeBanner: false,
      theme: ThemeData(
        brightness: Brightness.dark,
        scaffoldBackgroundColor: arka,
        colorScheme: const ColorScheme.dark(primary: vurgu, surface: panel),
      ),
      home: const AnaEkran(),
    );
  }
}

// ================== UÇAK VERİSİ ==================
class Ucak {
  final String hex, cagri, tescil, tip, squawk, ulke;
  final double lat, lon, yon;
  final dynamic irtifa;
  final double? hiz;
  final int? dikey;

  Ucak({
    required this.hex, required this.cagri, required this.tescil, required this.tip,
    required this.squawk, required this.ulke, required this.lat, required this.lon,
    required this.yon, required this.irtifa, required this.hiz, required this.dikey,
  });

  factory Ucak.adsb(Map<String, dynamic> j) => Ucak(
        hex: (j['hex'] ?? '').toString(),
        cagri: (j['flight'] ?? '').toString().trim(),
        tescil: (j['r'] ?? '').toString(),
        tip: (j['t'] ?? '').toString(),
        squawk: (j['squawk'] ?? '').toString(),
        ulke: '',
        lat: (j['lat'] as num).toDouble(),
        lon: (j['lon'] as num).toDouble(),
        yon: ((j['track'] ?? j['true_heading'] ?? 0) as num).toDouble(),
        irtifa: j['alt_baro'],
        hiz: (j['gs'] as num?)?.toDouble(),
        dikey: ((j['baro_rate'] ?? j['geom_rate']) as num?)?.round(),
      );

  factory Ucak.opensky(List s) => Ucak(
        hex: (s[0] ?? '').toString(),
        cagri: (s[1] ?? '').toString().trim(),
        tescil: '',
        tip: '',
        squawk: (s[14] ?? '').toString(),
        ulke: (s[2] ?? '').toString(),
        lat: (s[6] as num).toDouble(),
        lon: (s[5] as num).toDouble(),
        yon: ((s[10] ?? 0) as num).toDouble(),
        irtifa: s[8] == true ? 'ground' : (s[7] == null ? null : ((s[7] as num) * 3.28084).round()),
        hiz: s[9] == null ? null : (s[9] as num) * 1.94384,
        dikey: s[11] == null ? null : ((s[11] as num) * 196.85).round(),
      );

  Color get renk {
    final a = irtifa;
    if (a is! num) return Colors.grey;
    if (a < 10000) return const Color(0xFF43A047);
    if (a < 25000) return const Color(0xFFFB8C00);
    return const Color(0xFFFDD835);
  }

  String get irtifaYazi {
    if (irtifa == 'ground') return t('Yerde');
    if (irtifa is num) return '${binlik(irtifa as num)} ft';
    return '—';
  }
}

// ================== HAVALİMANLARI ==================
String sade(String x) => x
    .toLowerCase()
    .replaceAll('̇', '')
    .replaceAll('ç', 'c')
    .replaceAll('ğ', 'g')
    .replaceAll('ı', 'i')
    .replaceAll('ö', 'o')
    .replaceAll('ş', 's')
    .replaceAll('ü', 'u');

class Havalimani {
  final String icao, iata, ad, sehir, ulke, tip, araMetni;
  final double lat, lon;
  final bool tarifeli;
  const Havalimani(this.icao, this.iata, this.ad, this.sehir, this.ulke, this.tip, this.lat, this.lon,
      this.tarifeli, this.araMetni);
  bool get buyuk => tip == 'large_airport';
  String get kod => iata.isNotEmpty ? iata : icao;
}

List<String> csvSatiri(String satir) {
  final alanlar = <String>[];
  final b = StringBuffer();
  var tirnak = false;
  for (var i = 0; i < satir.length; i++) {
    final c = satir[i];
    if (tirnak) {
      if (c == '"') {
        if (i + 1 < satir.length && satir[i + 1] == '"') {
          b.write('"');
          i++;
        } else {
          tirnak = false;
        }
      } else {
        b.write(c);
      }
    } else if (c == '"') {
      tirnak = true;
    } else if (c == ',') {
      alanlar.add(b.toString());
      b.clear();
    } else {
      b.write(c);
    }
  }
  alanlar.add(b.toString());
  return alanlar;
}

// OurAirports listesini okur (arka planda çalışır)
List<Havalimani> havalimaniAyikla(String yol) {
  final satirlar = File(yol).readAsLinesSync();
  if (satirlar.isEmpty) return [];
  final b = csvSatiri(satirlar.first);
  final iIdent = b.indexOf('ident'), iTip = b.indexOf('type'), iAd = b.indexOf('name');
  final iLat = b.indexOf('latitude_deg'), iLon = b.indexOf('longitude_deg'), iUlke = b.indexOf('iso_country');
  final iSehir = b.indexOf('municipality'), iTarife = b.indexOf('scheduled_service'), iIata = b.indexOf('iata_code');
  if (iIdent < 0 || iTip < 0 || iAd < 0 || iLat < 0 || iLon < 0) return [];
  const tipler = {'large_airport', 'medium_airport', 'small_airport'};
  final sonuc = <Havalimani>[];
  for (var k = 1; k < satirlar.length; k++) {
    final s = csvSatiri(satirlar[k]);
    String al(int i) => i >= 0 && i < s.length ? s[i] : '';
    final tip = al(iTip);
    if (!tipler.contains(tip)) continue;
    final lat = double.tryParse(al(iLat)), lon = double.tryParse(al(iLon));
    if (lat == null || lon == null) continue;
    final ad = al(iAd), sehir = al(iSehir);
    sonuc.add(Havalimani(al(iIdent), al(iIata), ad, sehir, al(iUlke), tip, lat, lon, al(iTarife) == 'yes',
        '${sade(ad)} ${sade(sehir)}'));
  }
  return sonuc;
}

double kmArasi(double lat1, double lon1, double lat2, double lon2) {
  double r(double x) => x * math.pi / 180;
  final dLat = r(lat2 - lat1), dLon = r(lon2 - lon1);
  final h = math.sin(dLat / 2) * math.sin(dLat / 2) +
      math.cos(r(lat1)) * math.cos(r(lat2)) * math.sin(dLon / 2) * math.sin(dLon / 2);
  return 2 * 6371 * math.asin(math.min(1.0, math.sqrt(h)));
}

// İki nokta arasındaki en kısa yol (büyük daire)
List<LatLng> buyukDaire(LatLng a, LatLng b, int n) {
  double r(double x) => x * math.pi / 180;
  double dg(double x) => x * 180 / math.pi;
  final lat1 = r(a.latitude), lon1 = r(a.longitude), lat2 = r(b.latitude), lon2 = r(b.longitude);
  final h = math.sin((lat2 - lat1) / 2) * math.sin((lat2 - lat1) / 2) +
      math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) * math.sin((lon2 - lon1) / 2);
  final d = 2 * math.asin(math.min(1.0, math.sqrt(h)));
  if (d < 1e-6) return [a, b];
  final noktalar = <LatLng>[];
  for (var i = 0; i <= n; i++) {
    final f = i / n;
    final k1 = math.sin((1 - f) * d) / math.sin(d);
    final k2 = math.sin(f * d) / math.sin(d);
    final x = k1 * math.cos(lat1) * math.cos(lon1) + k2 * math.cos(lat2) * math.cos(lon2);
    final y = k1 * math.cos(lat1) * math.sin(lon1) + k2 * math.cos(lat2) * math.sin(lon2);
    final z = k1 * math.sin(lat1) + k2 * math.sin(lat2);
    noktalar.add(LatLng(dg(math.atan2(z, math.sqrt(x * x + y * y))), dg(math.atan2(y, x))));
  }
  return noktalar;
}

// 180. boylamı geçen çizgiyi ikiye böler (dünyayı dolaşmasın)
List<List<LatLng>> parcala(List<LatLng> noktalar) {
  final sonuc = <List<LatLng>>[[]];
  for (final p in noktalar) {
    final son = sonuc.last;
    if (son.isNotEmpty && (p.longitude - son.last.longitude).abs() > 180) sonuc.add([]);
    sonuc.last.add(p);
  }
  return sonuc.where((l) => l.length >= 2).toList();
}

String metarOzeti(Map<String, dynamic> m) {
  final parca = <String>[];
  final wdir = m['wdir'], wspd = m['wspd'], wgst = m['wgst'];
  if (wspd is num) {
    if (wspd == 0) {
      parca.add(t('Rüzgar sakin'));
    } else {
      final yon = wdir is num ? '${wdir.round().toString().padLeft(3, '0')}°' : t('değişken');
      parca.add('${t('Rüzgar')} $yon ${wspd.round()} kt${wgst is num ? ' (${t('hamle')} ${wgst.round()})' : ''}');
    }
  }
  final v = m['visib'];
  if (v != null) {
    String gorus;
    if (v is String && v.trim().endsWith('+')) {
      gorus = '10+ km';
    } else {
      final km = (v is num ? v.toDouble() : double.tryParse(v.toString()) ?? -1) * 1.609;
      gorus = km < 0 ? v.toString() : (km >= 5 ? '${km.round()} km' : '${km.toStringAsFixed(1)} km');
    }
    parca.add('${t('Görüş')} $gorus');
  }
  final temp = m['temp'], dewp = m['dewp'];
  if (temp is num) parca.add('${temp.round()}°C${dewp is num ? ' / ${dewp.round()}°C' : ''}');
  final altim = m['altim'];
  if (altim is num) parca.add('QNH ${altim.round()}');
  if (m['fltCat'] != null) parca.add(m['fltCat'].toString());
  return parca.join('  ·  ');
}

List<int> surumSayilari(String s) =>
    RegExp(r'\d+').allMatches(s).take(3).map((m) => int.parse(m.group(0)!)).toList();

bool dahaYeni(String a, String b) {
  final x = surumSayilari(a), y = surumSayilari(b);
  for (var i = 0; i < 3; i++) {
    final p = i < x.length ? x[i] : 0, q = i < y.length ? y[i] : 0;
    if (p != q) return p > q;
  }
  return false;
}

// ================== CHART YARDIMCILARI ==================
class ChartGirdi {
  final String ad, url, dosya;
  final bool tazele; // Türkiye dosyası 28 günde bir yenilenir
  ChartGirdi(this.ad, this.url, this.dosya, this.tazele);
}

const faaSira = {'APD': 0, 'HOT': 1, 'LAH': 2, 'DP': 3, 'ODP': 4, 'STAR': 5, 'IAP': 6, 'MIN': 7};
const chartFiltreleri = {
  'Tümü': <String>[],
  'ADC': ['[APD]', '[HOT]', '[LAH]'],
  'SID': ['[DP]', '[ODP]'],
  'STAR': ['[STAR]'],
  'APP': ['[IAP]'],
};

String airacDongusu() {
  final ref = DateTime.utc(2026, 1, 22);
  final s = DateTime.now().toUtc();
  final bugun = DateTime.utc(s.year, s.month, s.day);
  final n = (bugun.difference(ref).inDays / 28).floor();
  final bas = ref.add(Duration(days: 28 * n));
  final yilBasi = DateTime.utc(bas.year, 1, 1);
  final k = -((ref.difference(yilBasi).inDays / 28).floor());
  final ilk = ref.add(Duration(days: 28 * k));
  final sira = bas.difference(ilk).inDays ~/ 28 + 1;
  return '${(bas.year % 100).toString().padLeft(2, '0')}${sira.toString().padLeft(2, '0')}';
}

// Büyük FAA dizininden tek havalimanının chartlarını ayıklar (arka planda çalışır)
List<List<String>> faaAyikla((String, String) arg) {
  final (yol, icao) = arg;
  final metin = File(yol).readAsStringSync();
  String temiz(String x) =>
      x.replaceAll('&amp;', '&').replaceAll('&apos;', "'").replaceAll('&quot;', '"').trim();
  List<List<String>> bul(String alan, String deger) {
    final m = RegExp('<airport_name[^>]*$alan="${RegExp.escape(deger)}"[^>]*>(.*?)</airport_name>',
            dotAll: true)
        .firstMatch(metin);
    if (m == null) return [];
    final govde = m.group(1)!;
    final sonuc = <List<String>>[];
    for (final r in RegExp(r'<record>(.*?)</record>', dotAll: true).allMatches(govde)) {
      final kayit = r.group(1)!;
      String al(String t) => temiz(RegExp('<$t>(.*?)</$t>', dotAll: true).firstMatch(kayit)?.group(1) ?? '');
      final pdf = al('pdf_name');
      if (pdf.isNotEmpty) sonuc.add([al('chart_code'), al('chart_name'), pdf]);
    }
    return sonuc;
  }

  var l = bul('icao_ident', icao);
  if (l.isEmpty) l = bul('apt_ident', icao);
  if (l.isEmpty && icao.length == 4 && icao.startsWith('K')) l = bul('apt_ident', icao.substring(1));
  return l;
}

class ChartGoruntuleyici extends StatelessWidget {
  final String yol, baslik;
  const ChartGoruntuleyici({super.key, required this.yol, required this.baslik});

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        backgroundColor: panel,
        title: Text(baslik, style: const TextStyle(fontSize: 15)),
      ),
      body: PdfViewer.file(yol),
    );
  }
}

// ================== ANA EKRAN ==================
class AnaEkran extends StatefulWidget {
  const AnaEkran({super.key});

  @override
  State<AnaEkran> createState() => _AnaEkranState();
}

class _AnaEkranState extends State<AnaEkran> {
  final harita = MapController();
  final aramaCtrl = TextEditingController();
  final takipCtrl = TextEditingController();
  final ipCtrl = TextEditingController();
  final chartCtrl = TextEditingController();

  // Harita
  List<Ucak> ucaklar = [];
  final Map<String, List<LatLng>> izler = {};
  String? seciliHex;
  String mod = 'Uydu';
  String durum = 'Veri çekiliyor...';
  bool yukleniyor = false;
  DateTime sonIstek = DateTime(2000);
  DateTime sonOpensky = DateTime(2000);
  Timer? zamanlayici, gecikme, takipZamanlayici, msfsZamanlayici;
  int sekme = 0;

  // Rota (kalkış → varış), fotoğraf, METAR
  final Map<String, Future<Map<String, dynamic>?>> rotaIstekleri = {};
  final Map<String, Map<String, dynamic>?> rotaSonuc = {};
  final Map<String, Future<Map<String, String>?>> fotoIstekleri = {};
  final Map<String, (DateTime, Future<Map<String, dynamic>?>)> metarIstekleri = {};
  final iskele = GlobalKey<ScaffoldState>();

  // Havalimanları
  List<Havalimani> havalimanlari = [];
  List<Havalimani> tarifeliler = [];
  bool hvYukleniyor = false;
  String hvDurum = '';
  final hvCtrl = TextEditingController();
  String hvArama = '';

  // Filtre
  final filtreCtrl = TextEditingController();
  List<String> filtreHavayollari = [];
  int filtreIrtifa = 0;
  bool filtreYerGizle = false;

  // Güncelleme
  bool arkaPlanBildirim = true;
  Map<String, dynamic>? guncelleme;
  String guncellemeDurum = '';
  bool guncellemeDialogAcik = false;
  StateSetter? dialogYenile;
  bool indiriliyor = false;
  double? inisOrani;
  String inisDurum = '';

  // Takip
  List<String> takipListesi = [];
  final Map<String, Ucak?> takipSonuc = {};
  final Set<String> takipKontrolEdildi = {};
  final Set<String> havadakiler = {};
  bool takipCalisiyor = false;

  // MSFS
  String? msfsIp;
  int msfsPort = 8765;
  bool msfsOtomatik = false;
  bool msfsBilgisayar = false;
  bool msfsSoruyor = false;
  Map<String, dynamic>? msfsVeri;
  final List<LatLng> msfsIz = [];
  bool ucagimiTakip = false;
  RawDatagramSocket? kesifSoket;

  // Chart
  String chartIcao = '';
  String chartKaynak = '';
  List<ChartGirdi> chartGirdiler = [];
  String chartFiltre = 'Tümü';
  bool chartYukleniyor = false;
  String chartDurum = '';

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => yukle());
    zamanlayici = Timer.periodic(const Duration(seconds: 15), (_) {
      final aralik = harita.camera.zoom < 7 ? 60 : 15;
      if (DateTime.now().difference(sonIstek).inSeconds >= aralik - 1) yukle();
    });
    takipYukle();
    takipZamanlayici = Timer.periodic(const Duration(seconds: 60), (_) => takipKontrol());
    msfsBaslat();
    ayarlariYukle();
    havalimanlariniYukle();
    Timer(const Duration(seconds: 4), () => guncellemeKontrol());
  }

  @override
  void dispose() {
    zamanlayici?.cancel();
    gecikme?.cancel();
    takipZamanlayici?.cancel();
    msfsZamanlayici?.cancel();
    kesifSoket?.close();
    aramaCtrl.dispose();
    takipCtrl.dispose();
    ipCtrl.dispose();
    chartCtrl.dispose();
    hvCtrl.dispose();
    filtreCtrl.dispose();
    super.dispose();
  }

  void mesaj(String metin) {
    ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(metin)));
  }

  // ================== UÇAK VERİSİ ==================
  // Ücretsiz, hesapsız kaynaklar: biri cevap vermezse sıradakine geçilir
  static const kaynakAdlari = ['adsb.lol', 'airplanes.live', 'adsb.fi'];
  int aktifKaynak = 0;
  String sonKaynakAdi = 'adsb.lol';

  Future<List> kaynaktanCek(String Function(int) adres) async {
    final hatalar = <String>[];
    for (var k = 0; k < kaynakAdlari.length; k++) {
      final i = (aktifKaynak + k) % kaynakAdlari.length;
      try {
        final c = await http.get(Uri.parse(adres(i)), headers: tarayici).timeout(const Duration(seconds: 15));
        if (c.statusCode != 200) throw 'HTTP ${c.statusCode}';
        final j = jsonDecode(c.body);
        final liste = j is Map ? (j['ac'] ?? j['aircraft']) : null;
        if (liste is! List) throw 'boş';
        aktifKaynak = i;
        sonKaynakAdi = kaynakAdlari[i];
        return liste;
      } catch (e) {
        hatalar.add(kaynakAdlari[i]);
      }
    }
    throw '${t('Veri alınamadı')}: ${hatalar.join(', ')}';
  }

  Future<void> yukle() async {
    if (yukleniyor) return;
    final cam = harita.camera;
    final dunya = cam.zoom < 7;
    if (dunya && DateTime.now().difference(sonOpensky).inSeconds < 10) {
      gecikme?.cancel();
      gecikme = Timer(const Duration(seconds: 10), yukle);
      return;
    }
    yukleniyor = true;
    sonIstek = DateTime.now();
    setState(() => durum = t('Veri çekiliyor...'));
    try {
      List<Ucak> liste;
      if (dunya) {
        sonOpensky = DateTime.now();
        final b = cam.visibleBounds;
        final params = <String, String>{};
        if (b.east - b.west < 300) {
          params['lamin'] = b.south.clamp(-90, 90).toStringAsFixed(2);
          params['lomin'] = b.west.clamp(-180, 180).toStringAsFixed(2);
          params['lamax'] = b.north.clamp(-90, 90).toStringAsFixed(2);
          params['lomax'] = b.east.clamp(-180, 180).toStringAsFixed(2);
        }
        final url = Uri.https('opensky-network.org', '/api/states/all', params.isEmpty ? null : params);
        final c = await http.get(url).timeout(const Duration(seconds: 30));
        if (c.statusCode == 429) {
          throw t('OpenSky günlük limiti doldu. Yakınlaştırırsan adsb.lol ile devam eder.');
        }
        final states = (jsonDecode(c.body)['states'] as List?) ?? [];
        liste = states
            .where((s) => s[5] != null && s[6] != null)
            .map((s) => Ucak.opensky(s as List))
            .toList();
      } else {
        final m = cam.center;
        final la = m.latitude.toStringAsFixed(3), lo = m.longitude.toStringAsFixed(3);
        final ham = await kaynaktanCek((i) => [
              'https://api.adsb.lol/v2/point/$la/$lo/250',
              'https://api.airplanes.live/v2/point/$la/$lo/250',
              'https://opendata.adsb.fi/api/v2/lat/$la/lon/$lo/dist/250',
            ][i]);
        liste = ham
            .where((u) => u['lat'] != null && u['lon'] != null)
            .map((u) => Ucak.adsb(u as Map<String, dynamic>))
            .toList();
      }
      if (!mounted) return;

      for (final u in liste) {
        final iz = izler.putIfAbsent(u.hex, () => []);
        final p = LatLng(u.lat, u.lon);
        if (iz.isEmpty || iz.last != p) {
          iz.add(p);
          if (iz.length > 300) iz.removeAt(0);
        }
      }
      liste.sort((a, b) => (a.hex == seciliHex ? 0 : 1).compareTo(b.hex == seciliHex ? 0 : 1));
      final gosterilen = liste.take(1000).toList();

      setState(() {
        ucaklar = gosterilen;
        final kaynak = dunya ? t('OpenSky · dünya') : t('adsb.lol · bölge').replaceAll('adsb.lol', sonKaynakAdi);
        final fazla = liste.length > gosterilen.length ? ' / ${liste.length} (${t('yakınlaştır')})' : '';
        durum = '${gosterilen.length} ${t('uçak')}$fazla · $kaynak';
      });
    } catch (e) {
      if (mounted) setState(() => durum = e is String ? e : t('Veri alınamadı, tekrar denenecek'));
    } finally {
      yukleniyor = false;
    }
  }

  void haritaOynadi() {
    gecikme?.cancel();
    gecikme = Timer(const Duration(seconds: 1), yukle);
  }

  void ucagiSec(Ucak u, {bool tasi = false}) {
    setState(() => seciliHex = u.hex);
    if (tasi) {
      harita.move(LatLng(u.lat, u.lon), 9);
      haritaOynadi();
    }
    bilgiGoster(u);
  }

  void secimiKaldir() => setState(() => seciliHex = null);

  void ara(String metin) {
    final q = metin.trim().toUpperCase().replaceAll(' ', '').replaceAll('-', '');
    if (q.isEmpty) return;
    for (final u in ucaklar) {
      if (u.cagri.toUpperCase() == q ||
          u.tescil.toUpperCase().replaceAll('-', '') == q ||
          u.hex.toUpperCase() == q) {
        FocusScope.of(context).unfocus();
        ucagiSec(u, tasi: true);
        return;
      }
    }
    mesaj('$q ${t('ekranda bulunamadı. Takip listesine eklersen nerede olursa bulunur.')}');
  }

  // ================== TAKİP ==================
  Future<void> takipYukle() async {
    final prefs = await SharedPreferences.getInstance();
    if (!mounted) return;
    setState(() => takipListesi = prefs.getStringList('takip') ?? []);
    takipKontrol();
  }

  Future<void> takipKaydet() async {
    final prefs = await SharedPreferences.getInstance();
    await prefs.setStringList('takip', takipListesi);
  }

  void takipEkle(String metin) {
    final c = metin.trim().toUpperCase().replaceAll(' ', '');
    if (c.isEmpty || takipListesi.contains(c)) return;
    setState(() => takipListesi.add(c));
    takipKaydet();
    takipKontrol();
  }

  void takipSil(String c) {
    setState(() {
      takipListesi.remove(c);
      takipSonuc.remove(c);
      takipKontrolEdildi.remove(c);
      havadakiler.remove(c);
    });
    takipKaydet();
  }

  Future<void> takipKontrol() async {
    if (takipCalisiyor || takipListesi.isEmpty) return;
    takipCalisiyor = true;
    for (final c in List.of(takipListesi)) {
      try {
        final ac = await kaynaktanCek((i) => [
              'https://api.adsb.lol/v2/callsign/$c',
              'https://api.airplanes.live/v2/callsign/$c',
              'https://opendata.adsb.fi/api/v2/callsign/$c',
            ][i]);
        Ucak? bulunan;
        for (final u in ac) {
          if (u['lat'] != null && u['lon'] != null) {
            bulunan = Ucak.adsb(u as Map<String, dynamic>);
            break;
          }
        }
        if (!mounted) return;
        setState(() {
          takipSonuc[c] = bulunan;
          takipKontrolEdildi.add(c);
        });
        if (bulunan != null && !havadakiler.contains(c)) {
          havadakiler.add(c);
          ScaffoldMessenger.of(context).showSnackBar(SnackBar(
            content: Text('✈ $c ${t('şu an havada!')}'),
            duration: const Duration(seconds: 8),
            action: SnackBarAction(label: t('Göster'), onPressed: () => takiptenGoster(c)),
          ));
        } else if (bulunan == null) {
          havadakiler.remove(c);
        }
      } catch (_) {}
      await Future.delayed(const Duration(seconds: 1));
    }
    takipCalisiyor = false;
  }

  void takiptenGoster(String c) {
    final u = takipSonuc[c];
    if (u == null) return;
    setState(() => sekme = 0);
    ucagiSec(u, tasi: true);
  }

  // ================== MSFS ==================
  Future<void> msfsBaslat() async {
    final prefs = await SharedPreferences.getInstance();
    final kayitli = prefs.getString('msfs_ip');
    if (kayitli != null && mounted) {
      setState(() => msfsIp = kayitli);
      ipCtrl.text = kayitli;
    }
    kesifBaslat();
    msfsZamanlayici = Timer.periodic(const Duration(seconds: 1), (_) => msfsSor());
  }

  // Bilgisayardaki EXE'nin "ben buradayım" sinyalini dinler
  Future<void> kesifBaslat() async {
    try {
      kesifSoket = await RawDatagramSocket.bind(InternetAddress.anyIPv4, 8766, reuseAddress: true);
      kesifSoket!.listen((olay) {
        if (olay != RawSocketEvent.read) return;
        final d = kesifSoket?.receive();
        if (d == null) return;
        try {
          final j = jsonDecode(utf8.decode(d.data));
          if (j is! Map || j['app'] != 'arif-eser-ucak-takip') return;
          final ip = d.address.address;
          final port = (j['port'] as num?)?.toInt() ?? 8765;
          if (!mounted) return;
          if (ip != msfsIp || port != msfsPort || !msfsOtomatik) {
            setState(() {
              msfsIp = ip;
              msfsPort = port;
              msfsOtomatik = true;
            });
            ipCtrl.text = ip;
            SharedPreferences.getInstance().then((p) => p.setString('msfs_ip', ip));
          }
        } catch (_) {}
      });
    } catch (_) {}
  }

  Future<void> msfsSor() async {
    if (msfsIp == null || msfsSoruyor) return;
    msfsSoruyor = true;
    try {
      final r = await http
          .get(Uri.parse('http://$msfsIp:$msfsPort/msfs'))
          .timeout(const Duration(seconds: 2));
      final j = jsonDecode(utf8.decode(r.bodyBytes)) as Map<String, dynamic>;
      final u = j['ucak'];
      if (!mounted) return;
      final veri = u is Map<String, dynamic> ? u : null;
      setState(() {
        msfsBilgisayar = true;
        msfsVeri = veri;
        if (veri != null) {
          final p = LatLng((veri['lat'] as num).toDouble(), (veri['lon'] as num).toDouble());
          if (msfsIz.isEmpty || msfsIz.last != p) {
            msfsIz.add(p);
            if (msfsIz.length > 2000) msfsIz.removeAt(0);
          }
        }
      });
      if (veri != null && ucagimiTakip && sekme == 0) {
        harita.move(LatLng((veri['lat'] as num).toDouble(), (veri['lon'] as num).toDouble()),
            harita.camera.zoom);
      }
    } catch (_) {
      if (mounted) {
        setState(() {
          msfsBilgisayar = false;
          msfsVeri = null;
        });
      }
    } finally {
      msfsSoruyor = false;
    }
  }

  void ipKaydet() {
    final ip = ipCtrl.text.trim();
    if (ip.isEmpty) return;
    FocusScope.of(context).unfocus();
    setState(() {
      msfsIp = ip;
      msfsOtomatik = false;
    });
    SharedPreferences.getInstance().then((p) => p.setString('msfs_ip', ip));
    mesaj('${t('Adres kaydedildi')}: $ip');
  }

  void ucagimaGit() {
    final v = msfsVeri;
    if (v == null) return;
    setState(() {
      sekme = 0;
      ucagimiTakip = true;
    });
    harita.move(LatLng((v['lat'] as num).toDouble(), (v['lon'] as num).toDouble()), 9);
    haritaOynadi();
  }

  // ================== CHART ==================
  Future<Directory> chartKlasoru() async {
    final d = await getApplicationDocumentsDirectory();
    final k = Directory('${d.path}/chartlar');
    if (!k.existsSync()) k.createSync(recursive: true);
    return k;
  }

  Future<void> chartAc() async {
    final icao = chartCtrl.text.trim().toUpperCase();
    if (icao.length < 3) return;
    FocusScope.of(context).unfocus();
    setState(() {
      chartIcao = icao;
      chartGirdiler = [];
      chartFiltre = 'Tümü';
      chartYukleniyor = true;
      chartDurum = t('Chart listesi hazırlanıyor...');
    });
    try {
      if (icao.startsWith('LT') && icao.length == 4) {
        chartGirdiler = [
          ChartGirdi('AIP AD 2 $icao (${t('tüm sayfalar')})',
              'https://www.dhmi.gov.tr/AIPDocuments/LT_AD_2_${icao}_en.pdf', 'tr_$icao.pdf', true),
        ];
        chartKaynak = 'DHMİ AIP Türkiye';
      } else {
        final dongu = airacDongusu();
        final klasor = await chartKlasoru();
        final dizin = File('${klasor.path}/faa_$dongu.xml');
        if (!dizin.existsSync()) {
          setState(() => chartDurum = t('FAA chart dizini indiriliyor (yaklaşık 16 MB, sadece ilk seferde)...'));
          final r = await http
              .get(Uri.parse('https://aeronav.faa.gov/d-tpp/$dongu/xml_data/d-tpp_Metafile.xml'),
                  headers: tarayici)
              .timeout(const Duration(minutes: 3));
          if (r.statusCode != 200) throw '${t('FAA dizini indirilemedi')} (${r.statusCode}).';
          await dizin.writeAsBytes(r.bodyBytes);
        }
        setState(() => chartDurum = t('Chartlar ayıklanıyor...'));
        final ham = await compute(faaAyikla, (dizin.path, icao));
        if (ham.isEmpty) {
          throw '$icao: ${t('ücretsiz chart bulunamadı. Şimdilik Türkiye (LT..) ve ABD destekleniyor.')}';
        }
        ham.sort((a, b) {
          final s = (faaSira[a[0]] ?? 9).compareTo(faaSira[b[0]] ?? 9);
          return s != 0 ? s : a[1].compareTo(b[1]);
        });
        chartGirdiler = [
          for (final h in ham)
            ChartGirdi('[${h[0]}] ${h[1]}', 'https://aeronav.faa.gov/d-tpp/$dongu/${h[2]}', 'faa_${dongu}_${h[2]}',
                false),
        ];
        chartKaynak = 'FAA d-TPP · AIRAC $dongu';
      }
      if (!mounted) return;
      setState(() {
        chartYukleniyor = false;
        chartDurum = '$chartKaynak · ${chartGirdiler.length} chart';
      });
      if (chartGirdiler.length == 1) chartGoster(chartGirdiler.first);
    } catch (e) {
      if (!mounted) return;
      setState(() {
        chartYukleniyor = false;
        chartDurum = e is String ? e : '${t('Hata')}: $e';
      });
    }
  }

  Future<void> chartGoster(ChartGirdi g, {bool zorla = false}) async {
    try {
      final klasor = await chartKlasoru();
      final dosya = File('${klasor.path}/${g.dosya}');
      final eski = g.tazele &&
          dosya.existsSync() &&
          DateTime.now().difference(dosya.lastModifiedSync()).inDays > 28;
      if (!dosya.existsSync() || eski || zorla) {
        if (mounted) setState(() => chartDurum = '${t('İndiriliyor')}: ${g.ad}');
        try {
          final r = await http.get(Uri.parse(g.url), headers: tarayici).timeout(const Duration(minutes: 2));
          if (r.statusCode == 404) throw t('Dosya bulunamadı (404).');
          if (r.statusCode != 200) throw '${t('İndirilemedi')} (${r.statusCode}).';
          final b = r.bodyBytes;
          if (b.length < 4 || String.fromCharCodes(b.sublist(0, 4)) != '%PDF') throw t('Gelen dosya PDF değil.');
          await dosya.writeAsBytes(b);
        } catch (e) {
          if (!dosya.existsSync()) rethrow; // internet yoksa eski kayıt kullanılır
        }
      }
      if (!mounted) return;
      setState(() => chartDurum = '$chartKaynak · ${chartGirdiler.length} chart');
      Navigator.of(context).push(MaterialPageRoute(
        builder: (_) => ChartGoruntuleyici(yol: dosya.path, baslik: '$chartIcao · ${g.ad}'),
      ));
    } catch (e) {
      if (mounted) setState(() => chartDurum = e is String ? e : '${t('Hata')}: $e');
    }
  }

  // ================== AYARLAR / FİLTRE ==================
  Future<void> ayarlariYukle() async {
    final p = await SharedPreferences.getInstance();
    if (!mounted) return;
    setState(() {
      final d = p.getString('dil');
      if (d != null && diller.containsKey(d)) {
        dil = d;
      } else {
        // İlk açılış: telefonun diline göre (Türkçe, Almanca, Rusça; diğerleri İngilizce)
        final yerel = Platform.localeName.toLowerCase();
        dil = yerel.startsWith('tr')
            ? 'tr'
            : yerel.startsWith('de')
                ? 'de'
                : yerel.startsWith('ru')
                    ? 'ru'
                    : 'en';
      }
      filtreHavayollari = p.getStringList('filtre_havayolu') ?? [];
      filtreIrtifa = p.getInt('filtre_irtifa') ?? 0;
      filtreYerGizle = p.getBool('filtre_yer') ?? false;
    });
    filtreCtrl.text = filtreHavayollari.join(', ');
    setState(() => arkaPlanBildirim = p.getBool('arka_plan_bildirim') ?? true);
    arkaPlanAyarla(arkaPlanBildirim);
  }

  Future<void> arkaPlanAyarla(bool acik) async {
    try {
      if (acik) {
        await bildirimHazirla();
        await bildirimler
            .resolvePlatformSpecificImplementation<fln.AndroidFlutterLocalNotificationsPlugin>()
            ?.requestNotificationsPermission();
        await wm.Workmanager().registerPeriodicTask(
          guncellemeGorevi,
          guncellemeGorevi,
          frequency: const Duration(hours: 3),
          constraints: wm.Constraints(networkType: wm.NetworkType.connected),
          existingWorkPolicy: wm.ExistingPeriodicWorkPolicy.keep,
        );
      } else {
        await wm.Workmanager().cancelByUniqueName(guncellemeGorevi);
      }
    } catch (_) {}
  }

  Future<void> arkaPlanDegisti(bool acik) async {
    setState(() => arkaPlanBildirim = acik);
    final p = await SharedPreferences.getInstance();
    await p.setBool('arka_plan_bildirim', acik);
    await arkaPlanAyarla(acik);
  }

  Future<void> filtreKaydet() async {
    final p = await SharedPreferences.getInstance();
    await p.setStringList('filtre_havayolu', filtreHavayollari);
    await p.setInt('filtre_irtifa', filtreIrtifa);
    await p.setBool('filtre_yer', filtreYerGizle);
  }

  void filtreHavayoluUygula(String metin) {
    setState(() => filtreHavayollari = metin
        .toUpperCase()
        .replaceAll(' ', ',')
        .split(',')
        .map((x) => x.trim())
        .where((x) => x.isNotEmpty)
        .toList());
    filtreKaydet();
  }

  bool filtredenGecer(Ucak u) {
    if (u.hex == seciliHex) return true;
    if (filtreYerGizle && u.irtifa == 'ground') return false;
    if (filtreIrtifa > 0) {
      final a = u.irtifa;
      if (a is! num || a < filtreIrtifa) return false;
    }
    if (filtreHavayollari.isNotEmpty) {
      final c = u.cagri.toUpperCase();
      if (!filtreHavayollari.any((h) => c.startsWith(h))) return false;
    }
    return true;
  }

  Future<void> dilDegistir(String kod) async {
    setState(() => dil = kod);
    final p = await SharedPreferences.getInstance();
    await p.setString('dil', kod);
  }

  void yakinlastir(double fark) {
    final c = harita.camera;
    harita.move(c.center, (c.zoom + fark).clamp(2.0, 18.0).toDouble());
    haritaOynadi();
  }

  // ================== HAVALİMANLARI ==================
  Future<void> havalimanlariniYukle() async {
    if (hvYukleniyor) return;
    hvYukleniyor = true;
    try {
      final d = await getApplicationDocumentsDirectory();
      final dosya = File('${d.path}/havalimanlari.csv');
      final eski = dosya.existsSync() && DateTime.now().difference(dosya.lastModifiedSync()).inDays > 30;
      if (!dosya.existsSync() || eski) {
        if (mounted) setState(() => hvDurum = t('Havalimanı listesi indiriliyor (yaklaşık 12 MB, ayda bir)...'));
        try {
          final r = await http
              .get(Uri.parse('https://davidmegginson.github.io/ourairports-data/airports.csv'), headers: tarayici)
              .timeout(const Duration(minutes: 3));
          if (r.statusCode != 200 || r.bodyBytes.length < 100000) throw 'hata';
          final gecici = File('${dosya.path}.yeni');
          await gecici.writeAsBytes(r.bodyBytes);
          await gecici.rename(dosya.path);
        } catch (_) {
          if (!dosya.existsSync()) rethrow; // hiç liste yoksa hata; varsa eskisiyle devam
        }
      }
      if (mounted) setState(() => hvDurum = t('Havalimanı listesi hazırlanıyor...'));
      final liste = await compute(havalimaniAyikla, dosya.path);
      if (!mounted) return;
      setState(() {
        havalimanlari = liste;
        tarifeliler = liste.where((a) => a.tarifeli && a.tip != 'small_airport').toList();
        hvDurum = '';
      });
    } catch (_) {
      if (mounted) setState(() => hvDurum = t('Havalimanı listesi indirilemedi. İnternet bağlantını kontrol et.'));
    } finally {
      hvYukleniyor = false;
    }
  }

  List<Havalimani> havalimaniAra(String metin) {
    final q = sade(metin.trim());
    if (q.length < 2) return [];
    final tam = <Havalimani>[], bas = <Havalimani>[], icinde = <Havalimani>[];
    for (final a in havalimanlari) {
      final icao = a.icao.toLowerCase(), iata = a.iata.toLowerCase();
      if (q == icao || q == iata) {
        tam.add(a);
      } else if (icao.startsWith(q)) {
        bas.add(a);
      } else if (icinde.length < 200 && a.araMetni.contains(q)) {
        icinde.add(a);
      }
    }
    int sira(Havalimani a) => a.tip == 'large_airport' ? 0 : (a.tip == 'medium_airport' ? 1 : 2);
    for (final l in [tam, bas, icinde]) {
      l.sort((x, y) => sira(x).compareTo(sira(y)));
    }
    return [...tam, ...bas, ...icinde].take(40).toList();
  }

  Future<Map<String, dynamic>?> metarAl(String icao) {
    final eski = metarIstekleri[icao];
    if (eski != null && DateTime.now().difference(eski.$1).inMinutes < 10) return eski.$2;
    final Future<Map<String, dynamic>?> f = () async {
      try {
        final r = await http
            .get(Uri.parse('https://aviationweather.gov/api/data/metar?ids=$icao&format=json'), headers: tarayici)
            .timeout(const Duration(seconds: 15));
        if (r.statusCode == 204 || r.body.trim().isEmpty) return null;
        if (r.statusCode != 200) throw 'hata';
        final j = jsonDecode(r.body);
        return (j is List && j.isNotEmpty && j.first is Map) ? Map<String, dynamic>.from(j.first as Map) : null;
      } catch (_) {
        metarIstekleri.remove(icao);
        rethrow;
      }
    }();
    metarIstekleri[icao] = (DateTime.now(), f);
    return f;
  }

  Future<Map<String, String>?> fotoAl(String hex) {
    return fotoIstekleri.putIfAbsent(hex, () async {
      try {
        final r = await http
            .get(Uri.parse('https://api.planespotters.net/pub/photos/hex/$hex'), headers: tarayici)
            .timeout(const Duration(seconds: 10));
        if (r.statusCode != 200) return null;
        final j = jsonDecode(r.body);
        final fotolar = j is Map ? j['photos'] : null;
        if (fotolar is! List || fotolar.isEmpty || fotolar.first is! Map) return null;
        final f0 = fotolar.first as Map;
        final buyuk = f0['thumbnail_large'] ?? f0['thumbnail'];
        final src = buyuk is Map ? buyuk['src']?.toString() : null;
        if (src == null) return null;
        return {'src': src, 'kim': (f0['photographer'] ?? '').toString()};
      } catch (_) {
        fotoIstekleri.remove(hex);
        return null;
      }
    });
  }

  // ================== GÜNCELLEME ==================
  Future<void> guncellemeKontrol({bool elle = false}) async {
    if (githubDepo.isEmpty) {
      setState(() => guncellemeDurum = t('Güncelleme adresi henüz ayarlanmamış.'));
      if (elle) mesaj(guncellemeDurum);
      return;
    }
    setState(() => guncellemeDurum = t('Kontrol ediliyor...'));
    try {
      final r = await http.get(Uri.parse('https://api.github.com/repos/$githubDepo/releases/latest'),
          headers: {...tarayici, 'Accept': 'application/vnd.github+json'}).timeout(const Duration(seconds: 15));
      if (r.statusCode == 404) throw t('Henüz yayınlanmış bir sürüm yok.');
      if (r.statusCode != 200) throw '${t('Sunucu hatası')} (${r.statusCode})';
      final j = jsonDecode(r.body) as Map<String, dynamic>;
      Map? apk;
      for (final a in (j['assets'] as List?) ?? []) {
        if (a is Map && (a['name'] ?? '').toString().toLowerCase().endsWith('.apk')) {
          apk = a;
          break;
        }
      }
      final yeni = (j['tag_name'] ?? '').toString();
      if (!mounted) return;
      if (dahaYeni(yeni, surum)) {
        setState(() {
          guncelleme = {
            'surum': yeni,
            'notlar': (j['body'] ?? '').toString().trim(),
            'url': apk?['browser_download_url']?.toString(),
            'boyut': apk?['size'],
          };
          guncellemeDurum = '${t('Yeni sürüm var')}: $yeni';
        });
        guncellemePenceresi();
      } else {
        setState(() => guncellemeDurum = t('En güncel sürümü kullanıyorsun ✓'));
        if (elle) mesaj(t('En güncel sürümü kullanıyorsun.'));
      }
    } catch (e) {
      if (!mounted) return;
      setState(() => guncellemeDurum = '${t('Kontrol edilemedi')}: ${e is String ? e : t('bağlantı hatası')}');
      if (elle) mesaj(guncellemeDurum);
    }
  }

  void guncellemePenceresi() {
    final g = guncelleme;
    if (g == null || guncellemeDialogAcik || !mounted) return;
    guncellemeDialogAcik = true;
    SharedPreferences.getInstance().then((p) => p.setString('bildirilen_surum', (g['surum'] ?? '').toString()));
    showDialog(
      context: context,
      builder: (ctx) => StatefulBuilder(builder: (ctx, yenile) {
        dialogYenile = yenile;
        final notlar = (g['notlar'] ?? '').toString();
        return AlertDialog(
          backgroundColor: panel,
          titlePadding: const EdgeInsets.fromLTRB(20, 12, 8, 0),
          title: Row(children: [
            const Icon(Icons.system_update, color: vurgu),
            const SizedBox(width: 10),
            Expanded(child: Text(t('Yeni güncelleme var!'), style: const TextStyle(fontWeight: FontWeight.bold))),
            IconButton(icon: const Icon(Icons.close), onPressed: () => Navigator.pop(ctx)),
          ]),
          content: SingleChildScrollView(
            child: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.start, children: [
              Text('$surum  →  ${g['surum']}',
                  style: const TextStyle(fontSize: 18, fontWeight: FontWeight.bold, color: vurgu)),
              const SizedBox(height: 12),
              Text(t('YENİLİKLER'), style: baslikStil),
              const SizedBox(height: 4),
              Text(notlar.isEmpty ? t('Bu sürüm için not yazılmamış.') : notlar),
              if (indiriliyor || inisDurum.isNotEmpty) ...[
                const SizedBox(height: 14),
                if (indiriliyor) LinearProgressIndicator(value: inisOrani, color: vurgu),
                const SizedBox(height: 6),
                Text(inisDurum, style: const TextStyle(color: soluk, fontSize: 12)),
              ],
            ]),
          ),
          actions: [
            SizedBox(
              width: double.infinity,
              child: FilledButton.icon(
                style: FilledButton.styleFrom(
                    backgroundColor: vurgu, foregroundColor: Colors.black, minimumSize: const Size(0, 48)),
                icon: const Icon(Icons.download),
                label: Text(indiriliyor ? t('İndiriliyor...') : t('Şimdi güncelle')),
                onPressed: indiriliyor ? null : guncellemeyiIndir,
              ),
            ),
          ],
        );
      }),
    ).then((_) {
      guncellemeDialogAcik = false;
      dialogYenile = null;
    });
  }

  Future<void> guncellemeyiIndir() async {
    final g = guncelleme;
    if (g == null || indiriliyor) return;
    final url = g['url'] as String?;
    void ciz() {
      if (mounted) setState(() {});
      final y = dialogYenile;
      if (guncellemeDialogAcik && y != null) y(() {});
    }

    if (url == null) {
      inisDurum = t('Bu sürümde APK dosyası yok.');
      ciz();
      return;
    }
    indiriliyor = true;
    inisOrani = null;
    inisDurum = t('İndiriliyor...');
    ciz();
    final istemci = http.Client();
    try {
      final istek = http.Request('GET', Uri.parse(url))..headers.addAll(tarayici);
      final yanit = await istemci.send(istek).timeout(const Duration(seconds: 30));
      if (yanit.statusCode != 200) throw '${t('İndirilemedi')} (${yanit.statusCode})';
      final toplam = yanit.contentLength ?? (g['boyut'] as num?)?.toInt() ?? 0;
      final klasor = await getTemporaryDirectory();
      final dosya = File('${klasor.path}/guncelleme.apk');
      final yazici = dosya.openWrite();
      var inen = 0;
      var son = DateTime(2000);
      await for (final parca in yanit.stream) {
        yazici.add(parca);
        inen += parca.length;
        if (toplam > 0 && DateTime.now().difference(son).inMilliseconds > 150) {
          son = DateTime.now();
          inisOrani = inen / toplam;
          inisDurum = '${t('İndiriliyor')}  %${(inen * 100 / toplam).round()}';
          ciz();
        }
      }
      await yazici.close();
      if (toplam > 0 && inen < toplam) throw t('İndirme yarım kaldı.');
      inisOrani = 1;
      inisDurum = t('Kurulum ekranı açılıyor... Açılan pencerede "Güncelle"ye bas.');
      ciz();
      final sonuc = await OpenFilex.open(dosya.path, type: 'application/vnd.android.package-archive');
      if (sonuc.type != ResultType.done) inisDurum = '${t('Kurulum açılamadı')}: ${sonuc.message}';
    } catch (e) {
      inisDurum = '${t('İndirilemedi')}: ${e is String ? e : t('bağlantı hatası')}';
    } finally {
      istemci.close();
      indiriliyor = false;
      ciz();
    }
  }

  // ================== ALT PENCERELER ==================
  Widget tutamac() => Center(
        child: Container(
          width: 40,
          height: 4,
          decoration: BoxDecoration(color: soluk, borderRadius: BorderRadius.circular(2)),
        ),
      );

  String hvYazi(dynamic h) {
    if (h is! Map) return '?';
    final kod = (h['icao_code'] ?? h['iata_code'] ?? '?').toString();
    final sehir = (h['municipality'] ?? h['name'] ?? '').toString();
    return '$kod $sehir'.trim();
  }

  // Çağrı kodundan kalkış ve varış havalimanını bulur (adsbdb, ücretsiz)
  Future<Map<String, dynamic>?> rotaAl(String cagri) {
    return rotaIstekleri.putIfAbsent(cagri, () async {
      try {
        final c = await http
            .get(Uri.parse('https://api.adsbdb.com/v0/callsign/$cagri'), headers: tarayici)
            .timeout(const Duration(seconds: 10));
        Map<String, dynamic>? bilgi;
        if (c.statusCode == 200) {
          final j = jsonDecode(c.body);
          final r = j is Map ? j['response'] : null;
          final f = r is Map ? r['flightroute'] : null;
          if (f is Map) {
            LatLng? konum(dynamic h) {
              if (h is! Map) return null;
              final la = h['latitude'], lo = h['longitude'];
              return (la is num && lo is num) ? LatLng(la.toDouble(), lo.toDouble()) : null;
            }

            String kod(dynamic h) => h is Map ? (h['icao_code'] ?? h['iata_code'] ?? '').toString() : '';
            bilgi = {
              'yazi': '🛫 ${hvYazi(f['origin'])}   →   🛬 ${hvYazi(f['destination'])}',
              'o': konum(f['origin']),
              'd': konum(f['destination']),
              'oKod': kod(f['origin']),
              'dKod': kod(f['destination']),
            };
          }
        }
        rotaSonuc[cagri] = bilgi;
        if (mounted) setState(() {});
        return bilgi;
      } catch (_) {
        rotaIstekleri.remove(cagri); // bağlantı hatası: sonra tekrar denensin
        rethrow;
      }
    });
  }

  Widget rotaSatiri(String cagri) {
    final c = cagri.trim().toUpperCase();
    Widget kutu(String yazi) => Container(
          width: double.infinity,
          margin: const EdgeInsets.only(top: 12),
          padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
          decoration: BoxDecoration(color: kart, borderRadius: BorderRadius.circular(10)),
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Text(t('ROTA'), style: baslikStil),
            const SizedBox(height: 4),
            Text(yazi, style: const TextStyle(fontSize: 15, fontWeight: FontWeight.bold)),
          ]),
        );
    if (c.isEmpty) return kutu(t('Rota bilinmiyor (çağrı kodu yok)'));
    return FutureBuilder<Map<String, dynamic>?>(
      future: rotaAl(c),
      builder: (ctx, s) {
        if (s.connectionState != ConnectionState.done) return kutu(t('Rota aranıyor...'));
        if (s.hasError) return kutu(t('Rota alınamadı (bağlantı)'));
        return kutu((s.data?['yazi'] as String?) ?? t('Rota bilinmiyor'));
      },
    );
  }

  void bilgiGoster(Ucak u) {
    showModalBottomSheet(
      context: context,
      isScrollControlled: true,
      useSafeArea: true,
      backgroundColor: panel,
      shape: const RoundedRectangleBorder(borderRadius: BorderRadius.vertical(top: Radius.circular(20))),
      builder: (ctx) => SafeArea(
        child: SingleChildScrollView(
          padding: const EdgeInsets.fromLTRB(20, 16, 20, 20),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              tutamac(),
              const SizedBox(height: 16),
              Text(u.cagri.isEmpty ? t('Çağrı kodu yok') : u.cagri,
                  style: const TextStyle(fontSize: 28, fontWeight: FontWeight.bold, color: vurgu)),
              Text(
                u.ulke.isNotEmpty
                    ? '${u.ulke}  ·  ${t('OpenSky verisi')}'
                    : '${u.tip.isEmpty ? '?' : u.tip}  ·  ${u.tescil.isEmpty ? '?' : u.tescil}',
                style: const TextStyle(color: soluk, fontSize: 14),
              ),
              fotoKutusu(u.hex),
              rotaSatiri(u.cagri),
              const SizedBox(height: 12),
              Row(children: [
                hucre(t('İRTİFA'), u.irtifaYazi),
                hucre(t('YER HIZI'), u.hiz == null ? '—' : '${u.hiz!.round()} kt'),
              ]),
              Row(children: [
                hucre(t('YÖN'), '${u.yon.round()}°'),
                hucre(t('DİKEY HIZ'), u.dikey == null ? '—' : '${u.dikey! > 0 ? '+' : ''}${binlik(u.dikey!)} ${t('ft/dk')}'),
              ]),
              Row(children: [
                hucre('SQUAWK', u.squawk.isEmpty ? '—' : u.squawk),
                hucre('HEX', u.hex.toUpperCase()),
              ]),
              const SizedBox(height: 12),
              Row(children: [
                Expanded(
                  child: FilledButton.icon(
                    style: FilledButton.styleFrom(backgroundColor: vurgu, foregroundColor: Colors.black),
                    icon: const Icon(Icons.star),
                    label: Text(t('Takibe ekle')),
                    onPressed: u.cagri.isEmpty
                        ? null
                        : () {
                            takipEkle(u.cagri);
                            Navigator.pop(ctx);
                            mesaj('${u.cagri} takip listesine eklendi.');
                          },
                  ),
                ),
                const SizedBox(width: 8),
                Expanded(
                  child: OutlinedButton.icon(
                    icon: const Icon(Icons.close),
                    label: Text(t('Seçimi kaldır')),
                    onPressed: () {
                      secimiKaldir();
                      Navigator.pop(ctx);
                    },
                  ),
                ),
              ]),
            ],
          ),
        ),
      ),
    );
  }

  Widget hucre(String baslik, String deger) {
    return Expanded(
      child: Container(
        margin: const EdgeInsets.all(4),
        padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
        decoration: BoxDecoration(color: kart, borderRadius: BorderRadius.circular(10)),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Text(baslik, style: baslikStil),
          const SizedBox(height: 2),
          Text(deger,
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
              style: const TextStyle(fontSize: 17, fontWeight: FontWeight.bold)),
        ]),
      ),
    );
  }

  void modSec() {
    showModalBottomSheet(
      context: context,
      isScrollControlled: true,
      useSafeArea: true,
      backgroundColor: panel,
      shape: const RoundedRectangleBorder(borderRadius: BorderRadius.vertical(top: Radius.circular(20))),
      builder: (ctx) => StatefulBuilder(builder: (ctx, yenile) {
        void degistir(VoidCallback f) {
          setState(f);
          yenile(() {});
          filtreKaydet();
        }

        return SafeArea(
          child: SingleChildScrollView(
            padding: EdgeInsets.fromLTRB(20, 16, 20, 20 + MediaQuery.of(ctx).viewInsets.bottom),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                tutamac(),
                const SizedBox(height: 16),
                Text(t('HARİTA'), style: baslikStil),
                const SizedBox(height: 8),
                Wrap(spacing: 8, children: [
                  for (final m in haritaModlari.keys)
                    ChoiceChip(
                      label: Text(t(m)),
                      selected: m == mod,
                      selectedColor: vurgu,
                      labelStyle: TextStyle(color: m == mod ? Colors.black : null, fontWeight: FontWeight.bold),
                      onSelected: (_) {
                        setState(() => mod = m);
                        Navigator.pop(ctx);
                      },
                    ),
                ]),
                const SizedBox(height: 20),
                Text(t('FİLTRE'), style: baslikStil),
                const SizedBox(height: 8),
                TextField(
                  controller: filtreCtrl,
                  textCapitalization: TextCapitalization.characters,
                  decoration: kutuStili(t('Havayolu kodu: THY, PGT, TKJ...')),
                  onSubmitted: (v) {
                    filtreHavayoluUygula(v);
                    yenile(() {});
                  },
                ),
                const SizedBox(height: 4),
                Text(t('THY = Türk Hava Yolları · PGT = Pegasus · TKJ = AJet · SXS = SunExpress'),
                    style: const TextStyle(color: soluk, fontSize: 12)),
                const SizedBox(height: 10),
                Wrap(spacing: 8, runSpacing: 4, children: [
                  for (final s in irtifaSecenekleri)
                    ChoiceChip(
                      label: Text(t(s.$2)),
                      selected: filtreIrtifa == s.$1,
                      selectedColor: vurgu,
                      labelStyle: TextStyle(
                          color: filtreIrtifa == s.$1 ? Colors.black : null, fontWeight: FontWeight.bold),
                      onSelected: (_) => degistir(() => filtreIrtifa = s.$1),
                    ),
                ]),
                SwitchListTile(
                  contentPadding: EdgeInsets.zero,
                  title: Text(t('Yerdekileri gizle')),
                  value: filtreYerGizle,
                  onChanged: (v) => degistir(() => filtreYerGizle = v),
                ),
                Row(children: [
                  FilledButton(
                    style: FilledButton.styleFrom(backgroundColor: vurgu, foregroundColor: Colors.black),
                    onPressed: () {
                      filtreHavayoluUygula(filtreCtrl.text);
                      FocusScope.of(ctx).unfocus();
                      yenile(() {});
                    },
                    child: Text(t('Uygula')),
                  ),
                  const SizedBox(width: 8),
                  OutlinedButton(
                    onPressed: () {
                      filtreCtrl.clear();
                      degistir(() {
                        filtreHavayollari = [];
                        filtreIrtifa = 0;
                        filtreYerGizle = false;
                      });
                    },
                    child: Text(t('Temizle')),
                  ),
                ]),
                const SizedBox(height: 20),
                Text(t('RENKLER'), style: baslikStil),
                const SizedBox(height: 8),
                for (final r in renkAciklama)
                  Padding(
                    padding: const EdgeInsets.symmetric(vertical: 3),
                    child: Row(children: [
                      Icon(Icons.flight, color: r.$1, size: 18),
                      const SizedBox(width: 10),
                      Text(t(r.$2)),
                    ]),
                  ),
              ],
            ),
          ),
        );
      }),
    );
  }

  Widget fotoKutusu(String hex) {
    if (hex.isEmpty || hex.startsWith('~')) return const SizedBox.shrink();
    return FutureBuilder<Map<String, String>?>(
      future: fotoAl(hex),
      builder: (ctx, s) {
        final f = s.data;
        if (f == null) return const SizedBox.shrink();
        final kim = f['kim'] ?? '';
        return Padding(
          padding: const EdgeInsets.only(top: 12),
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            ClipRRect(
              borderRadius: BorderRadius.circular(12),
              child: AspectRatio(
                aspectRatio: 3 / 2,
                child: Image.network(
                  f['src']!,
                  fit: BoxFit.cover,
                  headers: tarayici,
                  errorBuilder: (c, e, st) => Container(color: kart),
                ),
              ),
            ),
            const SizedBox(height: 4),
            Text('📷 ${kim.isEmpty ? '?' : kim}  ·  planespotters.net',
                style: const TextStyle(color: soluk, fontSize: 11)),
          ]),
        );
      },
    );
  }

  Widget metarKutusu(String icao) {
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
      decoration: BoxDecoration(color: kart, borderRadius: BorderRadius.circular(12)),
      child: FutureBuilder<Map<String, dynamic>?>(
        future: metarAl(icao),
        builder: (ctx, s) {
          final String ozet;
          var ham = '';
          if (s.connectionState != ConnectionState.done) {
            ozet = t('Yükleniyor...');
          } else if (s.hasError) {
            ozet = t('Hava durumu alınamadı (bağlantı).');
          } else if (s.data == null) {
            ozet = t('Bu havalimanı METAR yayınlamıyor.');
          } else {
            ozet = metarOzeti(s.data!);
            ham = (s.data!['rawOb'] ?? '').toString();
          }
          return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Text(t('HAVA DURUMU (METAR)'), style: baslikStil),
            const SizedBox(height: 4),
            Text(ozet.isEmpty ? '—' : ozet, style: const TextStyle(fontSize: 15, fontWeight: FontWeight.bold)),
            if (ham.isNotEmpty)
              Padding(
                padding: const EdgeInsets.only(top: 4),
                child: Text(ham, style: const TextStyle(color: soluk, fontSize: 11, fontFamily: 'monospace')),
              ),
          ]);
        },
      ),
    );
  }

  void havalimaniGoster(Havalimani a) {
    final yakindakiler = <(String, Ucak, double)>[];
    for (final u in ucaklar) {
      final km = kmArasi(a.lat, a.lon, u.lat, u.lon);
      if (km > 40) continue;
      final irt = u.irtifa;
      if (irt == 'ground') {
        yakindakiler.add(('yerde', u, km));
      } else if (irt is num && irt < 15000) {
        final d = u.dikey ?? 0;
        if (d > 300) {
          yakindakiler.add(('kalkan', u, km));
        } else if (d < -300) {
          yakindakiler.add(('inen', u, km));
        }
      }
    }
    yakindakiler.sort((x, y) => x.$3.compareTo(y.$3));
    final gruplar = [('kalkan', t('🛫 Kalkanlar')), ('inen', t('🛬 İnenler')), ('yerde', t('🅿 Yerde'))];
    showModalBottomSheet(
      context: context,
      isScrollControlled: true,
      useSafeArea: true,
      backgroundColor: panel,
      shape: const RoundedRectangleBorder(borderRadius: BorderRadius.vertical(top: Radius.circular(20))),
      builder: (ctx) => SafeArea(
        child: SingleChildScrollView(
          padding: const EdgeInsets.fromLTRB(20, 16, 20, 20),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              tutamac(),
              const SizedBox(height: 16),
              Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
                Text(a.kod, style: const TextStyle(fontSize: 30, fontWeight: FontWeight.bold, color: vurgu)),
                const SizedBox(width: 12),
                Expanded(
                  child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                    Text(a.ad, style: const TextStyle(fontSize: 16, fontWeight: FontWeight.bold)),
                    Text('${a.icao}  ·  ${a.sehir.isEmpty ? a.ulke : '${a.sehir}, ${a.ulke}'}',
                        style: const TextStyle(color: soluk)),
                  ]),
                ),
              ]),
              const SizedBox(height: 12),
              metarKutusu(a.icao),
              const SizedBox(height: 12),
              Row(children: [
                Expanded(
                  child: FilledButton.icon(
                    style: FilledButton.styleFrom(backgroundColor: vurgu, foregroundColor: Colors.black),
                    icon: const Icon(Icons.map),
                    label: Text(t('Haritada göster')),
                    onPressed: () {
                      Navigator.pop(ctx);
                      setState(() => sekme = 0);
                      harita.move(LatLng(a.lat, a.lon), 11);
                      haritaOynadi();
                    },
                  ),
                ),
                const SizedBox(width: 8),
                Expanded(
                  child: OutlinedButton.icon(
                    icon: const Icon(Icons.description_outlined),
                    label: Text(t('Chartlar')),
                    onPressed: () {
                      Navigator.pop(ctx);
                      chartCtrl.text = a.icao;
                      setState(() => sekme = 4);
                      chartAc();
                    },
                  ),
                ),
              ]),
              const SizedBox(height: 16),
              Text(t('ÇEVREDEKİ CANLI TRAFİK (40 km)'), style: baslikStil),
              for (final g in gruplar) ...[
                Padding(
                  padding: const EdgeInsets.only(top: 10, bottom: 2),
                  child: Text(g.$2, style: const TextStyle(fontWeight: FontWeight.bold)),
                ),
                if (!yakindakiler.any((y) => y.$1 == g.$1))
                  const Text('—', style: TextStyle(color: soluk))
                else
                  for (final y in yakindakiler.where((y) => y.$1 == g.$1).take(8))
                    ListTile(
                      dense: true,
                      contentPadding: EdgeInsets.zero,
                      title: Text(y.$2.cagri.isEmpty ? y.$2.hex.toUpperCase() : y.$2.cagri,
                          style: const TextStyle(fontWeight: FontWeight.bold)),
                      subtitle: Text('${y.$2.irtifaYazi}  ·  ${y.$3.round()} km'),
                      onTap: () {
                        Navigator.pop(ctx);
                        setState(() => sekme = 0);
                        ucagiSec(y.$2, tasi: true);
                      },
                    ),
              ],
              const SizedBox(height: 10),
              Text(t('Trafik, haritada o an yüklü uçaklardan hesaplanır. Boş görünüyorsa önce "Haritada göster"e bas.'),
                  style: const TextStyle(color: soluk, fontSize: 11)),
            ],
          ),
        ),
      ),
    );
  }

  Widget yuvarlakButon(IconData ikon, VoidCallback f, {Color renk = vurgu}) {
    return Material(
      color: panel.withValues(alpha: 0.92),
      borderRadius: BorderRadius.circular(14),
      child: InkWell(
        borderRadius: BorderRadius.circular(14),
        onTap: f,
        child: SizedBox(width: 48, height: 48, child: Icon(ikon, color: renk)),
      ),
    );
  }

  // ================== SAYFA: HARİTA ==================
  Widget haritaSayfasi() {
    final (url, maksZoom) = haritaModlari[mod]!;
    final seciliIz = seciliHex == null ? null : izler[seciliHex];
    final v = msfsVeri;
    final secili = seciliHex == null ? null : ucaklar.where((u) => u.hex == seciliHex).firstOrNull;
    final rota = secili == null ? null : rotaSonuc[secili.cagri.toUpperCase()];
    final rotaO = rota?['o'] as LatLng?;
    final rotaD = rota?['d'] as LatLng?;
    final rotaCizgileri = <Polyline>[];
    if (secili != null && rotaO != null && rotaD != null) {
      final nokta = LatLng(secili.lat, secili.lon);
      for (final p in parcala(buyukDaire(rotaO, nokta, 48))) {
        rotaCizgileri.add(Polyline(points: p, color: const Color(0xFF9AA4AF), strokeWidth: 2));
      }
      for (final p in parcala(buyukDaire(nokta, rotaD, 96))) {
        rotaCizgileri.add(Polyline(
            points: p, color: vurgu, strokeWidth: 2.5, pattern: StrokePattern.dashed(segments: const [12, 8])));
      }
    }
    final gizli = ucaklar.where((u) => !filtredenGecer(u)).length;
    return Stack(children: [
      FlutterMap(
        mapController: harita,
        options: MapOptions(
          initialCenter: const LatLng(40.128, 32.995), // Esenboğa
          initialZoom: 7,
          minZoom: 2,
          onPositionChanged: (camera, hasGesture) {
            if (hasGesture) {
              haritaOynadi();
              if (ucagimiTakip) setState(() => ucagimiTakip = false);
            }
          },
        ),
        children: [
          TileLayer(
            urlTemplate: url,
            maxNativeZoom: maksZoom,
            userAgentPackageName: 'com.example.ucak_takip_mobil',
          ),
          // Havalimanları (yakınlaştırınca görünür)
          Builder(builder: (context) {
            final cam = MapCamera.of(context);
            if (cam.zoom < 6 || tarifeliler.isEmpty) return const SizedBox.shrink();
            final b = cam.visibleBounds;
            final liste = <Havalimani>[];
            for (final a in tarifeliler) {
              if (!a.buyuk && cam.zoom < 8) continue;
              if (a.lat < b.south || a.lat > b.north || a.lon < b.west || a.lon > b.east) continue;
              liste.add(a);
              if (liste.length >= 300) break;
            }
            return MarkerLayer(markers: [
              for (final a in liste)
                Marker(
                  point: LatLng(a.lat, a.lon),
                  width: 24,
                  height: 24,
                  child: GestureDetector(
                    onTap: () => havalimaniGoster(a),
                    child: Center(
                      child: Container(
                        width: 12,
                        height: 12,
                        decoration: BoxDecoration(
                          color: const Color(0xFF1565C0),
                          shape: BoxShape.circle,
                          border: Border.all(color: Colors.white, width: 2),
                        ),
                      ),
                    ),
                  ),
                ),
            ]);
          }),
          if (rotaCizgileri.isNotEmpty) PolylineLayer(polylines: rotaCizgileri),
          if (seciliIz != null && seciliIz.length >= 2)
            PolylineLayer(polylines: [Polyline(points: seciliIz, color: seciliRenk, strokeWidth: 3)]),
          if (msfsIz.length >= 2)
            PolylineLayer(polylines: [Polyline(points: msfsIz, color: msfsRenk, strokeWidth: 3)]),
          MarkerLayer(markers: [
            if (rota != null && rotaO != null && rotaD != null)
              for (final e in [(rotaO, rota['oKod']), (rotaD, rota['dKod'])])
                Marker(
                  point: e.$1,
                  width: 64,
                  height: 22,
                  child: Center(
                    child: Container(
                      padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 2),
                      decoration: BoxDecoration(color: panel, borderRadius: BorderRadius.circular(6)),
                      child: Text((e.$2 ?? '').toString(),
                          style: const TextStyle(color: vurgu, fontSize: 11, fontWeight: FontWeight.bold)),
                    ),
                  ),
                ),
            for (final u in ucaklar)
              if (filtredenGecer(u))
              Marker(
                point: LatLng(u.lat, u.lon),
                width: 30,
                height: 30,
                child: GestureDetector(
                  onTap: () => ucagiSec(u),
                  child: Transform.rotate(
                    angle: u.yon * math.pi / 180,
                    child: Icon(Icons.flight,
                        size: 26,
                        color: u.hex == seciliHex ? seciliRenk : u.renk,
                        shadows: const [Shadow(blurRadius: 3, color: Colors.black)]),
                  ),
                ),
              ),
            if (v != null)
              Marker(
                point: LatLng((v['lat'] as num).toDouble(), (v['lon'] as num).toDouble()),
                width: 40,
                height: 40,
                child: GestureDetector(
                  onTap: () => setState(() => sekme = 2),
                  child: Transform.rotate(
                    angle: ((v['yon'] as num?) ?? 0).toDouble() * math.pi / 180,
                    child: const Icon(Icons.flight,
                        size: 34, color: msfsRenk, shadows: [Shadow(blurRadius: 4, color: Colors.black)]),
                  ),
                ),
              ),
          ]),
        ],
      ),

      // Üst: uygulama adı + sürüm, altında arama + katman butonu
      SafeArea(
        child: Padding(
          padding: const EdgeInsets.all(12),
          child: Column(mainAxisSize: MainAxisSize.min, children: [
          Container(
            padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 9),
            decoration: BoxDecoration(
              color: panel.withValues(alpha: 0.92),
              borderRadius: BorderRadius.circular(14),
            ),
            child: Row(children: [
              InkWell(
                onTap: () => iskele.currentState?.openDrawer(),
                borderRadius: BorderRadius.circular(8),
                child: Padding(
                  padding: const EdgeInsets.all(2),
                  child: Badge(
                    isLabelVisible: guncelleme != null,
                    smallSize: 9,
                    backgroundColor: yesil,
                    child: const Icon(Icons.menu, color: vurgu, size: 22),
                  ),
                ),
              ),
              const SizedBox(width: 10),
              Expanded(
                child: FittedBox(
                  fit: BoxFit.scaleDown,
                  alignment: Alignment.centerLeft,
                  child: Text.rich(TextSpan(children: [
                    const TextSpan(text: 'ARİF ESER ', style: TextStyle(fontSize: 16, fontWeight: FontWeight.bold)),
                    TextSpan(text: t('Uçak Takip Sistemi'), style: const TextStyle(fontSize: 16, color: soluk)),
                  ])),
                ),
              ),
              const SizedBox(width: 8),
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                decoration: BoxDecoration(
                  color: vurgu.withValues(alpha: 0.18),
                  borderRadius: BorderRadius.circular(8),
                ),
                child: const Text(surum,
                    style: TextStyle(fontSize: 12, color: vurgu, fontWeight: FontWeight.bold)),
              ),
            ]),
          ),
          const SizedBox(height: 10),
          Row(children: [
            Expanded(
              child: Container(
                height: 48,
                padding: const EdgeInsets.symmetric(horizontal: 12),
                decoration: BoxDecoration(
                  color: panel.withValues(alpha: 0.92),
                  borderRadius: BorderRadius.circular(14),
                ),
                child: Row(children: [
                  const Icon(Icons.flight, color: vurgu),
                  const SizedBox(width: 8),
                  Expanded(
                    child: TextField(
                      controller: aramaCtrl,
                      textInputAction: TextInputAction.search,
                      textCapitalization: TextCapitalization.characters,
                      onSubmitted: ara,
                      decoration: InputDecoration(
                        hintText: t('Uçuş veya tescil ara'),
                        border: InputBorder.none,
                        isDense: true,
                      ),
                    ),
                  ),
                ]),
              ),
            ),
            const SizedBox(width: 8),
            yuvarlakButon(Icons.layers, modSec),
          ]),
          ]),
        ),
      ),

      // Sağ alt: uçağım + yenile
      Positioned(
        right: 12,
        bottom: 16,
        child: Column(children: [
          yuvarlakButon(Icons.add, () => yakinlastir(1)),
          const SizedBox(height: 8),
          yuvarlakButon(Icons.remove, () => yakinlastir(-1)),
          const SizedBox(height: 16),
          if (v != null) ...[
            yuvarlakButon(ucagimiTakip ? Icons.gps_fixed : Icons.gps_not_fixed, () {
              if (ucagimiTakip) {
                setState(() => ucagimiTakip = false);
              } else {
                ucagimaGit();
              }
            }, renk: msfsRenk),
            const SizedBox(height: 8),
          ],
          yuvarlakButon(Icons.refresh, yukle),
        ]),
      ),

      // Sol alt: durum
      Positioned(
        left: 12,
        right: 72,
        bottom: 16,
        child: Container(
          padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 14),
          decoration: BoxDecoration(
            color: panel.withValues(alpha: 0.92),
            borderRadius: BorderRadius.circular(14),
          ),
          child: Text(gizli > 0 ? '$durum  ·  ${t('filtre')}: $gizli ${t('gizli')}' : durum,
              style: const TextStyle(color: soluk, fontSize: 12)),
        ),
      ),
    ]);
  }

  // ================== SAYFA: TAKİP ==================
  Widget takipKarti(String c) {
    final u = takipSonuc[c];
    final kontrol = takipKontrolEdildi.contains(c);
    final String yazi;
    final Color renk;
    if (!kontrol) {
      yazi = t('Kontrol ediliyor...');
      renk = soluk;
    } else if (u != null) {
      yazi = '● ${t('Havada')} · ${u.irtifaYazi} · ${t('haritada görmek için dokun')}';
      renk = yesil;
    } else {
      yazi = '○ ${t('Havada değil')}';
      renk = soluk;
    }
    return Card(
      color: kart,
      margin: const EdgeInsets.only(bottom: 8),
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
      child: ListTile(
        title: Text(c, style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 17)),
        subtitle: Text(yazi, style: TextStyle(color: renk)),
        onTap: u == null ? null : () => takiptenGoster(c),
        trailing: IconButton(
          icon: const Icon(Icons.delete_outline, color: soluk),
          onPressed: () => takipSil(c),
        ),
      ),
    );
  }

  Widget takipSayfasi() {
    return SafeArea(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Text(t('Takip Listesi'), style: const TextStyle(fontSize: 26, fontWeight: FontWeight.bold)),
          const SizedBox(height: 4),
          Text(t('Çağrı kodu ekle. Uçak havalanınca haber verilir.'), style: const TextStyle(color: soluk)),
          const SizedBox(height: 16),
          Row(children: [
            Expanded(
              child: TextField(
                controller: takipCtrl,
                textCapitalization: TextCapitalization.characters,
                decoration: kutuStili(t('Çağrı kodu yaz')),
                onSubmitted: (v) {
                  takipEkle(v);
                  takipCtrl.clear();
                },
              ),
            ),
            const SizedBox(width: 8),
            kareButon(Icons.add, () {
              takipEkle(takipCtrl.text);
              takipCtrl.clear();
            }),
          ]),
          const SizedBox(height: 16),
          Expanded(
            child: takipListesi.isEmpty
                ? Center(child: Text(t('Liste boş.'), style: const TextStyle(color: soluk)))
                : ListView(children: [for (final c in takipListesi) takipKarti(c)]),
          ),
        ]),
      ),
    );
  }

  InputDecoration kutuStili(String ipucu) => InputDecoration(
        hintText: ipucu,
        filled: true,
        fillColor: kart,
        border: OutlineInputBorder(borderRadius: BorderRadius.circular(12), borderSide: BorderSide.none),
      );

  Widget kareButon(IconData ikon, VoidCallback f) => FilledButton(
        style: FilledButton.styleFrom(
          backgroundColor: vurgu,
          foregroundColor: Colors.black,
          minimumSize: const Size(56, 56),
          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
        ),
        onPressed: f,
        child: Icon(ikon),
      );

  // ================== SAYFA: MSFS ==================
  Widget msfsSayfasi() {
    final v = msfsVeri;
    String metin(String k) => (v?[k] ?? '').toString();
    num? sayiAl(String k) => v?[k] as num?;

    final baslik = v == null ? '—' : (metin('atc_id').isEmpty ? t('Uçağım') : metin('atc_id'));
    final sefer = [metin('havayolu'), metin('sefer')].where((x) => x.isNotEmpty).join(' ');
    final altSatir = v == null
        ? t('Simülatörde bir uçuş başlatınca bilgiler burada görünecek.')
        : [sefer, metin('model')].where((x) => x.isNotEmpty).join('  ·  ');

    final String baglantiYazi;
    final Color baglantiRenk;
    if (msfsIp == null) {
      baglantiYazi = t('Bilgisayar aranıyor... EXE açık mı, aynı Wi-Fi\'de misin?');
      baglantiRenk = soluk;
    } else if (!msfsBilgisayar) {
      baglantiYazi = '${t('Bilgisayara ulaşılamıyor')} ($msfsIp). ${t('EXE açık mı?')}';
      baglantiRenk = const Color(0xFFFB8C00);
    } else if (v == null) {
      baglantiYazi = t('Bilgisayara bağlı ✓ · Simülatör kapalı ya da uçuş başlamadı');
      baglantiRenk = soluk;
    } else {
      baglantiYazi = '${t('Bağlı ✓')} · ${v['yerde'] == true ? t('Yerde') : t('Havada')}';
      baglantiRenk = yesil;
    }

    final alt = sayiAl('alt');
    final ias = sayiAl('ias');
    final hiz = sayiAl('hiz');
    final yon = sayiAl('yon');
    final dikey = sayiAl('dikey');

    return SafeArea(
      child: ListView(padding: const EdgeInsets.all(16), children: [
        const Text('MSFS', style: TextStyle(fontSize: 26, fontWeight: FontWeight.bold)),
        const SizedBox(height: 4),
        Text(t('Bilgisayardaki EXE üzerinden simülatördeki uçağın.'), style: const TextStyle(color: soluk)),
        const SizedBox(height: 16),
        Container(
          padding: const EdgeInsets.all(12),
          decoration: BoxDecoration(color: kart, borderRadius: BorderRadius.circular(14)),
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            const Padding(
              padding: EdgeInsets.only(left: 4),
              child: Text('MICROSOFT FLIGHT SIMULATOR', style: baslikStil),
            ),
            Padding(
              padding: const EdgeInsets.only(left: 4),
              child: Text(baslik,
                  style: const TextStyle(fontSize: 28, fontWeight: FontWeight.bold, color: msfsRenk)),
            ),
            if (altSatir.isNotEmpty)
              Padding(
                padding: const EdgeInsets.only(left: 4),
                child: Text(altSatir, style: const TextStyle(color: soluk)),
              ),
            Padding(
              padding: const EdgeInsets.fromLTRB(4, 4, 4, 8),
              child: Text(baglantiYazi,
                  style: TextStyle(color: baglantiRenk, fontWeight: FontWeight.bold, fontSize: 12)),
            ),
            Row(children: [
              hucre(t('İRTİFA'), alt == null ? '—' : '${binlik(alt)} ft'),
              hucre('IAS', ias == null ? '—' : '${ias.round()} kt'),
            ]),
            Row(children: [
              hucre(t('YER HIZI'), hiz == null ? '—' : '${hiz.round()} kt'),
              hucre(t('YÖN'), yon == null ? '—' : '${yon.round()}°'),
            ]),
            Row(children: [
              hucre(t('DİKEY HIZ'), dikey == null ? '—' : '${dikey > 0 ? '+' : ''}${binlik(dikey)} ${t('ft/dk')}'),
              hucre(t('SONRAKİ NOKTA'), metin('sonraki').isEmpty ? '—' : metin('sonraki')),
            ]),
            const SizedBox(height: 8),
            Row(children: [
              Expanded(
                child: FilledButton.icon(
                  style: FilledButton.styleFrom(backgroundColor: msfsRenk, foregroundColor: Colors.white),
                  icon: const Icon(Icons.gps_fixed),
                  label: Text(t('Haritada takip et')),
                  onPressed: v == null ? null : ucagimaGit,
                ),
              ),
              const SizedBox(width: 8),
              OutlinedButton(
                onPressed: () => setState(() => msfsIz.clear()),
                child: Text(t('İzi sil')),
              ),
            ]),
          ]),
        ),
        const SizedBox(height: 20),
        Text(t('BAĞLANTI'), style: baslikStil),
        const SizedBox(height: 6),
        Text(
          msfsOtomatik
              ? '${t('Bilgisayar otomatik bulundu')}: $msfsIp'
              : t('Telefon ve bilgisayar aynı Wi-Fi\'deyse bilgisayar kendiliğinden bulunur. '
                  'Bulunmazsa EXE\'nin MSFS sekmesinde yazan adresi buraya gir.'),
          style: const TextStyle(color: soluk),
        ),
        const SizedBox(height: 10),
        Row(children: [
          Expanded(
            child: TextField(
              controller: ipCtrl,
              keyboardType: const TextInputType.numberWithOptions(decimal: true),
              decoration: kutuStili(t('Bilgisayar adresi (192.168...)')),
              onSubmitted: (_) => ipKaydet(),
            ),
          ),
          const SizedBox(width: 8),
          kareButon(Icons.check, ipKaydet),
        ]),
      ]),
    );
  }

  // ================== SAYFA: CHART ==================
  Widget chartSayfasi() {
    final filtre = chartFiltreleri[chartFiltre]!;
    final gorunen = chartGirdiler.length <= 1 || filtre.isEmpty
        ? chartGirdiler
        : chartGirdiler.where((g) => filtre.any((f) => g.ad.toUpperCase().contains(f))).toList();
    return SafeArea(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Text(chartIcao.isEmpty ? t('Chartlar') : chartIcao,
              style: TextStyle(
                  fontSize: 26, fontWeight: FontWeight.bold, color: chartIcao.isEmpty ? null : vurgu)),
          const SizedBox(height: 4),
          Text(chartDurum.isEmpty ? t('ICAO kodu yazıp Ara\'ya bas. Türkiye (LT..) ve ABD havalimanları destekleniyor.') : chartDurum,
              style: const TextStyle(color: soluk)),
          const SizedBox(height: 16),
          Row(children: [
            Expanded(
              child: TextField(
                controller: chartCtrl,
                textCapitalization: TextCapitalization.characters,
                decoration: kutuStili(t('ICAO kodu')),
                onSubmitted: (_) => chartAc(),
              ),
            ),
            const SizedBox(width: 8),
            kareButon(Icons.search, chartAc),
          ]),
          if (chartYukleniyor)
            const Padding(
              padding: EdgeInsets.only(top: 24),
              child: Center(child: CircularProgressIndicator()),
            ),
          if (chartGirdiler.length > 1) ...[
            const SizedBox(height: 12),
            SingleChildScrollView(
              scrollDirection: Axis.horizontal,
              child: Row(children: [
                for (final f in chartFiltreleri.keys)
                  Padding(
                    padding: const EdgeInsets.only(right: 8),
                    child: ChoiceChip(
                      label: Text(t(f)),
                      selected: f == chartFiltre,
                      selectedColor: vurgu,
                      labelStyle:
                          TextStyle(color: f == chartFiltre ? Colors.black : null, fontWeight: FontWeight.bold),
                      onSelected: (_) => setState(() => chartFiltre = f),
                    ),
                  ),
              ]),
            ),
          ],
          const SizedBox(height: 12),
          Expanded(
            child: ListView(children: [
              for (final g in gorunen)
                Card(
                  color: kart,
                  margin: const EdgeInsets.only(bottom: 6),
                  shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
                  child: ListTile(
                    leading: const Icon(Icons.description_outlined, color: vurgu),
                    title: Text(g.ad, style: const TextStyle(fontSize: 14)),
                    onTap: () => chartGoster(g),
                    trailing: IconButton(
                      tooltip: t('Yeniden indir'),
                      icon: const Icon(Icons.refresh, color: soluk),
                      onPressed: () => chartGoster(g, zorla: true),
                    ),
                  ),
                ),
              if (chartGirdiler.length == 1)
                Padding(
                  padding: const EdgeInsets.only(top: 8),
                  child: Text(
                    t('Türkiye chartları DHMİ\'nin tek dosyasında. Önce yazılı bilgi sayfaları gelir, '
                        'chartlar çoğunlukla dosyanın sonlarındadır. Kaydırarak ilerle, iki parmakla yakınlaştır.'),
                    style: const TextStyle(color: soluk, fontSize: 12),
                  ),
                ),
            ]),
          ),
        ]),
      ),
    );
  }

  // ================== SAYFA: HAVALİMANI ==================
  Widget havalimaniSayfasi() {
    final sonuclar = havalimaniAra(hvArama);
    return SafeArea(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Text(t('Havalimanları'), style: const TextStyle(fontSize: 26, fontWeight: FontWeight.bold)),
          const SizedBox(height: 4),
          Text(t('ICAO, IATA, isim ya da şehir yaz. Dokununca hava durumu ve trafik açılır.'),
              style: const TextStyle(color: soluk)),
          const SizedBox(height: 16),
          TextField(
            controller: hvCtrl,
            textCapitalization: TextCapitalization.characters,
            decoration: kutuStili(t('ICAO, IATA, isim veya şehir')),
            onChanged: (v) => setState(() => hvArama = v),
            onSubmitted: (_) {
              if (sonuclar.isNotEmpty) havalimaniGoster(sonuclar.first);
            },
          ),
          if (hvDurum.isNotEmpty)
            Padding(
              padding: const EdgeInsets.only(top: 12),
              child: Text(hvDurum, style: const TextStyle(color: soluk)),
            ),
          const SizedBox(height: 12),
          Expanded(
            child: ListView(children: [
              if (hvArama.trim().length >= 2 && sonuclar.isEmpty && havalimanlari.isNotEmpty)
                Text(t('Sonuç bulunamadı.'), style: const TextStyle(color: soluk)),
              for (final a in sonuclar)
                Card(
                  color: kart,
                  margin: const EdgeInsets.only(bottom: 6),
                  shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
                  child: ListTile(
                    leading: Icon(Icons.local_airport, color: a.buyuk ? vurgu : soluk),
                    title: Text(a.iata.isEmpty ? a.icao : '${a.icao}  /  ${a.iata}',
                        style: const TextStyle(fontWeight: FontWeight.bold, color: vurgu)),
                    subtitle: Text([a.ad, a.sehir, a.ulke].where((x) => x.isNotEmpty).join('  ·  ')),
                    onTap: () {
                      FocusScope.of(context).unfocus();
                      havalimaniGoster(a);
                    },
                  ),
                ),
            ]),
          ),
        ]),
      ),
    );
  }

  // ================== SOL MENÜ: GÜNCELLEME, DİL, HAKKINDA ==================
  Widget bolum(String baslik, List<Widget> icerik) => Container(
        margin: const EdgeInsets.only(bottom: 12),
        padding: const EdgeInsets.all(14),
        decoration: BoxDecoration(color: kart, borderRadius: BorderRadius.circular(14)),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Text(baslik, style: baslikStil),
          const SizedBox(height: 8),
          ...icerik,
        ]),
      );

  Widget cekmece() {
    return Drawer(
      backgroundColor: panel,
      child: SafeArea(
        child: ListView(padding: const EdgeInsets.all(16), children: [
          Row(children: [
            const Icon(Icons.flight, color: vurgu, size: 30),
            const SizedBox(width: 10),
            Expanded(
              child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                const Text('ARİF ESER', style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold)),
                Text(t('Uçak Takip Sistemi'), style: const TextStyle(color: soluk)),
              ]),
            ),
          ]),
          const SizedBox(height: 20),
          bolum(t('GÜNCELLEME'), [
            Text('${t('Yüklü sürüm')}: $surum',
                style: const TextStyle(fontSize: 17, fontWeight: FontWeight.bold, color: vurgu)),
            const SizedBox(height: 4),
            Text(guncellemeDurum.isEmpty ? t('Henüz kontrol edilmedi.') : guncellemeDurum,
                style: TextStyle(color: guncelleme != null ? yesil : soluk)),
            const SizedBox(height: 10),
            SizedBox(
              width: double.infinity,
              child: FilledButton.icon(
                style: FilledButton.styleFrom(backgroundColor: vurgu, foregroundColor: Colors.black),
                icon: const Icon(Icons.refresh),
                label: Text(t('Güncellemeyi kontrol et')),
                onPressed: () => guncellemeKontrol(elle: true),
              ),
            ),
            if (guncelleme != null) ...[
              const SizedBox(height: 8),
              SizedBox(
                width: double.infinity,
                child: FilledButton.icon(
                  style: FilledButton.styleFrom(backgroundColor: yesil, foregroundColor: Colors.white),
                  icon: const Icon(Icons.download),
                  label: Text(t('Güncellemeyi yükle')),
                  onPressed: () {
                    Navigator.pop(context);
                    guncellemePenceresi();
                  },
                ),
              ),
            ],
            SwitchListTile(
              contentPadding: EdgeInsets.zero,
              title: Text(t('Uygulama kapalıyken de güncellemeleri bildir'), style: const TextStyle(fontSize: 14)),
              value: arkaPlanBildirim,
              onChanged: arkaPlanDegisti,
            ),
            Text(t('Uygulama her açılışta yeni sürüm var mı diye kendisi bakar.'),
                style: const TextStyle(color: soluk, fontSize: 12)),
          ]),
          bolum(t('DİL / LANGUAGE'), [
            for (final e in diller.entries)
              ListTile(
                dense: true,
                contentPadding: EdgeInsets.zero,
                title: Text(e.value, style: const TextStyle(fontSize: 15)),
                trailing: e.key == dil ? const Icon(Icons.check, color: vurgu) : null,
                onTap: () => dilDegistir(e.key),
              ),
          ]),
          bolum(t('HAKKINDA'), [
            Text('Arif ESER ${t('Uçak Takip Sistemi')}  ·  $surum',
                style: const TextStyle(fontWeight: FontWeight.bold)),
            const SizedBox(height: 4),
            Text(
                t('Kaynaklar: adsb.lol, OpenSky (uçaklar) · adsbdb (rota) · planespotters.net (fotoğraf) · '
                    'aviationweather.gov (METAR) · OurAirports (havalimanları) · DHMİ, FAA (chartlar) · '
                    'Esri, OpenStreetMap, OpenTopoMap (harita)'),
                style: const TextStyle(color: soluk, fontSize: 12)),
          ]),
        ]),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      key: iskele,
      drawer: cekmece(),
      body: IndexedStack(
        index: sekme,
        children: [haritaSayfasi(), takipSayfasi(), msfsSayfasi(), havalimaniSayfasi(), chartSayfasi()],
      ),
      bottomNavigationBar: NavigationBar(
        selectedIndex: sekme,
        onDestinationSelected: (i) => setState(() => sekme = i),
        backgroundColor: panel,
        indicatorColor: vurgu.withValues(alpha: 0.25),
        destinations: [
          NavigationDestination(
              icon: const Icon(Icons.map_outlined), selectedIcon: const Icon(Icons.map), label: t('Harita')),
          NavigationDestination(
              icon: const Icon(Icons.star_outline), selectedIcon: const Icon(Icons.star), label: t('Takip')),
          NavigationDestination(
            icon: Icon(Icons.flight_takeoff, color: msfsVeri != null ? msfsRenk : null),
            label: 'MSFS',
          ),
          NavigationDestination(icon: const Icon(Icons.local_airport), label: t('Havalimanı')),
          const NavigationDestination(
              icon: Icon(Icons.description_outlined), selectedIcon: Icon(Icons.description), label: 'Chart'),
        ],
      ),
    );
  }
}

// ================== ÇEVİRİLER ==================
// Türkçe metin: diğer dillerdeki karşılığı
const Map<String, Map<String, String>> ceviri = {
  'Telefon yayını başlatılıyor...': {'en': 'Starting phone broadcast...', 'de': 'Telefon-Übertragung wird gestartet...', 'ru': 'Запуск трансляции на телефон...'},
  'Tümü': {'en': 'All', 'de': 'Alle', 'ru': 'Все'},
  'SimConnect kurulu değil': {'en': 'SimConnect is not installed', 'de': 'SimConnect ist nicht installiert', 'ru': 'SimConnect не установлен'},
  'Bağlanılıyor...': {'en': 'Connecting...', 'de': 'Verbinde...', 'ru': 'Подключение...'},
  'Uydu': {'en': 'Satellite', 'de': 'Satellit', 'ru': 'Спутник'},
  'Uçuş': {'en': 'Flight', 'de': 'Flug', 'ru': 'Рейс'},
  'Takip': {'en': 'Watch', 'de': 'Liste', 'ru': 'Список'},
  'Havalimanı': {'en': 'Airport', 'de': 'Flughafen', 'ru': 'Аэропорт'},
  'Ayarlar': {'en': 'Settings', 'de': 'Optionen', 'ru': 'Настройки'},
  'Güncelleme var': {'en': 'Update available', 'de': 'Update verfügbar', 'ru': 'Доступно обновление'},
  'Takip listesi kaydedildi, kontrol ediliyor...': {'en': 'Watchlist saved, checking...', 'de': 'Beobachtungsliste gespeichert, wird geprüft...', 'ru': 'Список сохранён, идёт проверка...'},
  'Takip bildirimi': {'en': 'Watchlist alert', 'de': 'Listen-Hinweis', 'ru': 'Уведомление списка'},
  'OpenSky · dünya görünümü': {'en': 'OpenSky · world view', 'de': 'OpenSky · Weltansicht', 'ru': 'OpenSky · вид мира'},
  'adsb.lol · bölge görünümü': {'en': 'adsb.lol · regional view', 'de': 'adsb.lol · Regionalansicht', 'ru': 'adsb.lol · региональный вид'},
  'Çağrı kodu yok': {'en': 'No callsign', 'de': 'Kein Rufzeichen', 'ru': 'Нет позывного'},
  'Yerde': {'en': 'On ground', 'de': 'Am Boden', 'ru': 'На земле'},
  'Chart (ICAO)': {'en': 'Chart (ICAO)', 'de': 'Karte (ICAO)', 'ru': 'Схема (ICAO)'},
  '⬆  Güncelleme var': {'en': '⬆  Update available', 'de': '⬆  Update verfügbar', 'ru': '⬆  Есть обновление'},
  'Veri çekiliyor...': {'en': 'Loading data...', 'de': 'Daten werden geladen...', 'ru': 'Загрузка данных...'},
  'Havayolu kodu: THY, PGT, TKJ...': {'en': 'Airline code: THY, PGT, TKJ...', 'de': 'Airline-Code: THY, PGT, TKJ...', 'ru': 'Код авиакомпании: THY, PGT, TKJ...'},
  'Çağrı kodlarını yaz': {'en': 'Enter callsigns', 'de': 'Rufzeichen eingeben', 'ru': 'Введите позывные'},
  'ICAO, IATA, isim veya şehir': {'en': 'ICAO, IATA, name or city', 'de': 'ICAO, IATA, Name oder Stadt', 'ru': 'ICAO, IATA, название или город'},
  'Henüz kontrol edilmedi.': {'en': 'Not checked yet.', 'de': 'Noch nicht geprüft.', 'ru': 'Ещё не проверено.'},
  '⬇  Güncellemeyi yükle': {'en': '⬇  Install update', 'de': '⬇  Update installieren', 'ru': '⬇  Установить обновление'},
  'Dil değişince program kendiliğinden yeniden açılır.': {'en': 'The app restarts automatically when the language changes.', 'de': 'Beim Sprachwechsel startet das Programm automatisch neu.', 'ru': 'При смене языка программа перезапустится сама.'},
  'OpenSky günlük limiti doldu. Yakınlaştırırsan adsb.lol ile devam eder.': {'en': 'OpenSky daily limit reached. Zoom in to continue with adsb.lol.', 'de': 'OpenSky-Tageslimit erreicht. Hineinzoomen, um mit adsb.lol fortzufahren.', 'ru': 'Дневной лимит OpenSky исчерпан. Приблизьте карту, чтобы продолжить с adsb.lol.'},
  'Kontrol ediliyor...': {'en': 'Checking...', 'de': 'Wird geprüft...', 'ru': 'Проверка...'},
  'Bu sürüm için not yazılmamış.': {'en': 'No release notes for this version.', 'de': 'Keine Hinweise zu dieser Version.', 'ru': 'Для этой версии нет описания.'},
  '⬇  Şimdi güncelle': {'en': '⬇  Update now', 'de': '⬇  Jetzt aktualisieren', 'ru': '⬇  Обновить сейчас'},
  'İndiriliyor...': {'en': 'Downloading...', 'de': 'Wird heruntergeladen...', 'ru': 'Загрузка...'},
  'Yükleniyor...': {'en': 'Loading...', 'de': 'Wird geladen...', 'ru': 'Загрузка...'},
  '🛫 Kalkanlar': {'en': '🛫 Departures', 'de': '🛫 Abflüge', 'ru': '🛫 Вылеты'},
  '🛬 İnenler': {'en': '🛬 Arrivals', 'de': '🛬 Ankünfte', 'ru': '🛬 Прилёты'},
  '🅿 Yerde': {'en': '🅿 On ground', 'de': '🅿 Am Boden', 'ru': '🅿 На земле'},
  'Bu uçağın çağrı kodu yok, takibe eklenemedi.': {'en': 'This aircraft has no callsign and can\'t be added to the watchlist.', 'de': 'Dieses Flugzeug hat kein Rufzeichen und kann nicht hinzugefügt werden.', 'ru': 'У этого самолёта нет позывного, его нельзя добавить в список.'},
  'Bağlı ✓': {'en': 'Connected ✓', 'de': 'Verbunden ✓', 'ru': 'Подключено ✓'},
  'Chart için havalimanı kodunu yaz (örn. LTAC, KJFK).': {'en': 'Enter an airport code for charts (e.g. LTAC, KJFK).', 'de': 'Flughafencode für Karten eingeben (z. B. LTAC, KJFK).', 'ru': 'Введите код аэропорта для схем (напр. LTAC, KJFK).'},
  'uçak': {'en': 'aircraft', 'de': 'Flugzeuge', 'ru': 'самолётов'},
  'Uçak Takip Sistemi': {'en': 'Flight Tracking System', 'de': 'Flugverfolgungssystem', 'ru': 'Система отслеживания рейсов'},
  'Uçuş veya tescil ara': {'en': 'Search flight or registration', 'de': 'Flug oder Kennzeichen suchen', 'ru': 'Поиск рейса или бортового номера'},
  'İRTİFA': {'en': 'ALTITUDE', 'de': 'HÖHE', 'ru': 'ВЫСОТА'},
  'YER HIZI': {'en': 'GROUND SPEED', 'de': 'GRUNDGESCHW.', 'ru': 'ПУТЕВАЯ СКОРОСТЬ'},
  'YÖN': {'en': 'HEADING', 'de': 'KURS', 'ru': 'КУРС'},
  'DİKEY HIZ': {'en': 'VERTICAL SPEED', 'de': 'STEIGRATE', 'ru': 'ВЕРТ. СКОРОСТЬ'},
  'SONRAKİ NOKTA': {'en': 'NEXT WAYPOINT', 'de': 'NÄCHSTER WEGPUNKT', 'ru': 'СЛЕД. ТОЧКА'},
  'Rota bilinmiyor (çağrı kodu yok)': {'en': 'Route unknown (no callsign)', 'de': 'Route unbekannt (kein Rufzeichen)', 'ru': 'Маршрут неизвестен (нет позывного)'},
  'Rota aranıyor...': {'en': 'Looking up route...', 'de': 'Route wird gesucht...', 'ru': 'Поиск маршрута...'},
  'Rüzgar sakin': {'en': 'Wind calm', 'de': 'Windstill', 'ru': 'Штиль'},
  'değişken': {'en': 'variable', 'de': 'variabel', 'ru': 'переменный'},
  'Güncelleme adresi henüz ayarlanmamış.': {'en': 'Update address is not set yet.', 'de': 'Update-Adresse ist noch nicht eingestellt.', 'ru': 'Адрес обновлений ещё не настроен.'},
  'Henüz yayınlanmış bir sürüm yok.': {'en': 'No version has been published yet.', 'de': 'Noch keine Version veröffentlicht.', 'ru': 'Опубликованных версий пока нет.'},
  'En güncel sürümü kullanıyorsun ✓': {'en': 'You\'re on the latest version ✓', 'de': 'Du nutzt die neueste Version ✓', 'ru': 'У вас последняя версия ✓'},
  'En güncel sürümü kullanıyorsun.': {'en': 'You\'re on the latest version.', 'de': 'Du nutzt die neueste Version.', 'ru': 'У вас последняя версия.'},
  'Program EXE olarak çalışmıyor; yayın sayfası tarayıcıda açıldı.': {'en': 'The program isn\'t running as an EXE; the release page was opened in your browser.', 'de': 'Das Programm läuft nicht als EXE; die Release-Seite wurde im Browser geöffnet.', 'ru': 'Программа запущена не как EXE; страница релиза открыта в браузере.'},
  'takip listesine eklendi.': {'en': 'added to the watchlist.', 'de': 'zur Liste hinzugefügt.', 'ru': 'добавлен в список.'},
  'Bağlı değil (simülatör kapalı mı?)': {'en': 'Not connected (is the simulator closed?)', 'de': 'Nicht verbunden (ist der Simulator geschlossen?)', 'ru': 'Нет подключения (симулятор закрыт?)'},
  'Simülatörde bir uçuş başlatınca bilgiler burada görünecek.': {'en': 'Start a flight in the simulator and its details will appear here.', 'de': 'Starte einen Flug im Simulator, dann erscheinen die Daten hier.', 'ru': 'Начните полёт в симуляторе, и данные появятся здесь.'},
  'Uçağım': {'en': 'My aircraft', 'de': 'Mein Flugzeug', 'ru': 'Мой самолёт'},
  'Uçak bilgisi yok': {'en': 'No aircraft info', 'de': 'Keine Flugzeugdaten', 'ru': 'Нет данных о самолёте'},
  'Telefon yayını açık': {'en': 'Phone broadcast on', 'de': 'Telefon-Übertragung aktiv', 'ru': 'Трансляция на телефон включена'},
  'adres': {'en': 'address', 'de': 'Adresse', 'ru': 'адрес'},
  'Dosya bulunamadı (404).': {'en': 'File not found (404).', 'de': 'Datei nicht gefunden (404).', 'ru': 'Файл не найден (404).'},
  'Gelen dosya PDF değil.': {'en': 'The downloaded file isn\'t a PDF.', 'de': 'Die geladene Datei ist kein PDF.', 'ru': 'Загруженный файл не является PDF.'},
  'Chart listesi hazırlanıyor...': {'en': 'Preparing chart list...', 'de': 'Kartenliste wird vorbereitet...', 'ru': 'Подготовка списка схем...'},
  'Ara (RWY, ILS, RNAV...)': {'en': 'Search (RWY, ILS, RNAV...)', 'de': 'Suchen (RWY, ILS, RNAV...)', 'ru': 'Поиск (RWY, ILS, RNAV...)'},
  'hepsi için yakınlaştır': {'en': 'zoom in to see all', 'de': 'für alle hineinzoomen', 'ru': 'приблизьте, чтобы увидеть все'},
  'filtre': {'en': 'filter', 'de': 'Filter', 'ru': 'фильтр'},
  'gizli': {'en': 'hidden', 'de': 'ausgeblendet', 'ru': 'скрыто'},
  'ekranda bulunamadı. Takip listesine eklersen nerede olursa bulunur.': {'en': 'not found on screen. Add it to the watchlist to find it anywhere.', 'de': 'nicht auf dem Bildschirm gefunden. Zur Liste hinzufügen, um es überall zu finden.', 'ru': 'не найден на экране. Добавьте в список, чтобы найти его где угодно.'},
  'Hazır.': {'en': 'Ready.', 'de': 'Bereit.', 'ru': 'Готово.'},
  'Haritadan bir uçak seç': {'en': 'Pick an aircraft on the map', 'de': 'Wähle ein Flugzeug auf der Karte', 'ru': 'Выберите самолёт на карте'},
  'Uçuş bilgileri burada görünecek.': {'en': 'Flight details will appear here.', 'de': 'Flugdaten erscheinen hier.', 'ru': 'Здесь появятся данные рейса.'},
  'FİLTRE': {'en': 'FILTER', 'de': 'FILTER', 'ru': 'ФИЛЬТР'},
  'THY = Türk Hava Yolları · PGT = Pegasus · TKJ = AJet · SXS = SunExpress': {'en': 'THY = Turkish Airlines · PGT = Pegasus · TKJ = AJet · SXS = SunExpress', 'de': 'THY = Turkish Airlines · PGT = Pegasus · TKJ = AJet · SXS = SunExpress', 'ru': 'THY = Turkish Airlines · PGT = Pegasus · TKJ = AJet · SXS = SunExpress'},
  'Yerdekileri gizle': {'en': 'Hide aircraft on ground', 'de': 'Flugzeuge am Boden ausblenden', 'ru': 'Скрыть самолёты на земле'},
  'Uygula': {'en': 'Apply', 'de': 'Anwenden', 'ru': 'Применить'},
  'Temizle': {'en': 'Clear', 'de': 'Zurücksetzen', 'ru': 'Сбросить'},
  'RENKLER': {'en': 'COLORS', 'de': 'FARBEN', 'ru': 'ЦВЕТА'},
  'TAKİP LİSTESİ': {'en': 'WATCHLIST', 'de': 'BEOBACHTUNGSLISTE', 'ru': 'СПИСОК НАБЛЮДЕНИЯ'},
  'Çağrı kodlarını virgülle yaz. Biri havalanınca\nses ve pencereyle haber verilir.': {'en': 'Enter callsigns separated by commas. When one takes off\nyou get a sound and a window.', 'de': 'Rufzeichen mit Kommas trennen. Hebt eines ab,\nwirst du per Ton und Fenster benachrichtigt.', 'ru': 'Введите позывные через запятую. Когда один взлетит,\nвы получите звук и окно.'},
  'Kaydet': {'en': 'Save', 'de': 'Speichern', 'ru': 'Сохранить'},
  'Uçağımı takip et': {'en': 'Follow my aircraft', 'de': 'Meinem Flugzeug folgen', 'ru': 'Следить за моим самолётом'},
  'Simülatör açıkken kendiliğinden bağlanır.\nKapalıyken 10 saniyede bir dener.': {'en': 'Connects automatically while the simulator is running.\nWhen it\'s closed, it retries every 10 seconds.', 'de': 'Verbindet sich automatisch, wenn der Simulator läuft.\nSonst neuer Versuch alle 10 Sekunden.', 'ru': 'Подключается сам, когда симулятор запущен.\nЕсли закрыт — повтор каждые 10 секунд.'},
  'HAVALİMANI ARA': {'en': 'SEARCH AIRPORTS', 'de': 'FLUGHAFEN SUCHEN', 'ru': 'ПОИСК АЭРОПОРТА'},
  'ICAO, IATA, isim ya da şehir yaz.\nEnter\'a basarsan ilk sonuca gider.': {'en': 'Type ICAO, IATA, name or city.\nPress Enter to jump to the first result.', 'de': 'ICAO, IATA, Name oder Stadt eingeben.\nEnter springt zum ersten Treffer.', 'ru': 'Введите ICAO, IATA, название или город.\nEnter — перейти к первому результату.'},
  'GÜNCELLEME': {'en': 'UPDATES', 'de': 'UPDATES', 'ru': 'ОБНОВЛЕНИЯ'},
  '🔄  Güncellemeyi kontrol et': {'en': '🔄  Check for updates', 'de': '🔄  Nach Updates suchen', 'ru': '🔄  Проверить обновления'},
  'Program her açılışta yeni sürüm var mı diye kendisi bakar.': {'en': 'The program checks for a new version every time it starts.', 'de': 'Das Programm sucht bei jedem Start nach einer neuen Version.', 'ru': 'Программа проверяет новую версию при каждом запуске.'},
  'DİL / LANGUAGE': {'en': 'LANGUAGE', 'de': 'SPRACHE / LANGUAGE', 'ru': 'ЯЗЫК / LANGUAGE'},
  'HAKKINDA': {'en': 'ABOUT', 'de': 'ÜBER', 'ru': 'О ПРОГРАММЕ'},
  'Kaynaklar: adsb.lol, OpenSky (uçaklar) · adsbdb (rota) · planespotters.net (fotoğraf) · aviationweather.gov (METAR) · OurAirports (havalimanları) · DHMİ, FAA (chartlar) · Esri, OpenStreetMap, OpenTopoMap (harita)': {'en': 'Sources: adsb.lol, OpenSky (aircraft) · adsbdb (routes) · planespotters.net (photos) · aviationweather.gov (METAR) · OurAirports (airports) · DHMİ, FAA (charts) · Esri, OpenStreetMap, OpenTopoMap (maps)', 'de': 'Quellen: adsb.lol, OpenSky (Flugzeuge) · adsbdb (Routen) · planespotters.net (Fotos) · aviationweather.gov (METAR) · OurAirports (Flughäfen) · DHMİ, FAA (Karten) · Esri, OpenStreetMap, OpenTopoMap (Karte)', 'ru': 'Источники: adsb.lol, OpenSky (самолёты) · adsbdb (маршруты) · planespotters.net (фото) · aviationweather.gov (METAR) · OurAirports (аэропорты) · DHMİ, FAA (схемы) · Esri, OpenStreetMap, OpenTopoMap (карты)'},
  'Rota bilinmiyor': {'en': 'Route unknown', 'de': 'Route unbekannt', 'ru': 'Маршрут неизвестен'},
  'Görüş': {'en': 'Visibility', 'de': 'Sicht', 'ru': 'Видимость'},
  'Yeni güncelleme var!': {'en': 'A new update is available!', 'de': 'Ein neues Update ist verfügbar!', 'ru': 'Доступно новое обновление!'},
  'YENİLİKLER': {'en': 'WHAT\'S NEW', 'de': 'NEUERUNGEN', 'ru': 'ЧТО НОВОГО'},
  'Sonra': {'en': 'Later', 'de': 'Später', 'ru': 'Позже'},
  'İndirme yarım kaldı.': {'en': 'The download was incomplete.', 'de': 'Der Download ist unvollständig.', 'ru': 'Загрузка не завершена.'},
  'Kuruluyor... Program kapanıp yeni sürümle açılacak.': {'en': 'Installing... The program will close and reopen with the new version.', 'de': 'Wird installiert... Das Programm schließt sich und startet mit der neuen Version.', 'ru': 'Установка... Программа закроется и откроется в новой версии.'},
  'HAVA DURUMU (METAR)': {'en': 'WEATHER (METAR)', 'de': 'WETTER (METAR)', 'ru': 'ПОГОДА (METAR)'},
  'Havada': {'en': 'Airborne', 'de': 'In der Luft', 'ru': 'В воздухе'},
  'TAKİP BİLDİRİMİ': {'en': 'WATCHLIST ALERT', 'de': 'LISTEN-HINWEIS', 'ru': 'УВЕДОМЛЕНИЕ'},
  'Haritada göster': {'en': 'Show on map', 'de': 'Auf der Karte zeigen', 'ru': 'Показать на карте'},
  'Telefon yayını başlatılamadı': {'en': 'Phone broadcast could not start', 'de': 'Telefon-Übertragung konnte nicht starten', 'ru': 'Не удалось запустить трансляцию на телефон'},
  'Ücretsiz chart kaynağı bulunamadı. Şimdilik Türkiye (LT..) ve ABD havalimanları destekleniyor.': {'en': 'No free chart source found. Currently Turkish (LT..) and US airports are supported.', 'de': 'Keine kostenlose Kartenquelle gefunden. Derzeit werden türkische (LT..) und US-Flughäfen unterstützt.', 'ru': 'Бесплатный источник схем не найден. Пока поддерживаются аэропорты Турции (LT..) и США.'},
  'Chartlar': {'en': 'Charts', 'de': 'Karten', 'ru': 'Схемы'},
  'Yeniden indir': {'en': 'Download again', 'de': 'Erneut laden', 'ru': 'Скачать заново'},
  'Ekranda': {'en': 'On screen:', 'de': 'Auf dem Bildschirm:', 'ru': 'На экране:'},
  'Kaynak': {'en': 'Source', 'de': 'Quelle', 'ru': 'Источник'},
  'Chart Aç': {'en': 'Open charts', 'de': 'Karten öffnen', 'ru': 'Открыть схемы'},
  'Takibe ekle': {'en': 'Add to watchlist', 'de': 'Zur Liste', 'ru': 'В список'},
  'Kapat': {'en': 'Close', 'de': 'Schließen', 'ru': 'Закрыть'},
  'Kontrol edilemedi': {'en': 'Could not check', 'de': 'Prüfung fehlgeschlagen', 'ru': 'Не удалось проверить'},
  'Güncelleme kontrol edilemedi': {'en': 'Could not check for updates', 'de': 'Update-Prüfung fehlgeschlagen', 'ru': 'Не удалось проверить обновления'},
  'Yeni sürüm var': {'en': 'New version available', 'de': 'Neue Version verfügbar', 'ru': 'Есть новая версия'},
  '⬇  Tekrar dene': {'en': '⬇  Try again', 'de': '⬇  Erneut versuchen', 'ru': '⬇  Повторить'},
  'Güncelleme indirilemedi': {'en': 'Update could not be downloaded', 'de': 'Update konnte nicht geladen werden', 'ru': 'Не удалось скачать обновление'},
  'Güncelleme kurulamadı': {'en': 'Update could not be installed', 'de': 'Update konnte nicht installiert werden', 'ru': 'Не удалось установить обновление'},
  'Yeniden başlatılamadı': {'en': 'Could not restart', 'de': 'Neustart fehlgeschlagen', 'ru': 'Не удалось перезапустить'},
  'Liste boş. Çağrı kodlarını yukarıya\nvirgülle yazıp Kaydet\'e bas.': {'en': 'The list is empty. Type callsigns above,\nseparated by commas, and press Save.', 'de': 'Die Liste ist leer. Oben Rufzeichen mit Kommas\neingeben und Speichern drücken.', 'ru': 'Список пуст. Введите позывные выше\nчерез запятую и нажмите «Сохранить».'},
  'Havada değil': {'en': 'Not airborne', 'de': 'Nicht in der Luft', 'ru': 'Не в воздухе'},
  'Chart bulunamadı': {'en': 'No charts found', 'de': 'Keine Karten gefunden', 'ru': 'Схемы не найдены'},
  'İndiriliyor': {'en': 'Downloading', 'de': 'Wird geladen', 'ru': 'Загрузка'},
  'Aramaya uyan chart yok.': {'en': 'No charts match your search.', 'de': 'Keine passenden Karten.', 'ru': 'Нет схем по запросу.'},
  'bu dosyada bulunamadı.': {'en': 'not found in this file.', 'de': 'in dieser Datei nicht gefunden.', 'ru': 'не найдено в этом файле.'},
  'PDF gösterici kurulu değil. Komut İstemi\'ne yaz: pip install pymupdf': {'en': 'PDF viewer is not installed. Run in Command Prompt: pip install pymupdf', 'de': 'PDF-Anzeige ist nicht installiert. In der Eingabeaufforderung: pip install pymupdf', 'ru': 'Просмотрщик PDF не установлен. В командной строке: pip install pymupdf'},
  'sayfa': {'en': 'page', 'de': 'Seite', 'ru': 'стр.'},
  'Sayfa': {'en': 'Page', 'de': 'Seite', 'ru': 'Стр.'},
  'Havalimanı listesi yükleniyor...': {'en': 'Loading airport list...', 'de': 'Flughafenliste wird geladen...', 'ru': 'Загрузка списка аэропортов...'},
  'En az 2 harf yaz.': {'en': 'Type at least 2 letters.', 'de': 'Mindestens 2 Zeichen eingeben.', 'ru': 'Введите не менее 2 символов.'},
  'Sonuç bulunamadı.': {'en': 'No results.', 'de': 'Keine Ergebnisse.', 'ru': 'Ничего не найдено.'},
  'Havalimanı listesi yüklenemedi': {'en': 'Airport list could not be loaded', 'de': 'Flughafenliste konnte nicht geladen werden', 'ru': 'Не удалось загрузить список аэропортов'},
  'uçak gizlendi': {'en': 'aircraft hidden', 'de': 'Flugzeuge ausgeblendet', 'ru': 'самолётов скрыто'},
  'OpenSky verisi': {'en': 'OpenSky data', 'de': 'OpenSky-Daten', 'ru': 'данные OpenSky'},
  'bulundu.': {'en': 'found.', 'de': 'gefunden.', 'ru': 'найден.'},
  'Yüklü sürüm': {'en': 'Installed version', 'de': 'Installierte Version', 'ru': 'Установленная версия'},
  'Rüzgar': {'en': 'Wind', 'de': 'Wind', 'ru': 'Ветер'},
  'Çevredeki canlı trafik': {'en': 'Live traffic nearby', 'de': 'Live-Verkehr in der Nähe', 'ru': 'Живой трафик рядом'},
  '15.000 ft altı': {'en': 'below 15,000 ft', 'de': 'unter 15.000 ft', 'ru': 'ниже 15 000 ft'},
  'Uçağa çift tıkla: haritada seç': {'en': 'Double-click an aircraft to select it on the map', 'de': 'Doppelklick auf ein Flugzeug: auf der Karte auswählen', 'ru': 'Двойной щелчок по самолёту — выбрать на карте'},
  'Bilinmiyor': {'en': 'Unknown', 'de': 'Unbekannt', 'ru': 'Неизвестно'},
  'kontrol': {'en': 'checking', 'de': 'Prüfung', 'ru': 'проверка'},
  'havada': {'en': 'is airborne', 'de': 'ist in der Luft', 'ru': 'в воздухе'},
  'tüm sayfalar': {'en': 'all pages', 'de': 'alle Seiten', 'ru': 'все страницы'},
  'Veri alınamadı': {'en': 'Could not get data', 'de': 'Daten nicht verfügbar', 'ru': 'Не удалось получить данные'},
  'Rota alınamadı (bağlantı), tekrar denenecek': {'en': 'Route unavailable (connection), will retry', 'de': 'Route nicht abrufbar (Verbindung), neuer Versuch folgt', 'ru': 'Маршрут недоступен (связь), будет повтор'},
  'Hava durumu alınamadı (bağlantı).': {'en': 'Weather unavailable (connection).', 'de': 'Wetter nicht abrufbar (Verbindung).', 'ru': 'Погода недоступна (связь).'},
  'hamle': {'en': 'gusts', 'de': 'Böen', 'ru': 'порывы'},
  'İndirilemedi': {'en': 'Download failed', 'de': 'Download fehlgeschlagen', 'ru': 'Ошибка загрузки'},
  'ft/dk': {'en': 'ft/min', 'de': 'ft/min', 'ru': 'фт/мин'},
  'Hata': {'en': 'Error', 'de': 'Fehler', 'ru': 'Ошибка'},
  'Bu havalimanında bu türde chart yok': {'en': 'This airport has no charts of this type', 'de': 'Dieser Flughafen hat keine Karten dieses Typs', 'ru': 'У этого аэропорта нет схем этого типа'},
  'Tekrar basarsan sonrakine geçer.': {'en': 'Press again for the next one.', 'de': 'Erneut drücken für den nächsten Treffer.', 'ru': 'Нажмите ещё раз для следующего.'},
  'Bu havalimanı METAR yayınlamıyor.': {'en': 'This airport doesn\'t publish METAR.', 'de': 'Dieser Flughafen veröffentlicht kein METAR.', 'ru': 'Этот аэропорт не публикует METAR.'},
  'Koyu': {'en': 'Dark', 'de': 'Dunkel', 'ru': 'Тёмная'},
  'Normal': {'en': 'Normal', 'de': 'Normal', 'ru': 'Обычная'},
  'Açık': {'en': 'Light', 'de': 'Hell', 'ru': 'Светлая'},
  'Arazi': {'en': 'Terrain', 'de': 'Gelände', 'ru': 'Рельеф'},
  'Tüm irtifalar': {'en': 'All altitudes', 'de': 'Alle Höhen', 'ru': 'Все высоты'},
  '10.000 ft üstü': {'en': 'Above 10,000 ft', 'de': 'Über 10.000 ft', 'ru': 'Выше 10 000 ft'},
  '20.000 ft üstü': {'en': 'Above 20,000 ft', 'de': 'Über 20.000 ft', 'ru': 'Выше 20 000 ft'},
  '30.000 ft üstü': {'en': 'Above 30,000 ft', 'de': 'Über 30.000 ft', 'ru': 'Выше 30 000 ft'},
  '10.000 ft altı': {'en': 'Below 10,000 ft', 'de': 'Unter 10.000 ft', 'ru': 'Ниже 10 000 ft'},
  '10.000 – 25.000 ft': {'en': '10,000 – 25,000 ft', 'de': '10.000 – 25.000 ft', 'ru': '10 000 – 25 000 ft'},
  '25.000 ft üstü': {'en': 'Above 25,000 ft', 'de': 'Über 25.000 ft', 'ru': 'Выше 25 000 ft'},
  'Yerde / bilinmiyor': {'en': 'On ground / unknown', 'de': 'Am Boden / unbekannt', 'ru': 'На земле / неизвестно'},
  'Seçili uçak': {'en': 'Selected aircraft', 'de': 'Ausgewähltes Flugzeug', 'ru': 'Выбранный самолёт'},
  'Senin uçağın (MSFS)': {'en': 'Your aircraft (MSFS)', 'de': 'Dein Flugzeug (MSFS)', 'ru': 'Ваш самолёт (MSFS)'},
  'Dil değişti, program yeniden açılıyor...': {'en': 'Language changed, restarting...', 'de': 'Sprache geändert, Neustart...', 'ru': 'Язык изменён, перезапуск...'},
  'OpenSky · dünya': {'en': 'OpenSky · world', 'de': 'OpenSky · Welt', 'ru': 'OpenSky · мир'},
  'adsb.lol · bölge': {'en': 'adsb.lol · region', 'de': 'adsb.lol · Region', 'ru': 'adsb.lol · регион'},
  'yakınlaştır': {'en': 'zoom in', 'de': 'hineinzoomen', 'ru': 'приблизьте'},
  'Veri alınamadı, tekrar denenecek': {'en': 'Could not get data, will retry', 'de': 'Keine Daten, neuer Versuch folgt', 'ru': 'Нет данных, будет повтор'},
  'şu an havada!': {'en': 'is airborne now!', 'de': 'ist jetzt in der Luft!', 'ru': 'сейчас в воздухе!'},
  'Göster': {'en': 'Show', 'de': 'Zeigen', 'ru': 'Показать'},
  'Adres kaydedildi': {'en': 'Address saved', 'de': 'Adresse gespeichert', 'ru': 'Адрес сохранён'},
  'FAA chart dizini indiriliyor (yaklaşık 16 MB, sadece ilk seferde)...': {'en': 'Downloading FAA chart index (about 16 MB, first time only)...', 'de': 'FAA-Kartenverzeichnis wird geladen (ca. 16 MB, nur beim ersten Mal)...', 'ru': 'Загрузка индекса схем FAA (около 16 МБ, только в первый раз)...'},
  'FAA dizini indirilemedi': {'en': 'FAA index could not be downloaded', 'de': 'FAA-Verzeichnis konnte nicht geladen werden', 'ru': 'Не удалось загрузить индекс FAA'},
  'Chartlar ayıklanıyor...': {'en': 'Extracting charts...', 'de': 'Karten werden ausgelesen...', 'ru': 'Извлечение схем...'},
  'ücretsiz chart bulunamadı. Şimdilik Türkiye (LT..) ve ABD destekleniyor.': {'en': 'no free charts found. Currently Turkey (LT..) and the US are supported.', 'de': 'keine kostenlosen Karten gefunden. Derzeit werden die Türkei (LT..) und die USA unterstützt.', 'ru': 'бесплатные схемы не найдены. Пока поддерживаются Турция (LT..) и США.'},
  'Havalimanı listesi indiriliyor (yaklaşık 12 MB, ayda bir)...': {'en': 'Downloading airport list (about 12 MB, once a month)...', 'de': 'Flughafenliste wird geladen (ca. 12 MB, einmal im Monat)...', 'ru': 'Загрузка списка аэропортов (около 12 МБ, раз в месяц)...'},
  'Havalimanı listesi hazırlanıyor...': {'en': 'Preparing airport list...', 'de': 'Flughafenliste wird vorbereitet...', 'ru': 'Подготовка списка аэропортов...'},
  'Havalimanı listesi indirilemedi. İnternet bağlantını kontrol et.': {'en': 'Airport list could not be downloaded. Check your internet connection.', 'de': 'Flughafenliste konnte nicht geladen werden. Prüfe deine Internetverbindung.', 'ru': 'Не удалось загрузить список аэропортов. Проверьте подключение к интернету.'},
  'Sunucu hatası': {'en': 'Server error', 'de': 'Serverfehler', 'ru': 'Ошибка сервера'},
  'bağlantı hatası': {'en': 'connection error', 'de': 'Verbindungsfehler', 'ru': 'ошибка соединения'},
  'Şimdi güncelle': {'en': 'Update now', 'de': 'Jetzt aktualisieren', 'ru': 'Обновить сейчас'},
  'Bu sürümde APK dosyası yok.': {'en': 'This release has no APK file.', 'de': 'Diese Version enthält keine APK-Datei.', 'ru': 'В этом релизе нет файла APK.'},
  'Kurulum ekranı açılıyor... Açılan pencerede "Güncelle"ye bas.': {'en': 'Opening the installer... Tap "Update" in the window that opens.', 'de': 'Installation wird geöffnet... Tippe im Fenster auf „Aktualisieren“.', 'ru': 'Открывается установщик... Нажмите «Обновить» в появившемся окне.'},
  'Kurulum açılamadı': {'en': 'Installer could not be opened', 'de': 'Installation konnte nicht geöffnet werden', 'ru': 'Не удалось открыть установщик'},
  'ROTA': {'en': 'ROUTE', 'de': 'ROUTE', 'ru': 'МАРШРУТ'},
  'Rota alınamadı (bağlantı)': {'en': 'Route unavailable (connection)', 'de': 'Route nicht abrufbar (Verbindung)', 'ru': 'Маршрут недоступен (связь)'},
  'Seçimi kaldır': {'en': 'Deselect', 'de': 'Auswahl aufheben', 'ru': 'Снять выбор'},
  'HARİTA': {'en': 'MAP', 'de': 'KARTE', 'ru': 'КАРТА'},
  'ÇEVREDEKİ CANLI TRAFİK (40 km)': {'en': 'LIVE TRAFFIC NEARBY (40 km)', 'de': 'LIVE-VERKEHR IN DER NÄHE (40 km)', 'ru': 'ЖИВОЙ ТРАФИК РЯДОМ (40 км)'},
  'Trafik, haritada o an yüklü uçaklardan hesaplanır. Boş görünüyorsa önce "Haritada göster"e bas.': {'en': 'Traffic is calculated from the aircraft currently loaded on the map. If it\'s empty, tap "Show on map" first.', 'de': 'Der Verkehr wird aus den gerade auf der Karte geladenen Flugzeugen berechnet. Ist er leer, zuerst „Auf der Karte zeigen“ tippen.', 'ru': 'Трафик считается по самолётам, загруженным на карте. Если пусто, сначала нажмите «Показать на карте».'},
  'haritada görmek için dokun': {'en': 'tap to see it on the map', 'de': 'tippen für die Karte', 'ru': 'нажмите, чтобы увидеть на карте'},
  'Takip Listesi': {'en': 'Watchlist', 'de': 'Beobachtungsliste', 'ru': 'Список наблюдения'},
  'Çağrı kodu ekle. Uçak havalanınca haber verilir.': {'en': 'Add a callsign. You\'ll be notified when the aircraft takes off.', 'de': 'Rufzeichen hinzufügen. Du wirst beim Abheben benachrichtigt.', 'ru': 'Добавьте позывной. Вы получите уведомление при взлёте.'},
  'Çağrı kodu yaz': {'en': 'Enter a callsign', 'de': 'Rufzeichen eingeben', 'ru': 'Введите позывной'},
  'Liste boş.': {'en': 'The list is empty.', 'de': 'Die Liste ist leer.', 'ru': 'Список пуст.'},
  'Bilgisayar aranıyor... EXE açık mı, aynı Wi-Fi\'de misin?': {'en': 'Looking for the computer... Is the EXE open and are you on the same Wi-Fi?', 'de': 'Computer wird gesucht... Ist die EXE offen und bist du im selben WLAN?', 'ru': 'Поиск компьютера... EXE открыт, вы в той же сети Wi-Fi?'},
  'Bilgisayara ulaşılamıyor': {'en': 'Can\'t reach the computer', 'de': 'Computer nicht erreichbar', 'ru': 'Компьютер недоступен'},
  'EXE açık mı?': {'en': 'Is the EXE open?', 'de': 'Ist die EXE offen?', 'ru': 'EXE открыт?'},
  'Bilgisayara bağlı ✓ · Simülatör kapalı ya da uçuş başlamadı': {'en': 'Connected to computer ✓ · Simulator closed or no flight started', 'de': 'Mit Computer verbunden ✓ · Simulator geschlossen oder kein Flug gestartet', 'ru': 'Связь с компьютером ✓ · Симулятор закрыт или полёт не начат'},
  'Bilgisayardaki EXE üzerinden simülatördeki uçağın.': {'en': 'Your simulator aircraft, via the EXE on your computer.', 'de': 'Dein Simulator-Flugzeug, über die EXE auf dem Computer.', 'ru': 'Ваш самолёт в симуляторе через EXE на компьютере.'},
  'Haritada takip et': {'en': 'Follow on map', 'de': 'Auf der Karte folgen', 'ru': 'Следить на карте'},
  'İzi sil': {'en': 'Clear trail', 'de': 'Spur löschen', 'ru': 'Стереть след'},
  'BAĞLANTI': {'en': 'CONNECTION', 'de': 'VERBINDUNG', 'ru': 'ПОДКЛЮЧЕНИЕ'},
  'Bilgisayar otomatik bulundu': {'en': 'Computer found automatically', 'de': 'Computer automatisch gefunden', 'ru': 'Компьютер найден автоматически'},
  'Telefon ve bilgisayar aynı Wi-Fi\'deyse bilgisayar kendiliğinden bulunur. Bulunmazsa EXE\'nin MSFS sekmesinde yazan adresi buraya gir.': {'en': 'If the phone and computer are on the same Wi-Fi, the computer is found automatically. If not, enter the address shown on the EXE\'s MSFS tab.', 'de': 'Sind Telefon und Computer im selben WLAN, wird der Computer automatisch gefunden. Sonst die Adresse aus dem MSFS-Tab der EXE eingeben.', 'ru': 'Если телефон и компьютер в одной сети Wi-Fi, компьютер найдётся сам. Иначе введите адрес со вкладки MSFS в EXE.'},
  'Bilgisayar adresi (192.168...)': {'en': 'Computer address (192.168...)', 'de': 'Computer-Adresse (192.168...)', 'ru': 'Адрес компьютера (192.168...)'},
  'ICAO kodu yazıp Ara\'ya bas. Türkiye (LT..) ve ABD havalimanları destekleniyor.': {'en': 'Enter an ICAO code and tap Search. Turkish (LT..) and US airports are supported.', 'de': 'ICAO-Code eingeben und Suchen tippen. Türkische (LT..) und US-Flughäfen werden unterstützt.', 'ru': 'Введите код ICAO и нажмите «Поиск». Поддерживаются аэропорты Турции (LT..) и США.'},
  'ICAO kodu': {'en': 'ICAO code', 'de': 'ICAO-Code', 'ru': 'Код ICAO'},
  'Türkiye chartları DHMİ\'nin tek dosyasında. Önce yazılı bilgi sayfaları gelir, chartlar çoğunlukla dosyanın sonlarındadır. Kaydırarak ilerle, iki parmakla yakınlaştır.': {'en': 'Turkish charts are in a single DHMİ file. Text pages come first; the charts are mostly near the end. Scroll through and pinch to zoom.', 'de': 'Türkische Karten sind in einer einzigen DHMİ-Datei. Zuerst kommen Textseiten, die Karten stehen meist am Ende. Scrollen und mit zwei Fingern zoomen.', 'ru': 'Турецкие схемы в одном файле DHMİ. Сначала идут текстовые страницы, схемы обычно в конце. Листайте и масштабируйте двумя пальцами.'},
  'Havalimanları': {'en': 'Airports', 'de': 'Flughäfen', 'ru': 'Аэропорты'},
  'ICAO, IATA, isim ya da şehir yaz. Dokununca hava durumu ve trafik açılır.': {'en': 'Type ICAO, IATA, name or city. Tap a result for weather and traffic.', 'de': 'ICAO, IATA, Name oder Stadt eingeben. Antippen zeigt Wetter und Verkehr.', 'ru': 'Введите ICAO, IATA, название или город. Нажмите — откроются погода и трафик.'},
  'Güncellemeyi kontrol et': {'en': 'Check for updates', 'de': 'Nach Updates suchen', 'ru': 'Проверить обновления'},
  'Güncellemeyi yükle': {'en': 'Install update', 'de': 'Update installieren', 'ru': 'Установить обновление'},
  'Uygulama her açılışta yeni sürüm var mı diye kendisi bakar.': {'en': 'The app checks for a new version every time it opens.', 'de': 'Die App sucht bei jedem Start nach einer neuen Version.', 'ru': 'Приложение проверяет новую версию при каждом запуске.'},
  'Harita': {'en': 'Map', 'de': 'Karte', 'ru': 'Карта'},
  'Güncellemek için tıkla.': {'en': 'Click to update.', 'de': 'Zum Aktualisieren klicken.', 'ru': 'Нажмите, чтобы обновить.'},
  'Güncellemek için dokun.': {'en': 'Tap to update.', 'de': 'Zum Aktualisieren tippen.', 'ru': 'Нажмите, чтобы обновить.'},
  'Güncelle': {'en': 'Update', 'de': 'Aktualisieren', 'ru': 'Обновить'},
  'Kapalıyken de bildir': {'en': 'Notify when closed too', 'de': 'Auch geschlossen melden', 'ru': 'Уведомлять и в закрытом виде'},
  'Program kapalıyken de yeni sürümü Windows bildirimiyle haber verir.': {'en': 'Shows a Windows notification about new versions even when the program is closed.', 'de': 'Meldet neue Versionen per Windows-Benachrichtigung, auch wenn das Programm geschlossen ist.', 'ru': 'Сообщает о новой версии уведомлением Windows, даже когда программа закрыта.'},
  'Uygulama kapalıyken de güncellemeleri bildir': {'en': 'Notify about updates even when the app is closed', 'de': 'Auch bei geschlossener App über Updates informieren', 'ru': 'Сообщать об обновлениях, даже когда приложение закрыто'},
};
