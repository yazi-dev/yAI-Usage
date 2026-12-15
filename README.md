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

## İçindekiler

- [Claude Code'a kurdur](#claude-codea-kurdur): tek bir mesajı yapıştır, gerisini o yapsın
- [Elle kurulum](#elle-kurulum): Python kurulumundan ilk açılışa adım adım
- [Sorun giderme](#sorun-giderme)

## Claude Code'a kurdur

Claude Code kuruluysa, boş bir klasörde `claude` komutunu çalıştır ve aşağıdaki mesajı olduğu gibi yapıştır. Python yoksa sana ne seçeceğini söyler, projeyi indirir, dener ve kurulumu bitirir. Ayarlarına dokunan tek adımı (`install.py`) senin onayınla, senin çalıştırman için bırakır.

````text
yAI Usage'ı bu Windows bilgisayara kurmama yardım et: https://github.com/yazi-dev/yAI-Usage
Claude Code ve Codex limitlerini, Claude/Codex/Gemini token kullanımını gösteren bir tepsi paneli.

Sırayla yap, her adımda ne yaptığını kısaca söyle:

1. Python 3.11 veya üstü var mı bak: `py --version`. "python" komutuna güvenme, Windows'ta
   Microsoft Store kısayoluna gidebiliyor. Python yoksa veya 3.11'den eskiyse dur ve bana
   python.org kurulumunda şunları seçmemi söyle: "Add python.exe to PATH", "py launcher",
   "tcl/tk and IDLE" (panel Tk ile çiziliyor). Kurduktan sonra terminali yeniden açmamı iste.
2. `tkinter` çalışıyor mu bak: `py -c "import tkinter; print(tkinter.TkVersion)"`.
3. Projeyi kalıcı bir klasöre indir: `%USERPROFILE%\yAI-Usage`. Git varsa
   `git clone https://github.com/yazi-dev/yAI-Usage.git`, yoksa son release'in kaynak zip'ini
   indirip aç. İndirilenler veya geçici klasör kullanma: status line bu klasörü gösterecek.
4. Testleri çalıştır: `py -m unittest discover -s tests`. Hepsi geçmeli.
5. Demoyu aç ki paneli göreyim: `py demo.pyw`. Hiçbir şey kurmaz, okumaz, yazmaz.
6. Kurulumu sen çalıştırma. `install.py` ~/.claude/settings.json içindeki statusLine ayarını
   değiştirir (asıl status line korunur, yedeği alınır). Bana şu komutu, klasörün tam yolunu
   yazarak ver, ben çalıştırayım: `! py "<klasörün tam yolu>/install.py"`
7. Sonra `py yaiusage.pyw --dump` ile özeti göster ve uygulamayı masaüstündeki
   "yAI Usage" kısayolundan başlatmamı söyle. Claude limitlerinin görünmesi için Claude Code'da
   bir mesaj göndermem yeterli.

Kurallar: ~/.claude/.credentials.json ve ~/.codex/auth.json dosyalarını okuma. pip ile paket
kurma, proje yalnızca standart kütüphaneyi kullanıyor. Bir adım başarısız olursa hatayı
olduğu gibi göster ve ne yapmam gerektiğini söyle.
````

Mesaj Türkçe yazıldı ama Claude Code hangi dilde konuşursan o dilde devam eder. Codex veya başka bir ajanla da kullanılabilir; yalnızca 6. adımdaki `!` öneki Claude Code'a özgüdür.

## Elle kurulum

Gerekenler: **Windows 10 veya 11** ve **Python 3.11 ya da üstü**. Başka paket gerekmez. Claude Code limitlerini görmek için Claude Code'un, Codex ve Gemini için de onların kurulu olması yeterli; hiçbiri zorunlu değil.

### 1. Python'u kur

1. [python.org/downloads](https://www.python.org/downloads/windows/) sayfasından **Windows installer (64-bit)** dosyasını indir. Microsoft Store'daki Python yerine bunu kullan; Store sürümü farklı bir klasörde çalışır ve kısayollarla sorun çıkarabilir.
2. Kurulumun ilk ekranında, **"Install Now"a basmadan önce** en alttaki iki kutuyu işaretle:
   - ☑ **Use admin privileges when installing py.exe**
   - ☑ **Add python.exe to PATH**
3. **Install Now** yeterli. **Customize installation** seçersen "Optional Features" ekranında şunlar işaretli kalsın:
   - ☑ **tcl/tk and IDLE**: panel bununla çizilir, kapatırsan uygulama açılmaz
   - ☑ **py launcher**: `py` komutunu getirir
   - ☑ **pip** ve **Documentation** isteğe bağlı, işaretli kalması zarar vermez
4. Kurulum sonunda **"Disable path length limit"** çıkarsa tıklayabilirsin; zorunlu değil.
5. Açık terminalleri kapatıp **yeni bir terminal** aç ve kontrol et:

   ```
   py --version
   ```

   `Python 3.11` veya üstü bir sürüm görmelisin.

> Bu README'deki komutlar `python` yerine `py` kullanır. Windows'ta `python` yazmak bazen Microsoft Store'u açar veya "Python was not found" der; `py` her zaman kurduğun Python'u çalıştırır.

### 2. Projeyi indir

[Releases](https://github.com/yazi-dev/yAI-Usage/releases/latest) sayfasında en son sürümün altındaki **Source code (zip)** dosyasını indir. Zip'i **kalıcı bir klasöre** çıkar, örneğin `C:\Users\<adın>\yAI-Usage`.

İndirilenler klasöründe veya zip'in içinde çalıştırma. Kurulum Claude Code'a bu klasörün yolunu yazar. Klasörü sonradan taşırsan kurulumu yeni yerinde tekrar çalıştırman yeterli.

Git kullanıyorsan: `git clone https://github.com/yazi-dev/yAI-Usage.git`

### 3. Önce dene (isteğe bağlı)

Klasörde `demo.pyw` dosyasına çift tıkla ya da terminalde:

```
py demo.pyw
```

Panel örnek veriyle açılır ve tepside ayrı bir simge olarak durur. Hiçbir dosya okunmaz veya yazılmaz, gerçek uygulamanın yanında da çalışır. Kapatmak için tepsi simgesine sağ tıklayıp **Çıkış**. Tarayıcıda denemek için `web-demo/index.html` dosyasını aç.

### 4. Kur

Klasörde bir terminal aç: Dosya Gezgini'nde klasörün içindeyken adres çubuğuna `cmd` yazıp Enter'a bas. Sonra:

```
py install.py
```

Şuna benzer bir çıktı görmelisin:

```
  connected to Claude Code. Your status line is kept: (none)
  created Desktop shortcut
Done. Start it from the yAI Usage shortcut.
```

Kurulum üç şey yapar: logoyu çizer, Claude Code'un `~/.claude/settings.json` dosyasındaki status line ayarına bağlanır (önce yedek alır, kendi status line'ın çalışmaya devam eder) ve masaüstüne **yAI Usage** kısayolunu koyar. Tekrar çalıştırmak güvenlidir.

### 5. Başlat

1. Masaüstündeki **yAI Usage** kısayoluna çift tıkla. Görev çubuğunun sağında halka şeklinde bir simge belirir. Görünmüyorsa **^** okuna tıkla; simgeyi oradan görev çubuğuna sürükleyebilirsin.
2. Claude Code'da herhangi bir mesaj gönder. Claude limitleri ilk yanıttan sonra panelde görünür.
3. Bilgisayar açılınca kendiliğinden başlasın istersen: simgeye sağ tıkla → **Oturum açılışında başlat**.

### Güncelleme ve kaldırma

- **Güncelleme:** uygulamayı tepsiden kapat, yeni sürümün dosyalarını aynı klasöre kopyala, yeniden başlat. Başka bir klasöre kurarsan `py install.py` eski klasördeki ayarları ve geçmişi taşır.
- **Kaldırma:** önce tepsi menüsünden "Oturum açılışında başlat"ı kapat ve **Çıkış**'a bas. Sonra `py install.py --uninstall` asıl status line'ını geri koyar. Ardından masaüstü kısayolunu ve klasörü silebilirsin.

## Sorun giderme

| Belirti | Çözüm |
|---|---|
| `Python was not found` veya Microsoft Store açılıyor | `python` yerine `py` yaz. `py` de bulunamıyorsa Python kurulumunu yeniden çalıştırıp **Modify** ile "py launcher" seçeneğini işaretle. Düz `python` da çalışsın istersen: Ayarlar → Uygulamalar → Gelişmiş uygulama ayarları → **Uygulama yürütme diğer adları** bölümünde `python.exe` ve `python3.exe`'yi kapat. |
| Kurulumdan sonra `py` bulunamıyor | Terminali kapatıp yeniden aç. Açık terminal yeni ayarları görmez. |
| `No module named 'tkinter'` | Python kurulumunu yeniden çalıştır → **Modify** → **tcl/tk and IDLE**'ı işaretle. |
| Claude limiti "henüz okunmadı" | Claude Code'da bir mesaj gönder. Hâlâ boşsa `py install.py`'yi tekrar çalıştır ve Claude Code'u yeniden başlat. |
| Kısayola tıklayınca bir şey olmuyor | Uygulama zaten çalışıyor olabilir: tepsideki **^** okuna bak. |
| Hata ayrıntısı lazım | `data/yaiusage.log` dosyasına bak ya da `py yaiusage.pyw --dump` çalıştır. |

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
py -m unittest discover -s tests       # 48 test, masaüstüne ve ayarlara dokunmaz
py yaiusage.pyw --dump                 # özeti konsola yazar (--demo ile örnek veri)
py yaiusage.pyw --show                 # paneli açık ve raptiyeli başlatır
py yaiusage.pyw --show --demo --tokens # demo, Tokenler sekmesinde
py web-demo/build.py                   # web demosunu uygulamanın demo verisinden yeniden üretir
```

Proje yalnızca Python'un standart kütüphanesini ve `ctypes`'ı kullanır. Bunun nedeni, Smart App Control açık bilgisayarlarda derlenmiş `.exe` ve üçüncü taraf DLL'lerin engellenebilmesidir. Uygulama imzalı `pythonw.exe` ile çalışır.

## Lisans

[MIT](LICENSE)

---

<sub>**English:** yAI Usage is a small Windows tray panel that shows how much of your Claude Code and Codex rate limits is left, whether your current pace will last until the reset, and your daily Claude Code, Codex and Gemini CLI token use with an API-price estimate. It reads only local logs and the official `rate_limits` field Claude Code passes to its status line; it never touches login tokens. Standard library only. Needs Python 3.11+ from python.org with "tcl/tk and IDLE" and "py launcher" selected. Try it with `py demo.pyw`, install with `py install.py`, or paste the prompt under "Claude Code'a kurdur" into Claude Code. The interface is in Turkish.</sub>
