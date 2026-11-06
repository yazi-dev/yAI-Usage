<p align="center"><img src="assets/logo.png" width="96" alt="yAI Usage logosu"></p>

<h1 align="center">yAI Usage</h1>

<p align="center">Claude Code ve Codex limitlerinin ne kadarı kaldı, ne kadar token yaktın?<br>Görev çubuğunun üstünden açılan küçük bir panel. Hesap yok, telemetri yok.</p>

## Kullanım

Tray simgesi bir bakışta söyler: halka, Claude'un 5 saatlik limitinde **kalan** kısmı gösterir ve azaldıkça yeşilden sarıya, sonra kırmızıya döner. Üzerine gelince iki limit de yazar.

| Yaptığın | Sonuç |
|---|---|
| Simgeye **sol tık** | Panel sağ alttan açılır, dışarı tıklayınca veya Esc ile kapanır |
| Paneldeki **raptiye** | Panel açık kalır |
| Simgeye **sağ tık** | Oturum açılışında başlatma ve çıkış |

**Limitler sekmesi:** 5 saatlik ve 7 günlük pencerelerde kalan yüzde, sıfırlanmaya kalan süre ve mevcut hızla yetip yetmeyeceği.

**Tokenler sekmesi:** 7, 30 veya 90 günlük toplam, API fiyatlarıyla karşılığı, günlük grafik ve model dökümü. Grafiğin üzerine gelince o günün ayrıntısı çıkar.

## Kurulum

Python 3.11 veya üstü gerekir, başka paket gerekmez.

```
python install.py
```

Masaüstüne `yAI Usage` kısayolu koyar ve Claude Code'a bağlanır. Geri almak için: `python install.py --uninstall`

## Veri nereden geliyor

| Veri | Kaynak |
|---|---|
| **Claude limitleri** | Claude Code'un status line komutuna verdiği resmi `rate_limits` alanı |
| **Codex limitleri** | Yerel Codex oturum günlükleri |
| **Token sayıları** | `~/.claude/projects` ve `~/.codex/sessions` günlükleri |
| **Fiyatlar** | Herkese açık LiteLLM tablosu, haftada bir indirilir. Pakette çevrimdışı bir kopyası var |

**Oturum jetonu kullanılmaz.** Bazı araçlar limitleri, Claude Code'un giriş jetonunu okuyup belgelenmemiş bir adrese istek atarak alır. Anthropic'in belgeleri bu girişi Claude Code ve kendi uygulamaları için tanımlıyor, bu yüzden yAI Usage `.credentials.json` ve Codex `auth.json` dosyalarına hiç dokunmaz.

Bunun bedeli: Claude limiti **Claude Code bir yanıt aldığında güncellenir**. Araya claude.ai'de sohbet girdiyse sayı bir sonraki Claude Code mesajına kadar eski kalır; panel son okuma zamanını yazar. Sıfırlanma zamanı geçen pencere ise hemen dolu gösterilir.

**Kurulumun dışarıda değiştirdiği tek şey:** `~/.claude/settings.json` içindeki `statusLine.command`. Kendi status line'ın aynen çalışmaya devam eder; araya giren `statusline_wrap.py` yalnızca limit sayılarının bir kopyasını `data/` içine yazar. Önceki ayar `data/settings.backup.json` olarak yedeklenir.

## Gizlilik

- Mesaj içerikleri okunup geçilir, saklanmaz. `data/scan_cache.json` yalnızca zaman, model adı ve token sayısı tutar.
- Tek ağ isteği fiyat tablosu için düz bir GET'tir, hiçbir veri göndermez.
- Claude Code eski günlükleri sildikten sonra bile geçmiş önbellekte kalır, grafik bu yüzden eksilmez.

## Sınırlar

- **Maliyet bir tahmindir, faturan değildir.** Abonelikte bu tutarı ödemezsin; aynı kullanımın API fiyatlarıyla karşılığıdır. Fiyatı bilinmeyen modeller toplam maliyete katılmaz ve panelde ayrıca belirtilir.
- **Yalnızca bu bilgisayar.** Başka cihazlardaki kullanım ve claude.ai sohbetleri token sayılarına girmez.

## Geliştirme

```
python -m unittest discover -s tests
python yaiusage.pyw --dump       # özeti konsola yazar
python yaiusage.pyw --show       # paneli açık başlatır
```
