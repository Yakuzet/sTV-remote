# sTV-remote

Samsung Tizen TV'leri **yerel ağ (LAN) üzerinden** kontrol eden kumanda uygulaması (Windows ve Android), komut satırı aracı (`tv`) ve Python kütüphanesi (`samsung_tv_controller`).
TV'nin yerel WebSocket/REST API'sini (port 8001/8002) [`samsungtvws`](https://github.com/xchwarze/samsung-tv-ws-api) ile kullanır. SmartThings veya başka bir bulut servisine ihtiyaç duymaz.

- `tv discover`: ağdaki TV'leri SSDP/UPnP ile bulur. Bulamazsa IP'yi elle girebilirsiniz.
- `tv pair`: TV ekranındaki izin isteğiyle eşleşir ve token'ı `~/.config/samsung-tv-controller/token.json` dosyasına kaydeder (dosya izni `600`).
- Kumanda: güç, ses, kanal, yön tuşları, Enter/Back/Home/Menu, kaynak (HDMI), uygulama açma, tarayıcı.
- `tv info` / `tv status`: model, MAC adresi, güç durumu.
- Wake-on-LAN: standby'daki TV'yi magic packet ile açar.
- Tek bağımlılık `samsungtvws`. Keşif ve WoL standart kütüphaneyle, CLI `argparse` ile yazıldı.
- `TVController` sınıfı başka projelere import edilebilir. CLI bunun üstünde ince bir katmandır.

## sTV-remote uygulaması (Windows / Android)

Dokunmatik ekrana uygun, tuşlu bir kumanda penceresi: güç, Wake-on-LAN ile açma, ses, kanal, yön tuşları, Geri/Ana ekran/Menü, kaynak (HDMI 1–3, TV), Netflix/YouTube/Prime/Disney+/Spotify ve TV bilgisi.

![sTV-remote simgesi](resources/stv_remote-square-192.png)

### Kurulum

- **Windows:** `sTV-remote-0.2.2-windows.zip` dosyasını bir klasöre açın ve `sTV-remote\sTV-remote.exe` dosyasını çalıştırın. Python kurulu olması gerekmez. Exe imzasız olduğu için ilk açılışta Windows SmartScreen uyarı verebilir: *Ek bilgi → Yine de çalıştır*.
- **Android:** APK dosyasını telefona kopyalayın ve açın. Android "bilinmeyen kaynaklardan yükleme" izni ister; dosyayı açtığınız uygulamaya (Dosyalar, Chrome vb.) bu izni verin. Android 9 ve üzeri gerekir.

### İlk kullanım

1. Telefon/bilgisayar TV ile **aynı Wi-Fi ağında** olsun.
2. Ekranın ortasındaki **Bağlan** düğmesine dokunun. Uygulama TV'yi ağda bulur ve eşleştirir; TV ekranındaki izin isteğini 30 saniye içinde onaylayın. İzin bir kez verilir, sonraki açılışlarda tekrar sorulmaz.
3. TV bulunamazsa sağ üstteki **⚙ Ayarlar**'dan **Ağda bul**'a dokunun ya da IP adresini yazıp **Eşleştir**'e dokunun.

Ekranın durumu TV'ye göre değişir:

- **Bağlı değil**: tüm kumanda soluk görünür, ortada **Bağlan** düğmesi vardır.
- **TV kapalı**: yalnızca güç tuşu kullanılabilir ve kırmızı yanıp söner. Dokununca TV açılır (Wake-on-LAN). Bunun için TV'de *Ayarlar → Genel → Ağ → Uzman Ayarları → Mobil ile Aç* açık olmalı. Kablosuz bağlı TV'ler uzun süre kapalı kaldıktan sonra uyanmayabilir.
- **Bağlı**: tüm tuşlar çalışır.

Ayarlar her durumda açılabilir.

### Tuşları düzenleme

**⚙ Ayarlar** ekranında kumandanın küçük bir önizlemesi vardır. **Düzenle**'ye dokununca **Kumanda düzeni** açılır:

- Kumanda gerçekte nasıl görünüyorsa öyle çizilir. Bir tuşa **dokunarak seçin**, **sürükleyerek** istediğiniz yere taşıyın.
- Seçili tuş için alttaki düğmeler: **Önce / Sonra** (bir adım kaydırır), **Alt satır** (bu tuştan sonra yeni satıra geçer), **Düzenle**, **Kopyala**, **Sil**.
- **+ Ekle** seçili tuşun hemen arkasına yeni bir tuş ekler.

**Tuşu düzenle** ekranında üstte tuşun canlı önizlemesi vardır; her değişiklik anında görünür:

- **Ne yapsın?**: *Tuş*, *Uygulama*, *Güç* veya *Yön + OK*. Tuş ya da uygulama, aranabilir bir listeden seçilir. Listede olmayan bir Samsung tuş kodu (`KEY_SLEEP` gibi) ya da uygulama ID'si de elle yazılabilir. Uygulamalar için **TV'deki uygulamaları getir** de kullanılabilir.
- **Görünüm**: ad; *Simge*, *Simge + ad* (geniş) ya da *Sadece ad*; simge tablosundan bir simge (Netflix ve YouTube logoları dahil); yuvarlak, yumuşak kare ya da kare şekil.
- **Boyut**: kaydırıcıyla serbestçe (36–120). Yön tuşlarının boyutu da değiştirilebilir.
- **Renk**: hazır renklerden biri ya da `#FF8800` gibi herhangi bir renk. Açık renklerde yazı ve simge otomatik olarak koyu çizilir.

**Varsayılana dön** düzeni sıfırlar.

Tuşlar sığdıkları kadar yan yana dizilir ve ekrana sığacak şekilde ölçeklenir. Düzen `remote_layout.json` dosyasında saklanır.

**HDMI tuşu** bir sonraki HDMI girişine geçer. 2019 ve sonrası birçok Samsung TV, belirli bir girişe doğrudan geçme komutlarını (`KEY_HDMI1` vb.) yok sayar. Bu yüzden varsayılan düzende yalnızca HDMI tuşu vardır.

Simgeler Google'ın [Material Symbols](https://fonts.google.com/icons) setinden alınmıştır (Apache-2.0). Yeniden üretmek için `tools/make_icons.py` dosyasına bakın.

### Android ana ekran widget'ı

Ana ekranda boş bir yere uzun basın → **Widget'lar** → **sTV-remote**:

- **1x1**: tek tuş (ör. yalnızca Netflix ya da güç).
- **2x2**: dört tuş.

Widget eklenirken kumandadaki tuşlardan hangilerinin görüneceğini seçersiniz. Her widget kendi seçimini saklar, bu yüzden farklı tuşlu birden fazla 1x1 widget ekleyebilirsiniz. Seçimi değiştirmek için widget'a uzun basıp **Yeniden yapılandır**'ı seçin (Android 12+). Widget, uygulamanın eşleşmesini ve ayarlarını kullanır: önce uygulamada bir kez **Bağlan**'a dokunun.

Widget'taki **güç** tuşuna art arda hızlıca dokunarak tam uygulamayı açabilirsiniz. Kaç dokunuş gerektiğini widget'ı eklerken (ya da **Yeniden yapılandır**'da) seçersiniz: 2, 3 (varsayılan), 4, 5 veya **Kapalı**. Bu özellik açıkken güç tuşu, yeni bir dokunuş gelir mi diye yarım saniye bekler; daha az dokunuş TV'yi bir kez açar ya da kapatır. **Kapalı** seçilirse güç tuşu beklemeden çalışır.

Widget'ın Java kodu `android/` klasöründedir. Briefcase bunu `pyproject.toml` üzerinden Android projesine ekler.

Komut satırındaki kısayollar ayrı bir listedir (uygulama ilk açılışta bunları tuş olarak ekler):

```bash
tv shortcut list
tv shortcut add Xbox --input hdmi2
tv shortcut add Nintendo --input hdmi3
tv shortcut add Rehber --key GUIDE
tv shortcut remove Netflix
tv shortcut move Xbox up
tv shortcut run Xbox
tv shortcut reset
```

Windows uygulaması `tv` komutuyla aynı ayar/token dosyalarını kullanır; CLI'de eşleştiyseniz tekrar eşleşmeniz gerekmez. Android uygulaması ayarlarını kendi özel klasöründe tutar.

### Kaynaktan çalıştırma ve derleme

Arayüz [Toga](https://toga.readthedocs.io/) ile yazıldı ([stv_remote/app.py](stv_remote/app.py)); paketleme [Briefcase](https://briefcase.beeware.org/) ile yapılır. Derleme için Python 3.11+ gerekir.

```bash
pip install -e ".[gui,dev]"
python -m stv_remote                     # arayüzü kaynaktan çalıştır (veya: briefcase dev)

briefcase create windows
briefcase build windows                  # build\stv_remote\windows\app\src\sTV-remote.exe
briefcase package windows -p zip --adhoc-sign   # dist\ altına zip
briefcase package windows --adhoc-sign          # dist\ altına .msi kurulum dosyası

briefcase create android                 # ilk seferde JDK 17 + Android SDK indirir (~1-2 GB)
briefcase build android
briefcase package android -p debug-apk   # dist\ altına .apk
```

Android derlemesi `Illegal character [?] in path ... \bin\py` hatasıyla durursa PATH'teki başka bir programın `py` aracı (ör. Jan) Chaquopy'yi şaşırtıyor demektir. Komutu Git Bash'ten çalıştırın veya o klasörü PATH'ten çıkarın.

Telefon USB ile bağlı ve USB hata ayıklama açıksa `briefcase run android` uygulamayı doğrudan yükleyip çalıştırır.

## Gereksinimler

- Python 3.10+ (CLI ve kütüphane); uygulamayı derlemek için 3.11+
- 2016 ve sonrası Samsung Tizen TV (K/M/N/R/T/A/B/C/S serisi vb.). 2017+ modeller port 8002 (SSL + token) kullanır, 2016 modelleri port 8001 kullanır. `tv pair` bunu TV'nin bildirdiği `TokenAuthSupport` değerine göre kendisi seçer.
- Bilgisayar ve TV **aynı alt ağda** olmalı. TV, farklı VLAN veya alt ağdan gelen WebSocket bağlantılarını kabul etmez.

## Kurulum

```bash
git clone https://github.com/Yakuzet/sTV-remote.git
cd sTV-remote
python -m venv .venv
# Linux/macOS:
source .venv/bin/activate
# Windows (PowerShell):
.venv\Scripts\Activate.ps1

pip install -e .            # yalnızca gerekli bağımlılık (samsungtvws)
pip install -e ".[dev]"     # + pytest
pip install -e ".[full]"    # + samsungtvws[async,encrypted] (async istemci, 2014-15 şifreli API)
```

Kurulumdan sonra `tv` komutu kullanılabilir. `python -m samsung_tv_controller ...` de aynı işi yapar.

> Paketin kendi kodu `async` ve `encrypted` eklentilerini kullanmıyor. Bağımlılıkları az tutmak için bunlar `full` eklentisine alındı. Bu eklentiler `aiohttp`, `websockets` ve `cryptography` paketlerini çeker.

## TV ayarları

Menü adları modele ve yıla göre biraz değişebilir.

1. **TV'yi ve bilgisayarı aynı ağa bağlayın.** Router'da "AP/Client isolation" veya "misafir ağı" açıksa bağlantı çalışmaz.
2. **Bağlantı izni:** *Ayarlar → Genel → Harici Aygıt Yöneticisi → Aygıt Bağlantı Yöneticisi* (*Settings → General → External Device Manager → Device Connection Manager*)
   - **Erişim Bildirimi (Access Notification):** "Yalnızca ilk sefer" (*First Time Only*) seçin. "Her zaman sor" seçiliyse TV her bağlantıda izin ister.
   - **Aygıt Listesi (Device List):** Eşleşmeden sonra `SamsungTVController` burada görünür. "Reddet" seçilmişse buradan silin veya izin verin.
3. **Wake-on-LAN için** (opsiyonel): *Ayarlar → Genel → Ağ → Uzman Ayarları* altında
   - **Mobil ile Aç / Power On with Mobile** (bazı modellerde *IP Remote* veya *Wake-on-LAN*) → **Açık**.
   - WoL, Wi-Fi'da modele göre çalışmayabilir. Kablolu (Ethernet) bağlantıda daha güvenilirdir. Wi-Fi'da TV'nin `wifiMac` adresi kullanılır.
4. TV'ye router'dan **sabit IP (DHCP rezervasyonu)** vermeniz önerilir.

## Kullanım

```bash
tv discover                  # TV'leri bul, birini varsayılan olarak kaydet
tv pair                      # TV ekranındaki izni 30 sn içinde onaylayın
tv info                      # model, MAC, güç durumu (eşleşme gerekmez)
tv status                    # on/off yazar; çıkış kodu 0 = açık, 3 = kapalı

tv key VOLUP                 # tek tuş
tv key VOLUP -n 5            # 5 kez
tv key up up right enter     # sırayla birden fazla tuş
tv key POWER --hold 3        # tuşu basılı tut (Frame TV'de tam kapatma)
tv vol up 3
tv vol mute
tv ch up
tv ch 105
tv source hdmi1              # tv, hdmi, hdmi1..hdmi4, menu
tv app netflix               # netflix, youtube, prime, disney, spotify, appletv, plex, browser
tv app 3201907018807         # veya doğrudan app ID
tv app youtube --rest        # WebSocket yerine REST ile başlat
tv apps                      # yüklü uygulamalar (her modelde desteklenmez)
tv browser https://example.com

tv power                     # aç/kapa (KEY_POWER)
tv power off
tv power on --wait 30        # açık değilse WoL gönderir, 30 sn açılmasını bekler
tv wake                      # yalnızca WoL paketi gönder

tv config show
tv config set mac AA:BB:CC:DD:EE:FF
tv config set wol_broadcast 192.168.1.255
tv config set port 8001
tv unpair                    # kayıtlı token'ı sil
```

Genel seçenekler: `--host IP` (kayıtlı TV yerine), `--port 8001|8002`, `--timeout SN`, `-v` (debug log).

Tuş isimleri büyük/küçük harf duyarsızdır. `VOLUP`, `volup` ve `KEY_VOLUP` aynı tuştur. Tanınmayan isimler `KEY_` ön ekiyle olduğu gibi gönderilir (ör. `tv key AMBIENT` → `KEY_AMBIENT`). Kısa adların listesi [keys.py](samsung_tv_controller/keys.py) dosyasındadır.

**Çıkış kodları:** `0` başarılı, `1` genel hata/yapılandırma, `2` geçersiz kullanım, `3` TV'ye ulaşılamadı/zaman aşımı, `4` eşleşme reddedildi.

### Dosyalar

| Dosya | İçerik |
|---|---|
| `~/.config/samsung-tv-controller/config.json` | host, port, MAC, istemci adı, timeout |
| `~/.config/samsung-tv-controller/token.json` | TV başına token, izin `600` (klasör `700`) |

`SAMSUNG_TV_CONFIG_DIR` ortam değişkeniyle klasörü değiştirebilirsiniz. Windows'ta yol `C:\Users\<kullanıcı>\.config\samsung-tv-controller\` olur. Windows `chmod 600` uygulamaz, dosya yalnızca kullanıcı profilinizin izinleriyle korunur.

Token hiçbir zaman ekrana veya loga yazılmaz. `samsungtvws` token'ı INFO/DEBUG seviyesinde logladığı için CLI bu kütüphanenin loglarını `-v` ile bile WARNING seviyesinde tutar. Token dosyaları `.gitignore` içindedir.

## Kütüphane olarak kullanım

```python
from samsung_tv_controller import TVController, TVError, TVUnreachableError

# config.json + token.json'dan oku
with TVController.from_config() as tv:
    tv.volume_up(3)
    tv.source("hdmi2")
    tv.launch_app("youtube")
    print(tv.info().model)

# veya açıkça
from samsung_tv_controller import TokenStore
tv = TVController("192.168.1.50", port=8002, mac="aa:bb:cc:dd:ee:ff",
                  token_store=TokenStore(), timeout=5)
try:
    tv.power_on(wait=30)
    tv.send_key("KEY_HOME")
except TVUnreachableError:
    print("TV kapalı ya da ağda değil")
except TVError as exc:
    print(f"Hata: {exc}")
finally:
    tv.close()
```

Bağlantı ilk komutta açılır ve `close()` çağrılana (veya `with` bloğu bitene) kadar açık kalır. Bağlantı koparsa bir sonraki komut bir kez yeniden bağlanmayı dener.

Hata sınıfları (hepsi `TVError` alt sınıfıdır):

| Sınıf | Ne zaman |
|---|---|
| `TVConfigError` | host/MAC yok, config dosyası bozuk |
| `TVUnreachableError` | TV kapalı, IP yanlış, bağlantı reddedildi |
| `TVTimeoutError` | (`TVUnreachableError` alt sınıfı) zaman aşımı |
| `TVConnectionLostError` | açık bağlantı koptu (yeniden denemeden sonra) |
| `TVPairingError` | izin reddedildi / onaylanmadı / token geçersiz |
| `TVCommandError` | TV beklenmeyen cevap verdi, komut desteklenmiyor |

## Testler

```bash
pip install -e ".[dev]"
pytest
```

Birim testler ağa bağlanmaz: `samsungtvws`, soketler ve HTTP mock'lanır. Testler gerçek config klasörüne dokunmaz.

## Gerçek TV ile test adımları

Aşağıdaki adımları sırayla uygulayın. Her adımda beklenen sonuç yazılı.

1. **Keşif:** TV açıkken `tv discover` çalıştırın.
   Beklenen: TV'nin IP, model ve MAC bilgisi listelenir. `1` yazıp varsayılan olarak kaydedin.
   Liste boşsa TV'nin IP'sini (*Ayarlar → Genel → Ağ → Ağ Durumu*) elle girin.
2. **Bilgi:** `tv info`
   Beklenen: `Model`, `MAC`, `Power on` ve `Token auth True` (2017+ modellerde) görünür.
3. **Eşleşme:** `tv pair`
   Beklenen: TV ekranında izin penceresi çıkar. "İzin ver" dedikten sonra terminalde `Paired. Token saved to ...` yazar.
   Kontrol: `token.json` oluştu mu? Linux/macOS'ta `ls -l ~/.config/samsung-tv-controller/` komutu `-rw-------` göstermeli.
4. **Token tekrar kullanımı:** `tv key HOME`
   Beklenen: Ana ekran açılır ve TV **tekrar izin sormaz**.
5. **Tuşlar:** `tv vol up 2`, `tv vol mute`, `tv key up down left right enter back`, `tv key menu`
6. **Kanal/Kaynak:** `tv ch up`, `tv ch 5` (anten/kablo bağlıysa), `tv source hdmi1`, `tv source menu`
7. **Uygulamalar:** `tv app youtube`, `tv app netflix`, `tv apps`
   `tv apps` bazı modellerde boş dönebilir veya hata verebilir. Bu normaldir, uygulama ID'leri için bkz. sorun giderme.
8. **Kapatma:** `tv power off` (birkaç saniye sonra) → `tv status` `off` yazmalı ve çıkış kodu 3 olmalı.
9. **Wake-on-LAN:** TV kapalıyken `tv power on --wait 30`
   Beklenen: TV açılır ve komut `Turning on...` yazar. Açılmazsa bkz. sorun giderme.
10. **Hata mesajları:**
    - TV'nin fişi çekiliyken `tv key HOME` → `Error: ... Is the TV on ...` mesajı, çıkış kodu 3.
    - Yanlış IP: `tv --host 192.168.1.250 info` → ulaşılamadı mesajı, çıkış kodu 3.
    - TV'de *Aygıt Listesi*'nden cihazı "Reddet" yapıp `tv key HOME` → `Pairing error`, çıkış kodu 4.
    - Bağlantı kopması (Python'dan): bir `TVController` açın, bir tuş gönderin, TV'nin Wi-Fi'ını kapatıp açın, tekrar tuş gönderin. Beklenen: sessizce yeniden bağlanır.

Çıkış kodunu PowerShell'de `$LASTEXITCODE`, bash'te `echo $?` ile görebilirsiniz.

Sonuçları (TV modeli, yılı, hangi adımın çalışıp çalışmadığı) issue olarak paylaşırsanız uyumluluk listesine eklenir.

## Sorun giderme

| Belirti | Çözüm |
|---|---|
| `tv discover` hiçbir şey bulmuyor | Aynı alt ağda olduğunuzu kontrol edin. Güvenlik duvarı UDP 1900'ü (SSDP) engelliyor olabilir, Windows'ta ilk çalıştırmada Python'a "Özel ağ" izni verin. IP'yi elle girin veya `--host` kullanın. |
| `Timed out` / `unreachable` | TV kapalı veya derin standby'da. `tv info` ile REST'e ulaşılıyor mu bakın. VPN açıksa kapatın. |
| Her komutta TV izin soruyor | *Erişim Bildirimi*'ni "Yalnızca ilk sefer" yapın. Token kaydedildi mi kontrol edin (`tv config path`). |
| `Pairing error ... refused` | TV'de *Aygıt Listesi*'nden `SamsungTVController`'ı silin veya "İzin ver" yapın, sonra `tv unpair && tv pair`. |
| `prompt ... not answered in time` | `tv pair --wait 60` ile daha uzun bekleyin. |
| 2016 ve öncesi model bağlanmıyor | `tv config set port 8001`. 2014-2015 (H/J serisi) modeller şifreli API kullanır, bu proje onları henüz desteklemiyor. |
| `tv app netflix` açılmıyor | Uygulama ID'leri bölgeye/yıla göre değişir. `tv apps` ile ID'yi bulun ve `tv app <ID>` kullanın. `--rest` seçeneğini deneyin. |
| `tv apps` hata veriyor | Bazı modeller bu isteği desteklemez. |
| Wake-on-LAN çalışmıyor | TV'de *Mobil ile Aç* ayarını açın. `tv config set wol_broadcast 192.168.1.255` ile alt ağ broadcast adresini deneyin. MAC'in doğru olduğunu `tv info` ile doğrulayın. TV tamamen kapalıysa (uzun süre standby, fiş çekilmiş) WoL çalışmaz. |
| Frame TV `power off` ile Art Mode'a geçiyor | `tv key POWER --hold 3` kullanın. |
| Ayrıntı görmek | `tv -v ...` ile debug log alın. |

## Lisans

MIT, bkz. [LICENSE](LICENSE). Bağımlılık olan `samsungtvws` LGPL-3.0 lisanslıdır. Bu proje onu değiştirmeden, ayrı bir paket olarak kullanır.
