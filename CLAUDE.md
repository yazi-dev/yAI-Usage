# yAI Usage

Windows tray uygulaması. Sağ alttan açılan küçük panelde Claude Code ve Codex limitlerinin ne kadarının kaldığını ve son günlerdeki token kullanımını gösterir. Hesap yok, telemetri yok.

**Bir işe başlamadan önce:** aşağıdaki "Son güncellemeler" ve "Değiştirme" bölümlerini oku. **İş bitince:** "Son güncellemeler"in başına tarihli bir madde ekle; yeni bir kural ortaya çıktıysa "Değiştirme" bölümüne de yaz.

## Amaç

Kullanıcı tek bakışta şunu görmek istiyor: Claude'da ne kadar hakkım kaldı, ne zaman sıfırlanır, bu hızla yeter mi? Tasarım referansı, kullanıcının gösterdiği bir videodaki "Agents Usage" paneli: görev çubuğunun üstünden açılır, Limitler ve Tokenler sekmeleri vardır. Kullanıcı Türkçe konuşur, arayüz Türkçedir.

## Değiştirme

Bu kararların nedeni var. Kullanıcı açıkça istemedikçe bozma:

- **Claude'un oturum jetonunu kullanma.** `.credentials.json` ve Codex `auth.json` okunmaz, `api/oauth/usage` gibi belgelenmemiş adreslere istek atılmaz. Anthropic'in belgeleri bu girişi Claude Code ve kendi uygulamaları için tanımlıyor. Limit verisi yalnızca status line'a verilen resmi `rate_limits` alanından ve yerel Codex günlüklerinden gelir.
- **Yalnızca standart kütüphane ve ctypes.** Bilgisayarda Smart App Control açık; derlenmiş `.exe` ve üçüncü taraf DLL'ler engellenebiliyor. Uygulama imzalı `pythonw.exe` ile çalışır. Paket veya derleme adımı ekleme.
- **Kullanıcının status line'ı korunur.** `statusline_wrap.py` çıktıyı değiştirmemeli, kendi hatasından dolayı status line'ı asla bozmamalı.
- **Mesaj içeriği saklanmaz.** Önbellekte yalnızca zaman, model adı ve token sayıları olur.
- **Maliyet "tahmin" olarak gösterilir.** Fiyatı bilinmeyen model sıfır sayılmaz, panelde ayrıca belirtilir.
- **Depo herkese açık.** `data/` (kullanım verisi, ayar yedeği) git'e girmemeli. Koda kişisel yol veya veri yazma.
- **Gemini yalnızca token.** Gemini CLI kota bilgisini yerel dosyalara yazmıyor. Limit uydurma veya Google'a istek atma; Limitler sekmesindeki Gemini kartı bunu söyler. Gemini seçeneği yalnızca Gemini günlüğü bulununca görünür.
- **Demo hiçbir şeye dokunmaz.** `--demo` ve `demo.pyw` dosya okumaz, `data/`'ya yazmaz, kayıt defterine dokunmaz, ağa çıkmaz. Ayrı mutex ve tray sınıfıyla gerçek uygulamanın yanında çalışır.
- **Status line komutunda program yolu tırnaklanmaz.** Claude Code onu Git Bash veya PowerShell'le çalıştırır, tırnaklı yol iki kabukta farklı anlam taşır. Boşluk varsa 8.3 kısa ad kullanılır. Düz `python` asla yedek olmaz: bu bilgisayarda Microsoft Store taslağına gidiyor.

## Çalıştırma

```
python -m unittest discover -s tests       # 48 test, masaüstüne dokunmaz
python yaiusage.pyw --dump                 # özet konsola (--demo ile örnek veri)
python yaiusage.pyw --show                 # panel açık başlar, raptiyeli
python yaiusage.pyw --show --demo --tokens # demo, Tokenler sekmesi (ekran görüntüleri böyle alındı)
python demo.pyw                            # çift tıklanabilir demo
python web-demo/build.py                   # web-demo/index.html'i demo verisinden üretir
python install.py                          # bağlar ve kısayol yapar; --uninstall geri alır
```

Bash'te `python` bulunamıyor (Store taslağı); `py -3` kullan.

`install.py`, `~/.claude/settings.json` dosyasını değiştirir. Claude Code'un izin sistemi bunu Claude'un yapmasını engelliyor, **kullanıcı kendisi çalıştırır**: `! python install.py`

## Yapı

| Dosya | Görevi |
|---|---|
| `yaiusage/panel.py` | Tk paneli, açılma ve odak mantığı, çizim, tarama zamanlayıcıları. shadcn/ui zinc tokenleri en üstte |
| `yaiusage/demo.py` | Sabit tohumlu örnek veri: 90 gün, üç durum rengini de gösteren limitler |
| `web-demo/` | `template.html` + `build.py` → `index.html`. Sayılar uygulamanın demo verisinden gelir; elle düzenleme |
| `yaiusage/tray.py` | Win32 tray simgesi, kendi thread'inde; olaylar kuyrukla gelir |
| `yaiusage/logs.py` | Günlükleri artımlı okur, yinelenenleri ayıklar, Codex limitlerini çıkarır. Gemini: `~/.gemini/tmp/<proje>/chats/` altındaki `.jsonl` (eklemeli; aynı mesaj id'si token gelince yeniden yazılır) ve eski `.json` (her seferinde baştan okunur) |
| `yaiusage/stats.py` | Toplama, biçimlendirme, limit pencereleri ve hız tahmini; G/Ç yok, saf mantık |
| `yaiusage/prices.py` | LiteLLM fiyat tablosu; `prices_snapshot.json` çevrimdışı kopyadır |
| `yaiusage/gfx.py` | Saf Python PNG/ICO çizimi: logo, tray halkası; kenarlıklı, şeffaf köşeli yuvarlak şekiller (kart, sekme, rozet, ilerleme, üstü yuvarlak sütun) |
| `statusline_wrap.py` | Bağımsız ve hızlı olmalı; paketi import etmez |

## Dikkat

- Tk bileşenine yalnızca ana thread dokunur. Tarama ve tray olayları `events` kuyruğundan geçer.
- Odak kontrolü Tk'ye değil `GetForegroundWindow`'a sorulur. Tk yanlış sonuç veriyordu ve panel kapanmıyordu.
- Arayüz shadcn/ui'nin görsel dilini izler, ama shadcn React'tir ve Tk'de çalışmaz. Yeni bileşen gerekirse shadcn'deki karşılığının ölçülerini (yarıçap, iç boşluk, renk tokeni) `Panel.shape` ile yeniden çiz.
- Grafik renkleri (`SERIES`, Gemini `#2FA88F` dahil) koyu kart yüzeyi `#111113` için, web demosunun açık tema renkleri `#C2562A`/`#3F63D9`/`#178A72` beyaz için `--pairs all` ile renk körlüğü denetiminden geçti (en kötü çift ΔE 9,8 / 10,8).
- Gemini token anlamı: `input` önbelleği (`cached`) içerir, `tool` ayrıca eklenir, `thoughts` çıktı sayılır. Toplam, Gemini'nin `totalTokenCount`'una eşit olmalı (test var). Biçim gerçek bir Gemini CLI dosyasıyla değil, kaynak koddan doğrulandı; bu bilgisayarda Gemini CLI yok. Değiştirirsen `dataviz` becerisinin doğrulayıcısını yeniden çalıştır. Durum renkleri (`STATUS`) seriler için kullanılmaz.
- Görsel değişiklikten sonra paneli ekran görüntüsüyle kontrol et, yalnızca testlere güvenme.
- Komutları hem yönetici hem normal yetkiyle düşün: geliştirme terminali yönetici olarak açık olabiliyor ve bu, sonuçları değiştirebiliyor.

## Son güncellemeler

En yeni en üstte.

- **2026-12-15, README kurulum rehberi.** Claude Code'a yapıştırılacak kurulum istemi, Python kurulumunda seçilecek kutularla adım adım elle kurulum, sorun giderme tablosu; komutlar `python` yerine `py`. `install.py` artık `~/.claude` yoksa oluşturuyor (Claude Code hiç açılmamışsa kurulum duruyordu). README'deki istem `!` ile çalışacağı için `%USERPROFILE%` kullanmaz.
- **2026-12-15, Gemini desteği.** Gemini CLI token ve maliyeti eklendi (limit yok, bkz. "Değiştirme"). `prices.load` artık indirilen tabloyu çevrimdışı kopyanın üstüne birleştiriyor; çevrimdışı kopya LiteLLM'den yenilendi (204 → 218 model; `gpt-6.3-astra` gibi eksikler artık fiyatlı). Demo ve web demosu Gemini içeriyor, ekran görüntüleri yenilendi. 48 test. v2.1.0 olarak yayımlandı.
- **2026-12-15, ikinci sürüm (`yAI-Usage-v2`, paylaşıma hazır).** İlk sürümden kopyalandı, `data/` ve git geçmişi alınmadı. Arayüz shadcn/ui görünümüne geçti (zinc, kenarlıklı kartlar, TabsList, ilerleme hapları, rozetler, Fluent ikonları, ipucu kartı, üstü yuvarlak sütunlar). Düzeltilen hatalar: boşluklu yolda status line'ın düz `python`'a düşmesi; eski kopyadan geçişte asıl status line'ın kaybolması (artık `install.py` taşır); yarım son satırlı günlükte önbelleğin her taramada yeniden yazılması; kimliksiz kayıtların `None:None` anahtarında birleşmesi; 9,96M → "10,0M" ve $999,996 → "$1000,00" yuvarlamaları; yenile düğmesinin tarama sürerken renk kaybetmesi; kısayol betiğinde `'` içeren yolun bozulması. Eklenenler: `--demo`, `demo.pyw`, `web-demo/`, ekran görüntüleri, MIT lisansı, İngilizce özet. Ekran görüntüleri 100% ölçekte alındı; başka ölçekte bakılmadı. `install.py` henüz bu kopyadan çalıştırılmadı, eski kopya hâlâ bağlı.
- **2026-11-06, ilk sürüm.** Limitler ve Tokenler sekmeleri, kalan limite göre dolan tray halkası, statusline sarmalayıcı, fiyat tablosu. Kullanıcı `install.py`'yi çalıştırdı, gerçek Claude limitleri akıyor. Gerçek fare tıklamasıyla tray testi hâlâ kullanıcıda.

## Sıradaki fikirler

Henüz istenmedi, kullanıcı isterse: limit düşünce bildirim, abonelik ücretiyle karşılaştırma.
