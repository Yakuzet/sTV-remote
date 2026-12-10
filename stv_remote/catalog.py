"""Choices offered in the settings screen (Turkish labels -> values)."""

from __future__ import annotations

# Remote key -> (label, suggested icon). Order is the order shown in the list.
KEYS: dict[str, tuple[str, str]] = {
    "KEY_HDMI": ("HDMI (sıradaki giriş)", "hdmi"),
    "KEY_SOURCE": ("Kaynak menüsü", "source"),
    "KEY_TV": ("TV (anten/kablo)", "tv"),
    "KEY_MUTE": ("Sessiz", "mute"),
    "KEY_VOLUP": ("Ses +", "volume_up"),
    "KEY_VOLDOWN": ("Ses −", "volume_down"),
    "KEY_CHUP": ("Kanal +", "plus"),
    "KEY_CHDOWN": ("Kanal −", "minus"),
    "KEY_UP": ("Yukarı", "up"),
    "KEY_DOWN": ("Aşağı", "down"),
    "KEY_LEFT": ("Sol", "left"),
    "KEY_RIGHT": ("Sağ", "right"),
    "KEY_ENTER": ("OK", "circle"),
    "KEY_RETURN": ("Geri", "back"),
    "KEY_HOME": ("Ana sayfa", "home"),
    "KEY_MENU": ("Menü", "menu"),
    "KEY_EXIT": ("Çıkış", "close"),
    "KEY_INFO": ("Bilgi", "info"),
    "KEY_TOOLS": ("Araçlar", "settings"),
    "KEY_GUIDE": ("Rehber", "guide"),
    "KEY_CH_LIST": ("Kanal listesi", "list"),
    "KEY_PRECH": ("Önceki kanal", "history"),
    "KEY_PLAY": ("Oynat", "play"),
    "KEY_PAUSE": ("Duraklat", "pause"),
    "KEY_STOP": ("Durdur", "stop"),
    "KEY_REWIND": ("Geri sar", "rewind"),
    "KEY_FF": ("İleri sar", "forward"),
    "KEY_CAPTION": ("Altyazı", "subtitles"),
    "KEY_RED": ("Kırmızı tuş", ""),
    "KEY_GREEN": ("Yeşil tuş", ""),
    "KEY_YELLOW": ("Sarı tuş", ""),
    "KEY_BLUE": ("Mavi tuş", ""),
    **{f"KEY_{n}": (f"Rakam {n}", "") for n in range(10)},
    "KEY_HDMI1": ("HDMI 1 (bazı TV'ler yok sayar)", "hdmi"),
    "KEY_HDMI2": ("HDMI 2 (bazı TV'ler yok sayar)", "hdmi"),
    "KEY_HDMI3": ("HDMI 3 (bazı TV'ler yok sayar)", "hdmi"),
    "KEY_HDMI4": ("HDMI 4 (bazı TV'ler yok sayar)", "hdmi"),
}

# App ID -> (label, suggested icon). More can be fetched from the TV.
APPS: dict[str, tuple[str, str]] = {
    "3201907018807": ("Netflix", "netflix"),
    "111299001912": ("YouTube", "youtube"),
    "3201910019365": ("Prime Video", "movie"),
    "3201901017640": ("Disney+", "movie"),
    "3201606009684": ("Spotify", "music"),
    "3201807016597": ("Apple TV", "movie"),
    "3201512006963": ("Plex", "movie"),
    "org.tizen.browser": ("İnternet", "browser"),
}

ICONS: dict[str, str] = {
    "": "Simge yok",
    "netflix": "Netflix logosu",
    "youtube": "YouTube logosu",
    "power": "Güç",
    "hdmi": "HDMI",
    "source": "Kaynak",
    "tv": "TV",
    "gamepad": "Oyun kolu",
    "console": "Oyun konsolu",
    "volume_up": "Ses aç",
    "volume_down": "Ses kıs",
    "mute": "Sessiz",
    "plus": "Artı",
    "minus": "Eksi",
    "up": "Yukarı ok",
    "down": "Aşağı ok",
    "left": "Sol ok",
    "right": "Sağ ok",
    "circle": "Daire",
    "home": "Ev",
    "back": "Geri oku",
    "menu": "Menü",
    "settings": "Dişli",
    "apps": "Uygulamalar",
    "play": "Oynat",
    "pause": "Duraklat",
    "play_pause": "Oynat/duraklat",
    "stop": "Durdur",
    "rewind": "Geri sar",
    "forward": "İleri sar",
    "info": "Bilgi",
    "guide": "Rehber",
    "list": "Liste",
    "history": "Geçmiş",
    "subtitles": "Altyazı",
    "browser": "Dünya (internet)",
    "music": "Müzik",
    "movie": "Film",
    "search": "Arama",
    "star": "Yıldız",
    "close": "Kapat (X)",
}

KIND_LABELS = {
    "key": "Kumanda tuşu",
    "app": "Uygulama",
    "power": "Güç (aç/kapat)",
    "dpad": "Yön tuşları + OK",
}
STYLE_LABELS = {"icon": "Sadece simge", "wide": "Simge + yazı (geniş)", "text": "Sadece yazı"}
SHAPE_LABELS = {"circle": "Yuvarlak", "rounded": "Yuvarlatılmış kare", "square": "Kare"}
SIZE_LABELS = {"s": "Küçük", "m": "Orta", "l": "Büyük"}
COLOR_LABELS = {
    "": "Varsayılan",
    "red": "Kırmızı",
    "green": "Yeşil",
    "yellow": "Sarı",
    "blue": "Mavi",
    "purple": "Mor",
    "dark": "Siyah",
    "light": "Açık gri",
}

# Extra colour swatches offered next to the named colours (any #RRGGBB also works).
PALETTE = [
    "#e53935", "#fb8c00", "#fdd835", "#7cb342", "#00897b", "#00acc1",
    "#3949ab", "#5e35b1", "#d81b60", "#6d4c41", "#546e7a", "#ffffff",
]
