import ctypes
import difflib
from html.parser import HTMLParser
import json
import os
import re
import shutil
import subprocess
import threading
import urllib.parse
import webbrowser
import winreg
import requests


# ==========================================================
# BUILT-IN WINDOWS APPS, URI SCHEMES & POPULAR WEBSITES
# ==========================================================

BUILTIN_APPS = {
    "calculator": "calc.exe",
    "calc": "calc.exe",
    "notepad": "notepad.exe",
    "paint": "mspaint.exe",
    "mspaint": "mspaint.exe",
    "file explorer": "explorer.exe",
    "explorer": "explorer.exe",
    "this pc": "explorer.exe",
    "command prompt": "cmd.exe",
    "cmd": "cmd.exe",
    "powershell": "powershell.exe",
    "terminal": "wt.exe",
    "windows terminal": "wt.exe",
    "task manager": "taskmgr.exe",
    "control panel": "control.exe",
    "snipping tool": "snippingtool.exe",
    "device manager": "devmgmt.msc",
    "registry editor": "regedit.exe",
    "settings": "ms-settings:",
    "windows settings": "ms-settings:",
    "display settings": "ms-settings:display",
    "sound settings": "ms-settings:sound",
    "bluetooth settings": "ms-settings:bluetooth",
    "wifi settings": "ms-settings:network-wifi",
    "network settings": "ms-settings:network",
    "windows update": "ms-settings:windowsupdate",
    "clock": "ms-clock:",
    "alarm": "ms-clock:",
    "camera": "microsoft.windows.camera:",
    "photos": "ms-photos:",
    "microsoft store": "ms-windows-store:",
    "store": "ms-windows-store:",
    "mail": "outlookmail:",
    "calendar": "outlookcal:",
    "chrome": "chrome",
    "google chrome": "chrome",
    "edge": "msedge",
    "microsoft edge": "msedge",
    "firefox": "firefox",
    "brave": "brave",
    "vs code": "code",
    "vscode": "code",
    "visual studio code": "code",
    "word": "winword",
    "microsoft word": "winword",
    "excel": "excel",
    "microsoft excel": "excel",
    "powerpoint": "powerpnt",
    "microsoft powerpoint": "powerpnt",
    "outlook": "outlook",
    "spotify": "spotify",
    "discord": "discord",
    "vlc": "vlc",
    "steam": "steam",
    "obs": "obs64",
    "obs studio": "obs64",
    "whatsapp": "whatsapp",
    "telegram": "telegram",
    "zoom": "zoom",
}

POPULAR_SITES = {
    "youtube": "https://www.youtube.com",
    "google": "https://www.google.com",
    "gmail": "https://mail.google.com",
    "google mail": "https://mail.google.com",
    "google drive": "https://drive.google.com",
    "drive": "https://drive.google.com",
    "google maps": "https://maps.google.com",
    "maps": "https://maps.google.com",
    "google docs": "https://docs.google.com",
    "docs": "https://docs.google.com",
    "google sheets": "https://sheets.google.com",
    "sheets": "https://sheets.google.com",
    "google calendar": "https://calendar.google.com",
    "google meet": "https://meet.google.com",
    "meet": "https://meet.google.com",
    "github": "https://github.com",
    "gitlab": "https://gitlab.com",
    "chatgpt": "https://chatgpt.com",
    "openai": "https://openai.com",
    "claude ai": "https://claude.ai",
    "gemini": "https://gemini.google.com",
    "perplexity": "https://www.perplexity.ai",
    "wikipedia": "https://en.wikipedia.org",
    "reddit": "https://www.reddit.com",
    "stack overflow": "https://stackoverflow.com",
    "stackoverflow": "https://stackoverflow.com",
    "netflix": "https://www.netflix.com",
    "prime video": "https://www.primevideo.com",
    "amazon prime": "https://www.primevideo.com",
    "hotstar": "https://www.hotstar.com",
    "spotify web": "https://open.spotify.com",
    "amazon": "https://www.amazon.com",
    "flipkart": "https://www.flipkart.com",
    "linkedin": "https://www.linkedin.com",
    "instagram": "https://www.instagram.com",
    "twitter": "https://x.com",
    "x": "https://x.com",
    "facebook": "https://www.facebook.com",
    "whatsapp web": "https://web.whatsapp.com",
    "twitch": "https://www.twitch.tv",
    "google news": "https://news.google.com",
    "news": "https://news.google.com",
    "hacker news": "https://news.ycombinator.com",
    "weather": "https://www.google.com/search?q=weather",
}

COMMON_TLDS = (
    "com", "org", "net", "io", "ai", "in", "co", "edu", "gov",
    "dev", "app", "me", "tv", "xyz", "info", "tech", "uk", "us",
)


# ==========================================================
# DYNAMIC WINDOWS APP INDEXER
# ==========================================================

class AppIndexer:
    """Discovers Start Menu shortcuts, Registry App Paths, and Windows Store apps."""

    def __init__(self):
        self._lock = threading.Lock()
        self._ready = threading.Event()
        # key -> (display_name, launch_kind, target)
        # launch_kind: "path", "appid", "cmd"
        self._apps = {}
        threading.Thread(target=self._build_index, daemon=True).start()

    @staticmethod
    def _clean_key(name):
        cleaned = re.sub(r"[^a-z0-9 ]+", " ", name.lower())
        return re.sub(r"\s+", " ", cleaned).strip()

    def _register(self, display_name, launch_kind, target):
        key = self._clean_key(display_name)
        if not key:
            return
        with self._lock:
            self._apps.setdefault(key, (display_name, launch_kind, target))

    def _scan_shortcuts(self):
        dirs = [
            os.path.join(os.environ.get("ProgramData", ""), "Microsoft", "Windows", "Start Menu", "Programs"),
            os.path.join(os.environ.get("APPDATA", ""), "Microsoft", "Windows", "Start Menu", "Programs"),
            os.path.join(os.path.expanduser("~"), "Desktop"),
            os.path.join(os.environ.get("PUBLIC", ""), "Desktop"),
        ]
        for base in dirs:
            if not base or not os.path.isdir(base):
                continue
            for root, _subdirs, files in os.walk(base):
                for fname in files:
                    ext = os.path.splitext(fname)[1].lower()
                    if ext in (".lnk", ".url", ".exe"):
                        stem = os.path.splitext(fname)[0]
                        if any(skip in stem.lower() for skip in ("uninstall", "readme", "help", "manual")):
                            continue
                        full_path = os.path.join(root, fname)
                        self._register(stem, "path", full_path)

    def _scan_registry_app_paths(self):
        reg_path = r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths"
        for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
            try:
                with winreg.OpenKey(hive, reg_path) as key:
                    idx = 0
                    while True:
                        try:
                            sub = winreg.EnumKey(key, idx)
                            idx += 1
                            with winreg.OpenKey(key, sub) as subkey:
                                val, _ = winreg.QueryValueEx(subkey, "")
                                if val:
                                    exe_path = os.path.expandvars(val.strip('"'))
                                    stem = os.path.splitext(sub)[0]
                                    self._register(stem, "path", exe_path)
                        except OSError:
                            break
            except OSError:
                pass

    def _scan_start_apps(self):
        try:
            out = subprocess.check_output(
                ["powershell", "-NoProfile", "-Command", "Get-StartApps | ConvertTo-Json -Compress"],
                text=True,
                timeout=12,
                stderr=subprocess.DEVNULL,
            )
            data = json.loads(out)
            if isinstance(data, dict):
                data = [data]
            for item in data:
                name = (item.get("Name") or "").strip()
                appid = (item.get("AppID") or "").strip()
                if name and appid:
                    self._register(name, "appid", appid)
        except Exception:
            pass

    def _build_index(self):
        self._scan_shortcuts()
        self._scan_registry_app_paths()
        self._scan_start_apps()
        self._ready.set()

    def ensure_ready(self, timeout=3.0):
        self._ready.wait(timeout=timeout)

    def list_names(self, limit=30):
        self.ensure_ready(timeout=2.0)
        with self._lock:
            names = sorted({v[0] for v in self._apps.values()})
        return names[:limit], len(names)

    def find(self, query):
        key = self._clean_key(query)
        if not key:
            return None

        # Fast check on already indexed items first; wait briefly if still scanning
        for wait_pass in (False, True):
            if wait_pass:
                self.ensure_ready(timeout=3.0)

            with self._lock:
                snapshot = dict(self._apps)

            if key in snapshot:
                return snapshot[key]

            # Word-boundary / substring match (prefer shortest matching app name)
            candidates = []
            for k, val in snapshot.items():
                if key == k or f" {key} " in f" {k} " or k.startswith(key + " ") or key in k:
                    candidates.append((len(k), val))
            if candidates:
                candidates.sort(key=lambda item: item[0])
                return candidates[0][1]

            if wait_pass:
                # Fuzzy match fallback
                matches = difflib.get_close_matches(key, list(snapshot.keys()), n=1, cutoff=0.72)
                if matches:
                    return snapshot[matches[0]]

        return None


_APP_INDEX = AppIndexer()


# ==========================================================
# APPLICATION LAUNCHER
# ==========================================================

def _launch_target(launch_kind, target):
    if launch_kind == "appid":
        subprocess.Popen(["explorer.exe", f"shell:AppsFolder\\{target}"])
    elif launch_kind == "path":
        if target.lower().endswith((".lnk", ".url", ".msc")) or ":" in target[:18]:
            os.startfile(target)
        else:
            subprocess.Popen([target])
    else:
        if target.endswith(":") or ":" in target.split()[0]:
            os.startfile(target)
        else:
            exe = shutil.which(target) or shutil.which(target + ".exe")
            if exe:
                subprocess.Popen([exe])
            else:
                os.startfile(target)


def open_application(app_name):
    """Launch any built-in, desktop, Start Menu, or Windows Store application."""
    raw = app_name.strip()
    clean = AppIndexer._clean_key(raw)

    if not clean:
        return "Please tell me which application you would like to open."

    # 1. Built-in alias / URI / command
    if clean in BUILTIN_APPS:
        target = BUILTIN_APPS[clean]
        try:
            _launch_target("cmd", target)
            return f"Opening {raw}."
        except Exception:
            pass

    # 2. Direct executable on PATH
    exe_on_path = shutil.which(clean) or shutil.which(clean.replace(" ", "") + ".exe")
    if exe_on_path:
        try:
            _launch_target("path", exe_on_path)
            return f"Opening {raw}."
        except Exception:
            pass

    # 3. Discovered Windows apps (Start Menu, Registry App Paths, UWP StartApps)
    match = _APP_INDEX.find(clean)
    if match:
        display_name, kind, target = match
        try:
            _launch_target(kind, target)
            return f"Opening {display_name}."
        except Exception as error:
            return f"Unable to open {display_name}: {error}"

    return None


# ==========================================================
# URL & WEB BROWSER ACCESS
# ==========================================================

def extract_url(text):
    """Extract and normalize a URL or domain from spoken or typed text."""
    s = text.strip()
    lower = s.lower()

    # Check popular site aliases
    cleaned_key = re.sub(r"[^a-z0-9 ]+", " ", lower).strip()
    cleaned_key = re.sub(r"\s+", " ", cleaned_key)
    if cleaned_key in POPULAR_SITES:
        return POPULAR_SITES[cleaned_key]

    # Normalize spoken "dot" and "slash" inside domain phrases
    spoken = re.sub(r"\s+dot\s+", ".", lower)
    spoken = re.sub(r"\s+slash\s+", "/", spoken)
    spoken = spoken.replace(" ", "")

    if re.match(r"^https?://", lower):
        return s.split()[0]

    if re.match(r"^localhost(:\d+)?(/.*)?$", spoken):
        return f"http://{spoken}"

    tld_pattern = "|".join(COMMON_TLDS)
    domain_match = re.search(
        rf"\b([a-z0-9-]+(?:\.[a-z0-9-]+)*\.(?:{tld_pattern})(?::\d+)?(?:/[^\s]*)?)\b",
        spoken,
    )
    if domain_match:
        return f"https://{domain_match.group(1)}"

    return None


def open_url(url):
    """Open a URL in the user's default web browser."""
    try:
        webbrowser.open(url, new=2)
        return f"Opening {url} in your browser."
    except Exception as error:
        return f"Unable to open {url}: {error}"


def search_in_browser(query, engine="google"):
    """Open a search query in Google, YouTube, Wikipedia, GitHub, Amazon, or Maps."""
    q = urllib.parse.quote_plus(query.strip())
    urls = {
        "google": f"https://www.google.com/search?q={q}",
        "youtube": f"https://www.youtube.com/results?search_query={q}",
        "wikipedia": f"https://en.wikipedia.org/w/index.php?search={q}",
        "github": f"https://github.com/search?q={q}",
        "amazon": f"https://www.amazon.com/s?k={q}",
        "maps": f"https://www.google.com/maps/search/{q}",
        "duckduckgo": f"https://duckduckgo.com/?q={q}",
    }
    target_url = urls.get(engine, urls["google"])
    webbrowser.open(target_url, new=2)
    label = engine.capitalize()
    return f"Searching {label} for {query}."


# ==========================================================
# LIVE WEB DATA FETCHING (FOR AI ANSWERS)
# ==========================================================

class _DuckDuckGoLiteParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.in_link = False
        self.in_snippet = False
        self.links = []
        self.snippets = []
        self._buf = []

    def handle_starttag(self, tag, attrs):
        attr_dict = dict(attrs)
        cls = attr_dict.get("class", "")
        if tag == "a" and "result-link" in cls:
            self.in_link = True
            self._buf = []
        elif tag == "td" and "result-snippet" in cls:
            self.in_snippet = True
            self._buf = []

    def handle_endtag(self, tag):
        if tag == "a" and self.in_link:
            self.in_link = False
            txt = re.sub(r"\s+", " ", "".join(self._buf)).strip()
            if txt:
                self.links.append(txt)
        elif tag == "td" and self.in_snippet:
            self.in_snippet = False
            txt = re.sub(r"\s+", " ", "".join(self._buf)).strip()
            if txt:
                self.snippets.append(txt)

    def handle_data(self, data):
        if self.in_link or self.in_snippet:
            self._buf.append(data)


def fetch_web_summary(query):
    """Fetch live web snippets for JARVIS to synthesize into a spoken answer."""
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) JARVIS/1.0"}
    snippets = []

    # 1. Weather quick path via wttr.in
    if "weather" in query.lower():
        loc = re.sub(r"\b(weather|in|for|today|current|whats|what is|the)\b", " ", query.lower())
        loc = re.sub(r"\s+", " ", loc).strip()
        try:
            url = f"https://wttr.in/{urllib.parse.quote(loc)}?format=3"
            r = requests.get(url, headers=headers, timeout=5)
            if r.ok and r.text.strip():
                snippets.append(f"Live Weather: {r.text.strip()}")
        except Exception:
            pass

    # 2. DuckDuckGo Instant Answer JSON API
    try:
        r = requests.get(
            "https://api.duckduckgo.com/",
            params={"q": query, "format": "json", "no_html": "1", "skip_disambig": "1"},
            headers=headers,
            timeout=5,
        )
        if r.ok:
            data = r.json()
            if data.get("AbstractText"):
                snippets.append(data["AbstractText"])
            if data.get("Answer"):
                snippets.append(str(data["Answer"]))
            for topic in data.get("RelatedTopics", [])[:3]:
                if isinstance(topic, dict) and topic.get("Text"):
                    snippets.append(topic["Text"])
    except Exception:
        pass

    # 3. DuckDuckGo Lite HTML snippets
    if len(snippets) < 2:
        try:
            r = requests.get(
                "https://lite.duckduckgo.com/lite/",
                params={"q": query},
                headers=headers,
                timeout=6,
            )
            if r.ok:
                parser = _DuckDuckGoLiteParser()
                parser.feed(r.text)
                for title, snip in zip(parser.links[:4], parser.snippets[:4]):
                    snippets.append(f"{title}: {snip}")
        except Exception:
            pass

    # 4. Wikipedia API fallback
    if not snippets:
        try:
            r = requests.get(
                "https://en.wikipedia.org/w/api.php",
                params={
                    "action": "query",
                    "list": "search",
                    "srsearch": query,
                    "format": "json",
                    "srlimit": 2,
                },
                headers=headers,
                timeout=5,
            )
            if r.ok:
                for hit in r.json().get("query", {}).get("search", []):
                    clean_snip = re.sub(r"<[^>]+>", "", hit.get("snippet", ""))
                    if clean_snip:
                        snippets.append(f"{hit.get('title')}: {clean_snip}")
        except Exception:
            pass

    if not snippets:
        return None
    return "\n".join(f"- {s}" for s in snippets[:5])


# ==========================================================
# WINDOWS SYSTEM & MEDIA CONTROLS
# ==========================================================

def _tap_vk(vk_code, repeat=1):
    for _ in range(repeat):
        ctypes.windll.user32.keybd_event(vk_code, 0, 0, 0)
        ctypes.windll.user32.keybd_event(vk_code, 0, 2, 0)


def _chord_vk(vk_mod, vk_key):
    ctypes.windll.user32.keybd_event(vk_mod, 0, 0, 0)
    ctypes.windll.user32.keybd_event(vk_key, 0, 0, 0)
    ctypes.windll.user32.keybd_event(vk_key, 0, 2, 0)
    ctypes.windll.user32.keybd_event(vk_mod, 0, 2, 0)


def _handle_system_command(norm):
    if norm in ("volume up", "increase volume", "turn up volume", "louder"):
        _tap_vk(0xAF, repeat=4)
        return "Volume increased."
    if norm in ("volume down", "decrease volume", "turn down volume", "quieter", "lower volume"):
        _tap_vk(0xAE, repeat=4)
        return "Volume decreased."
    if norm in ("mute", "mute volume", "unmute", "unmute volume"):
        _tap_vk(0xAD)
        return "Toggled audio mute."
    if norm in ("play pause", "pause music", "resume music", "pause video", "play music", "stop music"):
        _tap_vk(0xB3)
        return "Toggled media playback."
    if norm in ("next track", "next song", "skip song", "skip track"):
        _tap_vk(0xB0)
        return "Skipped to the next track."
    if norm in ("previous track", "previous song", "last song"):
        _tap_vk(0xB1)
        return "Returned to the previous track."
    if norm in ("take screenshot", "take a screenshot", "screenshot", "capture screen"):
        _chord_vk(0x5B, 0x2C)  # Win + PrintScreen
        return "Screenshot captured and saved to your Screenshots folder."
    if norm in ("minimize all", "minimize windows", "show desktop"):
        _chord_vk(0x5B, 0x44)  # Win + D
        return "Showing the desktop."
    if norm in ("lock computer", "lock screen", "lock pc", "lock workstation"):
        ctypes.windll.user32.LockWorkStation()
        return "Locking the workstation."
    return None


# ==========================================================
# UNIFIED COMMAND ROUTER
# ==========================================================

_POLITE_PREFIX_RE = re.compile(
    r"^(?:hey\s+jarvis|ok\s+jarvis|okay\s+jarvis|jarvis|"
    r"please|can\s+you|could\s+you|would\s+you|kindly|just)\s+",
    re.IGNORECASE,
)


def _strip_politeness(text):
    s = text.strip()
    while True:
        new_s = _POLITE_PREFIX_RE.sub("", s).strip()
        if new_s == s:
            break
        s = new_s
    s = re.sub(r"\s+(?:please|for me|right now|now)$", "", s, flags=re.IGNORECASE).strip()
    return s


def execute_action(command_text):
    """
    Route any app, URL, browser search, live web lookup, or system control command.
    Returns a dict if handled, or None for normal AI conversation.
    """
    cleaned = _strip_politeness(command_text)
    norm = re.sub(r"[^a-z0-9.:/ ]+", " ", cleaned.lower())
    norm = re.sub(r"\s+", " ", norm).strip()

    if not norm:
        return None

    # 1. System / Media controls
    sys_msg = _handle_system_command(norm)
    if sys_msg:
        return {"action_type": "SYSTEM", "message": sys_msg}

    # 2. List discovered apps
    if norm in ("list apps", "list installed apps", "what apps can you open", "show installed apps"):
        sample, total = _APP_INDEX.list_names(limit=12)
        preview = ", ".join(sample[:10])
        return {
            "action_type": "SYSTEM",
            "message": f"I have indexed {total} applications on this PC, including {preview}, and I can also open any website or web search.",
        }

    # 3. Platform-specific browser searches
    platform_patterns = [
        (r"^(?:search\s+)?youtube\s+(?:for\s+)?(.+)$", "youtube"),
        (r"^play\s+(.+?)\s+on\s+youtube$", "youtube"),
        (r"^search\s+(.+?)\s+on\s+youtube$", "youtube"),
        (r"^(?:search\s+)?google\s+(?:for\s+)?(.+)$", "google"),
        (r"^search\s+(.+?)\s+on\s+google$", "google"),
        (r"^(?:search\s+)?wikipedia\s+(?:for\s+)?(.+)$", "wikipedia"),
        (r"^search\s+(.+?)\s+on\s+wikipedia$", "wikipedia"),
        (r"^(?:search\s+)?github\s+(?:for\s+)?(.+)$", "github"),
        (r"^(?:search\s+)?amazon\s+(?:for\s+)?(.+)$", "amazon"),
        (r"^(?:google\s+maps|maps|directions\s+to|find\s+on\s+maps)\s+(.+)$", "maps"),
    ]
    for pattern, engine in platform_patterns:
        m = re.match(pattern, norm)
        if m:
            q = m.group(1).strip()
            if q:
                return {"action_type": "WEB_OPEN", "message": search_in_browser(q, engine=engine), "query": q}

    # 4. Live web lookup (fetches web data for AI to answer)
    web_info_patterns = [
        r"^(?:search\s+(?:the\s+)?web\s+(?:and\s+tell\s+me\s+)?(?:for|about)\s+)(.+)$",
        r"^(?:look\s+up|check\s+online(?:\s+for)?|find\s+online(?:\s+for)?|web\s+search(?:\s+for)?)\s+(.+)$",
        r"^(?:what\s+is\s+the\s+(?:latest|current)\s+.+)$",
        r"^(?:(?:what\s+is|whats|check)\s+the\s+weather(?:\s+in\s+.+)?)$",
    ]
    for pattern in web_info_patterns:
        m = re.match(pattern, norm)
        if m:
            query = m.group(1).strip() if m.lastindex else norm
            summary = fetch_web_summary(query)
            if summary:
                return {
                    "action_type": "WEB_SEARCH_INFO",
                    "query": query,
                    "web_context": summary,
                    "message": f"Retrieved live web data for {query}.",
                }
            # Fallback to browser search if live fetch returned nothing
            return {
                "action_type": "WEB_OPEN",
                "query": query,
                "message": search_in_browser(query, engine="google"),
            }

    # 5. Browser search phrasing ("search for X", "browse X")
    m_search = re.match(r"^(?:search(?:\s+for)?|find\s+on\s+the\s+web)\s+(.+)$", norm)
    if m_search:
        q = m_search.group(1).strip()
        return {"action_type": "WEB_OPEN", "message": search_in_browser(q, engine="google"), "query": q}

    # 6. Open / Launch / Start / Go to / Visit (Apps OR URLs)
    m_open = re.match(
        r"^(open|launch|start|run|execute|go\s+to|visit|navigate\s+to|browse(?:\s+to)?)\s+(.+)$",
        cleaned,
        re.IGNORECASE,
    )
    if m_open:
        verb = m_open.group(1).lower().strip()
        target = m_open.group(2).strip()
        # Strip trailing "app" or "website" words
        target_clean = re.sub(r"\s+(?:app|application|program|website|site|page)$", "", target, flags=re.IGNORECASE).strip()
        if not target_clean:
            target_clean = target

        # Check URL / known website first if it looks like a URL or is in POPULAR_SITES
        url = extract_url(target_clean)
        if url:
            return {"action_type": "URL", "message": open_url(url), "query": url}

        # Check all installed apps (built-in, PATH, Start Menu, Registry, UWP Store)
        app_result = open_application(target_clean)
        if app_result:
            return {"action_type": "APP", "message": app_result, "query": target_clean}

        # Web navigation verbs or concise open/launch requests fall back to Google search
        is_web_verb = verb.startswith(("go", "visit", "navigate", "browse"))
        is_short_open = verb in ("open", "launch") and len(target_clean.split()) <= 4
        if is_web_verb or is_short_open:
            search_in_browser(target_clean, engine="google")
            return {
                "action_type": "WEB_OPEN",
                "message": f"I could not find an installed app named {target_clean}, so I searched the web for it.",
                "query": target_clean,
            }

        return None

    # 7. Bare URL spoken directly (e.g., "github.com", "https://example.com")
    bare_url = extract_url(cleaned)
    if bare_url and ("." in cleaned or " dot " in cleaned.lower() or cleaned.lower().startswith("http")):
        return {"action_type": "URL", "message": open_url(bare_url), "query": bare_url}

    return None


if __name__ == "__main__":
    sample, count = _APP_INDEX.list_names(limit=10)
    print(f"Indexed {count} apps. Sample:", sample)
    print(open_application("calculator"))
