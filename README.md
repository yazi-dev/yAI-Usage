<p align="center"><img src="assets/logo.png" width="88" alt="yAI Usage logosu"></p>

<h1 align="center">yAI Usage</h1>

<p align="center">Claude Code ve Codex limitlerinin ne kadarı kaldı, bu hızla yeter mi? Claude, Codex ve Gemini'de ne kadar token yaktın?<br>
Windows görev çubuğunun üstünden açılan küçük bir panel. Hesap yok, telemetri yok, paket yok.</p>

<p align="center">
  <img src="assets/screenshots/demo-limits.png" width="320" alt="Limitler sekmesi: Claude ve Codex için 5 saatlik ve 7 günlük pencerelerde kalan yüzde">
  &nbsp;
  <img src="assets/screenshots/demo-tokens.png" width="320" alt="Tokenler sekmesi: toplam token, tahmini maliyet, günlük grafik ve model dökümü">
</p>

<p align="center"><sub>Ekran görüntüleri demo modundan alındı, sayılar örnek veridir.</sub></p>

## Önce dene

Kurmadan, hiçbir şeye dokunmadan:

```
python demo.pyw
```

Panel örnek veriyle açılır ve tepside ayrı bir simge olarak durur. Hiçbir dosya okunmaz veya yazılmaz, gerçek uygulamanın yanında da çalışır. Kapatmak için tepsi simgesine sağ tıklayıp **Çıkış**.

Tarayıcıda denemek için `web-demo/index.html` dosyasını aç. Aynı demo verisini aynı sayılarla gösterir.

## Kurulum

Windows 10 veya 11 ve Python 3.11 ya da üstü gerekir. Başka paket gerekmez.

```
python install.py
```

Masaüstüne `yAI Usage` kısayolu koyar ve Claude Code'a bağlanır. Geri almak için: `python install.py --uninstall`

Daha önce başka bir klasörden kurduysan, `install.py` eski kopyanın asıl status line ayarını, geçmiş önbelleğini ve son limit okumasını bu klasöre taşır. Eski kopyayı önce tepsiden kapat.

## Kullanım

Tepsi simgesi bir bakışta durumu gösterir. Halka, Claude'un 5 saatlik limitinde **kalan** kısmı gösterir; limit azaldıkça yeşilden sarıya, sonra kırmızıya döner. Üzerine gelince iki limit de yazar.

| Yaptığın | Sonuç |
|---|---|
| Simgeye **sol tık** | Panel sağ alttan açılır, dışarı tıklayınca veya Esc ile kapanır |
| Paneldeki **raptiye** | Panel açık kalır |
| Simgeye **sağ tık** | Oturum açılışında başlatma ve çıkış |

**Limitler:** 5 saatlik ve 7 günlük pencerelerde kalan yüzde, sıfırlanmaya kalan süre ve mevcut hızla yetip yetmeyeceği. Azalan ve kritik limitler rozetle işaretlenir.

**Tokenler:** 7, 30 veya 90 günlük toplam, API fiyatlarıyla karşılığı, günlük grafik ve model dökümü. Grafiğin üzerine gelince o günün ayrıntısı çıkar. Claude Code, Codex ve Gemini CLI ayrı ayrı veya birlikte gösterilir. Gemini seçeneği, bilgisayarda Gemini CLI günlüğü bulununca çıkar.

**Gemini için limit yok.** Gemini CLI kalan kotasını yerel dosyalara yazmıyor. Bu yüzden Gemini yalnızca token ve maliyetle görünür, Limitler sekmesinde bunu söyleyen bir kart durur.

## Veri nereden geliyor

| Veri | Kaynak |
|---|---|
| **Claude limitleri** | Claude Code'un status line komutuna verdiği resmi `rate_limits` alanı |
| **Codex limitleri** | Yerel Codex oturum günlükleri |
| **Token sayıları** | `~/.claude/projects`, `~/.codex/sessions` ve `~/.gemini/tmp/*/chats` günlükleri |
| **Fiyatlar** | Herkese açık LiteLLM tablosu, haftada bir indirilir. Pakette çevrimdışı bir kopyası var |

**Oturum jetonu kullanılmaz.** Bazı araçlar limitleri, Claude Code'un giriş jetonunu okuyup belgelenmemiş bir adrese istek atarak alır. Anthropic'in belgeleri bu girişi Claude Code ve kendi uygulamaları için tanımlıyor. Bu yüzden yAI Usage `.credentials.json` ve Codex `auth.json` dosyalarına hiç dokunmaz.

Bunun bedeli şu: Claude limiti **Claude Code bir yanıt aldığında güncellenir**. Araya claude.ai'de sohbet girdiyse sayı bir sonraki Claude Code mesajına kadar eski kalır, panel de son okuma zamanını yazar. Sıfırlanma zamanı geçmiş bir pencere hemen dolu gösterilir.

**Kurulumun dışarıda değiştirdiği tek şey** `~/.claude/settings.json` içindeki `statusLine.command` ayarıdır. Kendi status line'ın aynen çalışmaya devam eder. Araya giren `statusline_wrap.py` yalnızca limit sayılarının bir kopyasını `data/` klasörüne yazar. Önceki ayar `data/settings.backup.json` olarak yedeklenir.

## Gizlilik

- Mesaj içerikleri okunup geçilir, saklanmaz. `data/scan_cache.json` yalnızca zaman, model adı ve token sayısı tutar.
- Tek ağ isteği fiyat tablosu için yapılan düz bir GET isteğidir ve hiçbir veri göndermez.
- Claude Code ve Gemini CLI eski günlükleri sildikten sonra bile (ikisi de varsayılan olarak 30 gün tutar) geçmiş önbellekte kalır, grafik bu yüzden eksilmez.

## Sınırlar

- **Maliyet bir tahmindir, faturan değildir.** Abonelikte bu tutarı ödemezsin; gösterilen, aynı kullanımın API fiyatlarıyla karşılığıdır. Fiyatı bilinmeyen modeller toplama katılmaz ve panelde ayrıca belirtilir.
- **Yalnızca bu bilgisayar.** Başka cihazlardaki kullanım ve claude.ai sohbetleri token sayılarına girmez.
- **Yalnızca Windows.** Tepsi simgesi ve panel Win32 API'leriyle çizilir.

## Arayüz

Panel, [shadcn/ui](https://ui.shadcn.com)'nin görsel dilini izler: zinc renkleri, kenarlıklı kartlar, sekme listesi, hap şeklinde ilerleme çubukları, rozetler ve grafik ipucu kartı. shadcn bir React kütüphanesi olduğu için Tk içinde doğrudan çalışamaz. Bu yüzden renkleri ve şekilleri `yaiusage/gfx.py` ile saf Python'da yeniden çizilir. Web demosu aynı renkleri CSS'te kullanır.

Grafiğin üç rengi, her ikili karşılaştırmada renk körlüğü denetiminden geçti (en kötü çift: koyu yüzeyde ΔE 9,8, açık yüzeyde 10,8).

## Geliştirme

```
python -m unittest discover -s tests       # 48 test, masaüstüne ve ayarlara dokunmaz
python yaiusage.pyw --dump                 # özeti konsola yazar (--demo ile örnek veri)
python yaiusage.pyw --show                 # paneli açık ve raptiyeli başlatır
python yaiusage.pyw --show --demo --tokens # demo, Tokenler sekmesinde
python web-demo/build.py                   # web demosunu uygulamanın demo verisinden yeniden üretir
```

Proje yalnızca Python'un standart kütüphanesini ve `ctypes`'ı kullanır. Bunun nedeni, Smart App Control açık bilgisayarlarda derlenmiş `.exe` ve üçüncü taraf DLL'lerin engellenebilmesidir. Uygulama imzalı `pythonw.exe` ile çalışır.

## Lisans

[MIT](LICENSE)

---

<sub>**English:** yAI Usage is a small Windows tray panel that shows how much of your Claude Code and Codex rate limits is left, whether your current pace will last until the reset, and your daily Claude Code, Codex and Gemini CLI token use with an API-price estimate. It reads only local logs and the official `rate_limits` field Claude Code passes to its status line; it never touches login tokens. Standard library only. Try it with `python demo.pyw`; the interface is in Turkish.</sub>
