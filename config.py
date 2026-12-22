import os
from pathlib import Path

# Base directories
BASE_DIR = Path(__file__).resolve().parent
PROFILES_DIR = BASE_DIR / "profiles"
MEDIA_DIR = BASE_DIR / "media"
LOGS_DIR = BASE_DIR / "logs"
SCREENSHOTS_DIR = BASE_DIR / "screenshots"
DB_PATH = BASE_DIR / "youtube_network.db"

# Ensure runtime directories exist
for directory in [PROFILES_DIR, MEDIA_DIR, LOGS_DIR, SCREENSHOTS_DIR]:
    directory.mkdir(parents=True, exist_ok=True)

# Concurrency & Timing settings
DEFAULT_CONCURRENCY = 1          # 1-by-1 or 2-by-2 execution
MAX_CONCURRENCY = 2              # Kept conservative to protect machine resources & avoid Google flags
MIN_DELAY_BETWEEN_UPLOADS = 45   # Seconds delay between sequential uploads
MAX_DELAY_BETWEEN_UPLOADS = 120  # Randomized jitter delay

# Network Architecture defaults
TOTAL_PROFILES = 5               # 5 Main Gmail Accounts
CHANNELS_PER_PROFILE = 20        # 20 Brand Channels per Gmail = 100 Channels Total

# User agent (Modern clean Windows Chrome UA)
DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0.0.0 Safari/537.36"
)
