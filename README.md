# sTV-remote

A remote control app (Windows and Android), a command-line tool (`tv`) and a Python library (`samsung_tv_controller`) for controlling Samsung Tizen TVs **over the local network (LAN)**.
It talks to the TV's local WebSocket/REST API (ports 8001/8002) through [`samsungtvws`](https://github.com/xchwarze/samsung-tv-ws-api). No SmartThings or any other cloud service is needed.

<sub>⚠️ The app's interface is currently in Turkish only. English is coming soon.</sub>

- `tv discover`: finds TVs on the network via SSDP/UPnP. If none are found, you can enter the IP manually.
- `tv pair`: pairs through the permission prompt on the TV screen and saves the token to `~/.config/samsung-tv-controller/token.json` (file mode `600`).
- Remote: power, volume, channel, arrow keys, Enter/Back/Home/Menu, source (HDMI), launching apps, browser.
- `tv info` / `tv status`: model, MAC address, power state.
- Wake-on-LAN: turns on a TV in standby with a magic packet.
- The only dependency is `samsungtvws`. Discovery and WoL use the standard library; the CLI uses `argparse`.
- The `TVController` class can be imported into other projects. The CLI is a thin layer on top of it.

## sTV-remote app (Windows / Android)

A touch-friendly remote window with buttons: power, turn on via Wake-on-LAN, volume, channel, arrow keys, Back/Home/Menu, source (HDMI 1–3, TV), Netflix/YouTube/Prime/Disney+/Spotify and TV info.

![sTV-remote icon](resources/stv_remote-square-192.png)

### Installation

- **Windows:** Extract `sTV-remote-<version>-windows.zip` into a folder and run `sTV-remote\sTV-remote.exe`. Python does not need to be installed. The exe is unsigned, so Windows SmartScreen may warn on first launch: *More info → Run anyway*.
- **Android:** Copy the APK to the phone and open it. Android asks for permission to install from unknown sources; grant it to the app you opened the file with (Files, Chrome, etc.). Android 9 or later is required.

### First use

1. Make sure the phone/computer is on the **same Wi-Fi network** as the TV.
2. Tap the **Bağlan** (Connect) button in the middle of the screen. The app finds the TV on the network and pairs with it; accept the permission prompt on the TV within 30 seconds. Permission is granted once and is not asked again on later launches.
3. If the TV is not found, open **⚙ Ayarlar** (Settings) in the top right and tap **Ağda bul** (Find on network), or type the IP address and tap **Eşleştir** (Pair).

The screen changes with the TV's state:

- **Not connected**: the whole remote is dimmed and a **Bağlan** (Connect) button is shown in the middle.
- **TV off**: only the power button is usable and it blinks red. Tapping it turns the TV on (Wake-on-LAN). This needs *Settings → General → Network → Expert Settings → Power On with Mobile* enabled on the TV. TVs on Wi-Fi may not wake after being off for a long time.
- **Connected**: all buttons work.

Settings can be opened in any state.

### Editing the buttons

The **⚙ Ayarlar** (Settings) screen shows a small preview of the remote. Tapping **Düzenle** (Edit) opens the **Kumanda düzeni** (Remote layout) screen:

- The remote is drawn exactly as it looks. **Tap** a button to select it and **drag** it wherever you want.
- Buttons for the selected key: **Önce / Sonra** (move one step back/forward), **Alt satır** (start a new row after this key), **Düzenle** (Edit), **Kopyala** (Copy), **Sil** (Delete).
- **+ Ekle** (Add) inserts a new key right after the selected one.

The **Tuşu düzenle** (Edit key) screen shows a live preview of the key at the top; every change appears immediately:

- **Action**: *Key*, *App*, *Power* or *D-pad + OK*. Keys and apps are picked from a searchable list. A Samsung key code that is not in the list (such as `KEY_SLEEP`) or an app ID can also be typed in. For apps, you can also fetch the apps installed on the TV.
- **Appearance**: name; *Icon*, *Icon + name* (wide) or *Name only*; an icon from the icon table (including Netflix and YouTube logos); round, rounded-square or square shape.
- **Size**: freely with a slider (36–120). The size of the arrow keys can be changed too.
- **Color**: one of the preset colors or any color like `#FF8800`. On light colors, text and icons are drawn dark automatically.

**Reset to default** resets the layout.

Keys are laid out side by side as far as they fit and are scaled to fit the screen. The layout is stored in `remote_layout.json`.

The **HDMI key** switches to the next HDMI input. Many 2019+ Samsung TVs ignore commands that jump straight to a specific input (`KEY_HDMI1`, etc.), so the default layout has only the HDMI key.

Icons come from Google's [Material Symbols](https://fonts.google.com/icons) set (Apache-2.0). See `tools/make_icons.py` to regenerate them.

### Android home screen widget

Long-press an empty spot on the home screen → **Widgets** → **sTV-remote**:

- **1x1**: a single key (e.g. just Netflix or power).
- **2x2**: four keys.

When adding the widget, you choose which keys from the remote it shows. Each widget keeps its own selection, so you can add several 1x1 widgets with different keys. To change the selection, long-press the widget and choose **Reconfigure** (Android 12+). The widget uses the app's pairing and settings: tap **Bağlan** (Connect) in the app once first.

You can open the full app by tapping the widget's **power** key several times quickly. You choose how many taps it takes when adding the widget (or in **Reconfigure**): 2, 3 (default), 4, 5 or **Off**. While this is on, the power key waits half a second for another tap; fewer taps turn the TV on or off once. With **Off**, the power key works without waiting.

The widget's Java code is in the `android/` folder. Briefcase adds it to the Android project through `pyproject.toml`.

Command-line shortcuts are a separate list (the app adds them as keys on first launch):

```bash
tv shortcut list
tv shortcut add Xbox --input hdmi2
tv shortcut add Nintendo --input hdmi3
tv shortcut add Guide --key GUIDE
tv shortcut remove Netflix
tv shortcut move Xbox up
tv shortcut run Xbox
tv shortcut reset
```

The Windows app uses the same settings/token files as the `tv` command; if you paired in the CLI, you don't need to pair again. The Android app keeps its settings in its own private folder.

### Running and building from source

The interface is written with [Toga](https://toga.readthedocs.io/) ([stv_remote/app.py](stv_remote/app.py)); packaging is done with [Briefcase](https://briefcase.beeware.org/). Building requires Python 3.11+.

```bash
pip install -e ".[gui,dev]"
python -m stv_remote                     # run the UI from source (or: briefcase dev)

briefcase create windows
briefcase build windows                  # build\stv_remote\windows\app\src\sTV-remote.exe
briefcase package windows -p zip --adhoc-sign   # zip under dist\
briefcase package windows --adhoc-sign          # .msi installer under dist\

briefcase create android                 # downloads JDK 17 + Android SDK the first time (~1-2 GB)
briefcase build android
briefcase package android -p debug-apk   # .apk under dist\
```

If the Android build stops with `Illegal character [?] in path ... \bin\py`, another program's `py` tool on the PATH (e.g. Jan) is confusing Chaquopy. Run the command from Git Bash or remove that folder from the PATH.

If the phone is connected over USB with USB debugging on, `briefcase run android` installs and runs the app directly.

## Requirements

- Python 3.10+ (CLI and library); 3.11+ to build the app
- A 2016 or newer Samsung Tizen TV (K/M/N/R/T/A/B/C/S series, etc.). 2017+ models use port 8002 (SSL + token), 2016 models use port 8001. `tv pair` picks this itself based on the `TokenAuthSupport` value the TV reports.
- The computer and the TV must be on the **same subnet**. The TV does not accept WebSocket connections from a different VLAN or subnet.

## Installation

```bash
git clone https://github.com/Yakuzet/sTV-remote.git
cd sTV-remote
python -m venv .venv
# Linux/macOS:
source .venv/bin/activate
# Windows (PowerShell):
.venv\Scripts\Activate.ps1

pip install -e .            # required dependency only (samsungtvws)
pip install -e ".[dev]"     # + pytest
pip install -e ".[full]"    # + samsungtvws[async,encrypted] (async client, 2014-15 encrypted API)
```

After installation the `tv` command is available. `python -m samsung_tv_controller ...` does the same.

> The package's own code does not use the `async` and `encrypted` extras. To keep dependencies few, they were moved into the `full` extra. These extras pull in `aiohttp`, `websockets` and `cryptography`.

## TV settings

Menu names can vary slightly by model and year.

1. **Connect the TV and the computer to the same network.** If "AP/Client isolation" or a "guest network" is enabled on the router, the connection will not work.
2. **Connection permission:** *Settings → General → External Device Manager → Device Connection Manager*
   - **Access Notification:** choose *First Time Only*. With "Always ask", the TV asks for permission on every connection.
   - **Device List:** after pairing, `SamsungTVController` appears here. If it was set to "Deny", delete it here or allow it.
3. **For Wake-on-LAN** (optional): under *Settings → General → Network → Expert Settings*
   - **Power On with Mobile** (on some models *IP Remote* or *Wake-on-LAN*) → **On**.
   - Depending on the model, WoL may not work over Wi-Fi. It is more reliable over a wired (Ethernet) connection. Over Wi-Fi, the TV's `wifiMac` address is used.
4. Giving the TV a **static IP (DHCP reservation)** on the router is recommended.

## Usage

```bash
tv discover                  # find TVs, save one as the default
tv pair                      # accept the prompt on the TV within 30 s
tv info                      # model, MAC, power state (no pairing needed)
tv status                    # prints on/off; exit code 0 = on, 3 = off

tv key VOLUP                 # single key
tv key VOLUP -n 5            # 5 times
tv key up up right enter     # several keys in sequence
tv key POWER --hold 3        # hold the key (full power-off on Frame TVs)
tv vol up 3
tv vol mute
tv ch up
tv ch 105
tv source hdmi1              # tv, hdmi, hdmi1..hdmi4, menu
tv app netflix               # netflix, youtube, prime, disney, spotify, appletv, plex, browser
tv app 3201907018807         # or an app ID directly
tv app youtube --rest        # launch over REST instead of WebSocket
tv apps                      # installed apps (not supported on every model)
tv browser https://example.com

tv power                     # toggle (KEY_POWER)
tv power off
tv power on --wait 30        # sends WoL if not on, waits 30 s for it to turn on
tv wake                      # only send the WoL packet

tv config show
tv config set mac AA:BB:CC:DD:EE:FF
tv config set wol_broadcast 192.168.1.255
tv config set port 8001
tv unpair                    # delete the saved token
```

Global options: `--host IP` (instead of the saved TV), `--port 8001|8002`, `--timeout SEC`, `-v` (debug log).

Key names are case-insensitive. `VOLUP`, `volup` and `KEY_VOLUP` are the same key. Unknown names are sent as-is with a `KEY_` prefix (e.g. `tv key AMBIENT` → `KEY_AMBIENT`). The list of short names is in [keys.py](samsung_tv_controller/keys.py).

**Exit codes:** `0` success, `1` general error/configuration, `2` invalid usage, `3` TV unreachable/timeout, `4` pairing refused.

### Files

| File | Contents |
|---|---|
| `~/.config/samsung-tv-controller/config.json` | host, port, MAC, client name, timeout |
| `~/.config/samsung-tv-controller/token.json` | token per TV, mode `600` (folder `700`) |

You can change the folder with the `SAMSUNG_TV_CONFIG_DIR` environment variable. On Windows the path is `C:\Users\<user>\.config\samsung-tv-controller\`. Windows does not apply `chmod 600`; the file is protected only by your user profile's permissions.

The token is never printed to the screen or the log. Because `samsungtvws` logs the token at INFO/DEBUG level, the CLI keeps that library's logs at WARNING even with `-v`. Token files are in `.gitignore`.

## Using it as a library

```python
from samsung_tv_controller import TVController, TVError, TVUnreachableError

# read from config.json + token.json
with TVController.from_config() as tv:
    tv.volume_up(3)
    tv.source("hdmi2")
    tv.launch_app("youtube")
    print(tv.info().model)

# or explicitly
from samsung_tv_controller import TokenStore
tv = TVController("192.168.1.50", port=8002, mac="aa:bb:cc:dd:ee:ff",
                  token_store=TokenStore(), timeout=5)
try:
    tv.power_on(wait=30)
    tv.send_key("KEY_HOME")
except TVUnreachableError:
    print("The TV is off or not on the network")
except TVError as exc:
    print(f"Error: {exc}")
finally:
    tv.close()
```

The connection opens on the first command and stays open until `close()` is called (or the `with` block ends). If the connection drops, the next command tries to reconnect once.

Error classes (all subclasses of `TVError`):

| Class | When |
|---|---|
| `TVConfigError` | no host/MAC, config file is corrupt |
| `TVUnreachableError` | TV is off, wrong IP, connection refused |
| `TVTimeoutError` | (subclass of `TVUnreachableError`) timeout |
| `TVConnectionLostError` | an open connection dropped (after retrying) |
| `TVPairingError` | permission denied / not accepted / invalid token |
| `TVCommandError` | the TV gave an unexpected response, command not supported |

## Tests

```bash
pip install -e ".[dev]"
pytest
```

Unit tests do not touch the network: `samsungtvws`, sockets and HTTP are mocked. Tests do not touch the real config folder.

## Testing with a real TV

Follow these steps in order. The expected result is given for each step.

1. **Discovery:** run `tv discover` while the TV is on.
   Expected: the TV's IP, model and MAC are listed. Type `1` to save it as the default.
   If the list is empty, enter the TV's IP (*Settings → General → Network → Network Status*) manually.
2. **Info:** `tv info`
   Expected: `Model`, `MAC`, `Power on` and `Token auth True` (on 2017+ models) are shown.
3. **Pairing:** `tv pair`
   Expected: a permission window appears on the TV. After choosing "Allow", the terminal prints `Paired. Token saved to ...`.
   Check: was `token.json` created? On Linux/macOS, `ls -l ~/.config/samsung-tv-controller/` should show `-rw-------`.
4. **Token reuse:** `tv key HOME`
   Expected: the home screen opens and the TV **does not ask for permission again**.
5. **Keys:** `tv vol up 2`, `tv vol mute`, `tv key up down left right enter back`, `tv key menu`
6. **Channel/Source:** `tv ch up`, `tv ch 5` (if an antenna/cable is connected), `tv source hdmi1`, `tv source menu`
7. **Apps:** `tv app youtube`, `tv app netflix`, `tv apps`
   `tv apps` may return empty or fail on some models. This is normal; see troubleshooting for app IDs.
8. **Power off:** `tv power off` (after a few seconds) → `tv status` should print `off` with exit code 3.
9. **Wake-on-LAN:** with the TV off, `tv power on --wait 30`
   Expected: the TV turns on and the command prints `Turning on...`. If it does not turn on, see troubleshooting.
10. **Error messages:**
    - With the TV unplugged, `tv key HOME` → `Error: ... Is the TV on ...`, exit code 3.
    - Wrong IP: `tv --host 192.168.1.250 info` → unreachable message, exit code 3.
    - Set the device to "Deny" in the TV's *Device List*, then `tv key HOME` → `Pairing error`, exit code 4.
    - Dropped connection (from Python): open a `TVController`, send a key, turn the TV's Wi-Fi off and on, send a key again. Expected: it reconnects silently.

You can see the exit code with `$LASTEXITCODE` in PowerShell and `echo $?` in bash.

If you share your results (TV model, year, which steps worked) as an issue, they will be added to the compatibility list.

## Troubleshooting

| Symptom | Fix |
|---|---|
| `tv discover` finds nothing | Check that you are on the same subnet. A firewall may be blocking UDP 1900 (SSDP); on Windows, allow Python on "Private networks" on first run. Enter the IP manually or use `--host`. |
| `Timed out` / `unreachable` | The TV is off or in deep standby. Check whether REST is reachable with `tv info`. Turn off any VPN. |
| The TV asks for permission on every command | Set *Access Notification* to "First Time Only". Check that the token was saved (`tv config path`). |
| `Pairing error ... refused` | Delete `SamsungTVController` from the TV's *Device List* or set it to "Allow", then `tv unpair && tv pair`. |
| `prompt ... not answered in time` | Wait longer with `tv pair --wait 60`. |
| A 2016 or older model does not connect | `tv config set port 8001`. 2014-2015 (H/J series) models use an encrypted API that this project does not support yet. |
| `tv app netflix` does not open | App IDs vary by region/year. Find the ID with `tv apps` and use `tv app <ID>`. Try the `--rest` option. |
| `tv apps` fails | Some models do not support this request. |
| Wake-on-LAN does not work | Turn on *Power On with Mobile* on the TV. Try the subnet broadcast address with `tv config set wol_broadcast 192.168.1.255`. Verify the MAC with `tv info`. WoL does not work if the TV is fully off (long standby, unplugged). |
| A Frame TV goes to Art Mode with `power off` | Use `tv key POWER --hold 3`. |
| Seeing details | Get a debug log with `tv -v ...`. |

## License

MIT, see [LICENSE](LICENSE). The `samsungtvws` dependency is licensed under LGPL-3.0. This project uses it unmodified, as a separate package.
