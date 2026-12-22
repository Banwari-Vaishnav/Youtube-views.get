# 📺 100 YouTube Channels Automation Tool

A free, stealth-enabled automation framework designed to manage and automate **100 YouTube Channels** using **5 Main Gmail Accounts** (20 Brand Channels each), operating with **1-by-1 or 2-by-2 sequential worker execution**.

---

## 🏛️ System Architecture

* **5 Isolated Profiles (`profile_1` to `profile_5`):** Each represents one main Google account and holds its own persistent Chrome browser data directory (cookies, localStorage, session tokens).
* **20 Brand Channels per Account (100 Channels Total):** Channels `ch_001` through `ch_100` are mapped to their respective Gmail parent profiles.
* **Stealth Playwright Engine:** Uses customized Chromium arguments (`--disable-blink-features=AutomationControlled`, mocked `navigator.webdriver`, real desktop user-agent, custom viewport) to prevent Google botguard detection.
* **Sequential / Low-Concurrency Worker:** Runs 1-by-1 or 2-by-2 with randomized human jitter delays between tasks (45–120s) to keep memory usage under 1.5 GB RAM and maintain high account health.

---

## 🚀 Quick Start Guide

### 1. Initialize the Database
Creates the SQLite database (`youtube_network.db`) and seeds the 5 Gmail profiles and 100 brand channels:
```powershell
python manage.py init
```

### 2. View Profiles and Channel Network
```powershell
# View the 5 main Gmail profiles
python manage.py profiles

# View channels (or filter by profile)
python manage.py channels
python manage.py channels --profile profile_1
```

### 3. Log In to the 5 Gmail Accounts (One-Time Setup)
Run the `login` command for each profile. It opens a **visible, real browser window** where you log into your Gmail account, complete 2FA, and access YouTube Studio.
```powershell
python manage.py login profile_1
python manage.py login profile_2
# Repeat for profile_3, profile_4, profile_5
```

### 4. Create 20 Realistic Channels per Account
To automatically generate realistic human brand channels on YouTube (e.g., *Lucas Bennett*, *Lily Jenkins*) with clean handles and sync them directly to your database:
```powershell
# Create channels for profile_1 up to 20
python manage.py create-channels profile_1 --count 20

# Run with visible window if you want to watch it create them:
python manage.py create-channels profile_1 --count 20 --headful
```
*Note: A safe delay of 20–35s is applied between each channel creation to respect Google's velocity limits.*
*When you close the browser window, the tool automatically verifies session health and marks the profile `READY` in the database. Cookies are saved permanently.*

---

## 🌐 Configuring Proxies (Optional but Recommended)
To prevent all 5 Gmail accounts from sharing the exact same IP, assign a static residential proxy to each profile:
```powershell
# Set proxy for profile_1
python manage.py set-proxy profile_1 http://username:password@proxy_ip:port

# Clear proxy (use direct connection)
python manage.py set-proxy profile_1 ""
```

---

## 📤 Uploading & Queueing Videos

### Method A: Queue a Single Upload via CLI
```powershell
python manage.py queue-add ch_001 "media/video1.mp4" "Incredible Facts You Did Not Know #Shorts" --desc "Subscribe for daily facts!" --tags "facts,shorts,viral" --visibility PUBLIC
```

### Method B: Bulk Queue via CSV (Great for 100 Channels)
Prepare a CSV file (see `sample_batch_upload.csv`) with the columns:
`channel_id,video_path,title,description,tags,visibility,made_for_kids`

Then import:
```powershell
python manage.py queue-csv sample_batch_upload.csv
```

### Check Queue Status:
```powershell
python manage.py queue-list
python manage.py stats
```

---

## ⚙️ Running the Automation Worker

### 1-by-1 Sequential (Recommended & Safest):
```powershell
python worker.py --concurrency 1
```

### 2-by-2 Low Concurrency:
```powershell
python worker.py --concurrency 2
```

### Visible Browser Mode (for debugging / watching it upload):
```powershell
python worker.py --concurrency 1 --headful
```

### Continuous Mode (Keep worker running in the background):
```powershell
python worker.py --concurrency 1 --continuous
```

---

## 🖥️ Local Web Dashboard & Video Dispatcher UI

You can launch the complete visual dispatcher UI with a single command:
```powershell
python ui.py
```
*(Or double-click `run_ui.bat`)*

It automatically opens your browser at **`http://localhost:8000`** where you can:
1. **Paste any video link** (YouTube Shorts, YouTube video, TikTok, Instagram Reels, or local MP4 path). It downloads automatically via `yt-dlp`.
2. **Select your target channels** with checkboxes (e.g., select all 10 live channels or pick specific ones).
3. **Queue & Auto-Upload 1-by-1:** Click the button to start the background sequential worker, complete with real-time progress updates and clickable video links!

---

## 🛡️ Anti-Ban Best Practices
1. **Never upload the exact same video file across channels:** Make small edits, re-encode, or use unique variations so YouTube's automated hash filter doesn't flag them as duplicate spam.
2. **Respect the Cooldown:** The worker enforces randomized 45–120s delays between sequential uploads to look like organic user activity.
3. **Keep Profiles Isolated:** Each profile directory inside `profiles/` stores its own distinct cookies and state—do not manually copy or swap folders between profiles.
