import os
import subprocess
import time
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlparse
from typing import Optional, Dict, Any, List
from playwright.sync_api import sync_playwright, BrowserContext, Page
from config import DEFAULT_USER_AGENT, PROFILES_DIR
import db
import fingerprint

def _normalize_dir_path(path_value: str) -> str:
    """Normalizes a filesystem path for exact case-insensitive comparison on Windows."""
    return os.path.normcase(os.path.normpath(os.path.abspath(path_value.strip().strip('"'))))

def _cmdline_matches_user_data_dir(cmdline: Optional[List[str]], target_dir: str) -> bool:
    """Returns True only when Chrome's --user-data-dir flag exactly matches target_dir."""
    if not cmdline:
        return False
    expected = _normalize_dir_path(target_dir)
    for idx, arg in enumerate(cmdline):
        if not isinstance(arg, str):
            continue
        low = arg.lower()
        if low.startswith("--user-data-dir="):
            raw_dir = arg.split("=", 1)[1]
            if raw_dir and _normalize_dir_path(raw_dir) == expected:
                return True
        elif low == "--user-data-dir" and idx + 1 < len(cmdline):
            raw_dir = cmdline[idx + 1]
            if isinstance(raw_dir, str) and raw_dir and _normalize_dir_path(raw_dir) == expected:
                return True
    return False

# Detect standard Chrome installation on Windows
CHROME_PATHS = [
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
]

@lru_cache(maxsize=1)
def get_installed_chrome_path() -> Optional[str]:
    for path in CHROME_PATHS:
        if os.path.exists(path):
            return path
    return None

STEALTH_ARGS = [
    "--disable-blink-features=AutomationControlled",
    "--no-sandbox",
    "--disable-infobars",
    "--disable-dev-shm-usage",
    "--no-first-run",
    "--no-default-browser-check",
    "--password-store=basic",
    # Ultra-Low CPU & RAM Optimizations ("potato mode")
    "--disable-gpu",
    "--disable-software-rasterizer",
    "--disable-gpu-compositing",
    "--disable-accelerated-2d-canvas",
    "--disable-accelerated-video-decode",
    "--renderer-process-limit=1",
    "--mute-audio",
    "--disable-crash-reporter",
    "--disable-breakpad",
    "--disable-logging",
    "--log-level=3",
    "--disable-background-networking",
    "--disable-background-timer-throttling",
    "--disable-component-update",
    "--disable-sync",
    "--disable-translate",
    "--disable-default-apps",
    "--disable-extensions",
    "--no-pings",
    "--disk-cache-size=10485760",
    "--media-cache-size=5242880",
    "--js-flags=--max-old-space-size=128",
    "--disable-features=AudioServiceOutOfProcess,CalculateNativeWinOcclusion,InterestFeedContentSuggestions,TranslateUI",
]

STEALTH_INIT_SCRIPT = """
Object.defineProperty(navigator, 'webdriver', {
    get: () => undefined,
});
window.chrome = {
    app: { isInstalled: false },
    runtime: {}
};
"""

def parse_proxy(proxy_str: Optional[str]) -> Optional[Dict[str, str]]:
    if not proxy_str or not proxy_str.strip():
        return None
    
    proxy_str = proxy_str.strip()
    if not proxy_str.startswith(("http://", "https://", "socks5://", "socks4://")):
        proxy_str = f"http://{proxy_str}"
        
    parsed = urlparse(proxy_str)
    config = {
        "server": f"{parsed.scheme}://{parsed.hostname}:{parsed.port}"
    }
    if parsed.username:
        config["username"] = parsed.username
    if parsed.password:
        config["password"] = parsed.password
    return config

class BrowserSession:
    def __init__(self, profile_id: str, headless: bool = True):
        self.profile_id = profile_id
        self.headless = headless
        self.profile = db.get_profile(profile_id)
        if not self.profile:
            raise ValueError(f"Profile {profile_id} not found in database.")
            
        self.user_data_dir = Path(self.profile["user_data_dir"])
        self.user_data_dir.mkdir(parents=True, exist_ok=True)
        self.proxy_config = parse_proxy(self.profile.get("proxy"))
        
        self._playwright = None
        self.context: Optional[BrowserContext] = None
        self.page: Optional[Page] = None

    def __enter__(self):
        self.open()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()

    def open(self):
        # Always terminate any lingering helper processes from this profile before launch
        self._kill_profile_processes(force=True)
        self._playwright = sync_playwright().start()

        # Generate a fresh, unique browser fingerprint for this launch
        fp = fingerprint.generate_fingerprint()
        self.fingerprint = fp
        print(f"[FP] {self.profile_id} -> {fp.summary()}")

        launch_args = list(STEALTH_ARGS) + [
            f"--window-size={fp.outer_width},{fp.outer_height}",
            f"--lang={fp.languages[0]}",
        ]

        launch_kwargs = {
            "user_data_dir": str(self.user_data_dir),
            "headless": self.headless,
            "args": launch_args,
            "user_agent": fp.user_agent,
            "viewport": {"width": fp.viewport_width, "height": fp.viewport_height},
            "screen": {"width": fp.screen_width, "height": fp.screen_height},
            "device_scale_factor": fp.device_pixel_ratio,
            "locale": fp.languages[0],
            "ignore_default_args": ["--enable-automation"],
        }
        
        # Use real installed Chrome if available
        if get_installed_chrome_path():
            launch_kwargs["channel"] = "chrome"

        if self.proxy_config:
            launch_kwargs["proxy"] = self.proxy_config

        self.context = self._playwright.chromium.launch_persistent_context(**launch_kwargs)
        self.context.add_init_script(fingerprint.build_fingerprint_init_script(fp))
        
        if len(self.context.pages) > 0:
            self.page = self.context.pages[0]
        else:
            self.page = self.context.new_page()

        # Lower CPU priority to ensure the user's OS and desktop remain 100% fluid
        try:
            import psutil
            target_dir = str(self.user_data_dir.resolve())
            for proc in psutil.process_iter(['name', 'cmdline']):
                if (proc.info.get('name') or '').lower() == 'chrome.exe':
                    if _cmdline_matches_user_data_dir(proc.info.get('cmdline'), target_dir):
                        targets = [proc]
                        try:
                            targets.extend(proc.children(recursive=True))
                        except Exception:
                            pass
                        for target in targets:
                            try:
                                target.nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
                            except Exception:
                                pass
        except Exception:
            pass
            
        return self

    def close(self):
        try:
            if self.context:
                self.context.close()
        except Exception:
            pass
            
        try:
            if self._playwright:
                self._playwright.stop()
        except Exception:
            pass
            
        self.context = None
        self.page = None
        self._playwright = None

        # Terminate any lingering background Chrome helper processes holding profile lock
        self._kill_profile_processes(force=True)

    def _kill_profile_processes(self, force: bool = False):
        lockfile = self.user_data_dir / "lockfile"
        if not force and not lockfile.exists():
            return
        try:
            import psutil
            target_dir = str(self.user_data_dir.resolve())
            killed = False
            for proc in psutil.process_iter(["pid", "name", "cmdline"]):
                try:
                    if (proc.info.get("name") or "").lower() != "chrome.exe":
                        continue
                    if _cmdline_matches_user_data_dir(proc.info.get("cmdline"), target_dir):
                        children = []
                        try:
                            children = proc.children(recursive=True)
                        except Exception:
                            pass
                        for child in children:
                            try:
                                child.kill()
                            except Exception:
                                pass
                        proc.kill()
                        killed = True
                except Exception:
                    pass
            if killed:
                time.sleep(0.5)
            if lockfile.exists():
                try:
                    lockfile.unlink(missing_ok=True)
                except Exception:
                    pass
        except Exception:
            pass

def launch_manual_login(profile_id: str):
    """
    Launches your REAL installed Google Chrome directly with the profile folder.
    Zero automation hooks, zero CDP ports, 100% genuine browser.
    Google will never trigger 'This browser or app may not be secure'.
    """
    profile = db.get_profile(profile_id)
    if not profile:
        print(f"[!] Profile '{profile_id}' not found.")
        return

    profile_dir = Path(profile["user_data_dir"]).resolve()
    profile_dir.mkdir(parents=True, exist_ok=True)
    chrome_path = get_installed_chrome_path()

    if not chrome_path:
        print("[!] Error: Google Chrome was not found in standard paths.")
        return

    cmd = [
        chrome_path,
        f"--user-data-dir={str(profile_dir)}",
        "--no-first-run",
        "--no-default-browser-check",
    ]

    # Add proxy flag if profile has an assigned proxy
    proxy_str = profile.get("proxy")
    if proxy_str and proxy_str.strip():
        parsed = urlparse(proxy_str.strip() if "://" in proxy_str else f"http://{proxy_str.strip()}")
        cmd.append(f"--proxy-server={parsed.scheme}://{parsed.hostname}:{parsed.port}")

    cmd.append("https://accounts.google.com")

    print(f"\n=======================================================")
    print(f"Opening Genuine Google Chrome for Profile: {profile_id}")
    print(f"Storage Directory: {profile_dir}")
    print(f"Browser: {chrome_path}")
    print(f"-------------------------------------------------------")
    print(f"1. Log in to your Google Account.")
    print(f"2. Complete 2FA and verify YouTube Studio access.")
    print(f"3. When finished, simply CLOSE the Chrome window.")
    print(f"=======================================================\n")

    proc = subprocess.Popen(cmd)
    proc.wait()  # Wait until user closes Chrome

    print(f"[*] Chrome window closed. Marking {profile_id} as 'ready'...")
    db.update_profile(profile_id, status="ready", notes="Logged in via native Chrome")
    print(f"[OK] Profile {profile_id} is now saved and READY for automated uploads!\n")
