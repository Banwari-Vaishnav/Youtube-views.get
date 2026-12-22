# YouTube Multi-Link Automation & Mobile IP Rotation Hub

A stealth-enabled Playwright automation framework for managing YouTube brand channels, running **multi-link parallel watch campaigns**, pacing views in **configurable hits (waves)**, randomizing browser fingerprints on every launch, and rotating your public IP automatically using an **Android phone via ADB**.

---

## Features

* **Multi-Link Parallel Watcher UI (`ui.py`):** Paste `N` YouTube / Shorts links, assign bots per link (or auto-distribute evenly), and run multiple parallel browsers across isolated Chrome profile folders.
* **Balanced Round-Robin Scheduling:** Parallel bots divide evenly across all active links (for example, `M` parallel bots across `N` links).
* **Hit / Wave Pacing:** Control **Views per Hit** (e.g., 100 views per hit) and **Duration Between Hits** (minutes or seconds) with a live countdown in the UI.
* **Smart Auto-Like:** Checks `aria-pressed` hydration state before clicking so videos already liked are never unliked.
* **ADB Mobile IP Rotation (`auto_mobile_rotator.py`):** Automatically cycles mobile data on a USB-connected Android phone (`svc data disable; svc data enable`) to obtain a fresh carrier IP.
* **Per-Launch Fingerprint Randomization (`fingerprint.py`):** Randomizes screen/viewport, DPR, CPU/RAM hints, WebGL GPU, Canvas noise, AudioContext jitter, and Client Hints on every launch.
* **Low-Resource ("Potato") Mode:** Disables GPU/crashpad/audio utility processes, caps V8 heap to 128 MB, drops playback quality to `144p` (`tiny`), blocks fonts/ads/trackers, and lowers Chrome process priority to `BELOW_NORMAL`.
* **CLI Channel Manager & Upload Worker (`manage.py`, `worker.py`):** Initialize profiles, log in via real Chrome, create/sync brand channels, and queue video uploads individually or via CSV.

---

## Prerequisites

* **Windows 10/11**
* **Python 3.10+** (added to `PATH`)
* **Google Chrome** installed
* **Android phone** with active **4G/5G mobile data** and a **USB data cable** (required for ADB IP rotation)

---

## Step 1: Install Python Dependencies

Open PowerShell inside the project folder and run:

```powershell
pip install playwright fastapi uvicorn pydantic psutil beautifulsoup4
playwright install chromium
```

*(Chrome itself is used automatically when installed; Playwright is still required as the driver.)*

---

## Step 2: Install Android ADB Tools (`platform-tools`)

ADB is **required** for automatic mobile IP rotation. `auto_mobile_rotator.py` automatically looks for `platform-tools\adb.exe` inside the project root (or falls back to global `adb` in your system `PATH`).

1. Download the official **Android SDK Platform-Tools for Windows** from Google:
   * <https://developer.android.com/tools/releases/platform-tools>
2. Extract the downloaded ZIP file.
3. Place the extracted `platform-tools` folder directly inside this project folder so the path looks like:
   ```text
   Youtube-Automate-GitHub/
   ├── platform-tools/
   │   ├── adb.exe
   │   ├── AdbWinApi.dll
   │   ├── AdbWinUsbApi.dll
   │   └── ...
   ├── auto_mobile_rotator.py
   ├── ui.py
   └── ...
   ```
4. Verify ADB works by running in PowerShell inside the project folder:
   ```powershell
   .\platform-tools\adb.exe version
   ```
   You should see `Android Debug Bridge version ...`.

*(Optional)* If you already have `adb` installed globally and added to your Windows `PATH`, you can skip copying the `platform-tools` folder.

---

## Step 3: Set Up Your Android Phone for IP Rotation

1. **Enable Developer Options on your phone:**
   * Open **Settings → About phone → Software information**.
   * Tap **Build number** 7 times until it says *"You are now a developer!"*.
2. **Enable USB Debugging:**
   * Open **Settings → System → Developer options** (location varies slightly by brand).
   * Turn on **USB debugging**.
3. **Connect your phone to your PC:**
   * Plug in your Android phone using a **data-capable USB cable**.
   * Connect your PC to the phone's internet using **USB Tethering** (Settings → Network & internet → Hotspot & tethering → USB tethering) **or** the phone's **Mobile Hotspot**.
   * Make sure your PC is **not** also connected to another Wi-Fi/Ethernet network that overrides the mobile connection.
4. **Authorize your PC on the phone screen:**
   * Check for the popup *"Allow USB debugging?"*.
   * Tick **"Always allow from this computer"** and tap **Allow**.
5. **Verify your phone is detected:**
   ```powershell
   .\platform-tools\adb.exe devices
   ```
   Expected output:
   ```text
   List of devices attached
   XXXXXXXXXXXX    device
   ```
   * If it says `unauthorized`, unlock your phone and tap **Allow** on the USB debugging popup.
   * If the list is empty, try a different USB cable/port and make sure USB debugging is ON.
6. **Test a live IP rotation:**
   ```powershell
   python auto_mobile_rotator.py --test
   ```
   Expected output:
   ```text
   [SUCCESS] IP Rotated: 157.x.x.x -> 47.x.x.x
   ```
   You can also run the standalone 1-minute rotator loop anytime via `python auto_mobile_rotator.py` (or double-click `run_rotator.bat`).

---

## Step 4: Configure & Initialize Database & Profiles

1. *(Optional)* Set how many profiles and channels per profile you want in `config.py`:
   ```python
   TOTAL_PROFILES = <number_of_google_accounts>
   CHANNELS_PER_PROFILE = <channels_per_account>
   ```
2. Initialize the SQLite database (`youtube_network.db`):
   ```powershell
   python manage.py init
   ```
3. View your configured profiles and channels:
   ```powershell
   python manage.py profiles
   python manage.py channels
   ```
4. Log in to each Google account in **real Google Chrome** (one-time setup):
   ```powershell
   python manage.py login profile_1
   python manage.py login profile_2
   # Repeat for each profile you configured (profile_3, ..., profile_N)
   ```
   Complete sign-in / 2FA, verify YouTube opens, then close the Chrome window. Cookies are saved permanently inside `profiles/`.

5. Create or sync brand channels for each profile (set `--count` to however many channels you want):
   ```powershell
   python manage.py create-channels profile_1 --count <N>
   ```
   *(You can sync existing channels only with `python channel_creator.py profile_1 --sync-only`.)*

   > **Note:** Google allows creating a small number of brand channels immediately on new accounts. Creating additional channels under the same account typically requires completing **Advanced features** verification inside YouTube Studio (**Settings → Channel → Feature eligibility**).

6. *(Optional)* Duplicate profiles into separate folders so multiple brand channels under the same Google account can run in parallel without Chrome `ProcessSingleton` lock errors:
   * Edit the profile mapping and replace the `example.gmail.com` placeholders in `setup_10_parallel_profiles.py` to match the profiles you want to clone.
   * Make sure no Chrome windows are open for those profiles, then run:
     ```powershell
     python setup_10_parallel_profiles.py
     ```

---

## Step 5: Launch the Multi-Link Web Dashboard

Start the server:

```powershell
python ui.py
```

*(Or double-click `run_ui.bat`.)*

Open **`http://localhost:8000`** in your browser:

1. **Paste `N` Links:** Enter one YouTube Short or `watch?v=...` URL per line in **YouTube Links**.
2. **Assign Bots per Link:** On the right panel (**2. Assign Bots per Link**), each link gets its own card:
   * Click **Distribute** to split bots evenly across all links (best for parallel speed).
   * Click **All** to assign every bot to every link.
   * Or check/uncheck individual bots per link.
3. **Configure Timing & Concurrency:**
   * **Watch Duration Range (Seconds):** Randomized watch duration per session.
   * **Repeat Rounds per Channel:** How many times each assigned bot watches its link.
   * **Parallel Watchers per Cycle:** Choose how many simultaneous browsers to run per cycle (evenly balanced across active links).
   * **Rotate IP after every X Cycles:** `1` = fresh mobile IP after every cycle.
   * **Views per Hit (Wave Size):** `0` = continuous, or e.g. `100` to pause after every 100 views.
   * **Duration Between Hits:** Wait time in minutes or seconds between hits (with live countdown shown in the top bar).
   * **Enable Mobile IP Rotation** & **Automatically Like Video** toggles.
4. Click **Launch Watch Campaign**.
5. Use the status filter tabs (**All / Completed / Watching / Pending**) to monitor live progress, or **Pause Worker** / **Stop All Tasks** anytime.

---

## Optional: Proxies & Video Upload Worker

### Assign a Proxy to a Profile
```powershell
python manage.py set-proxy profile_1 http://username:password@proxy_ip:port

# Clear proxy
python manage.py set-proxy profile_1 ""
```

### Queue & Run Video Uploads
```powershell
# Single video
python manage.py queue-add ch_001 "media/video1.mp4" "Title #Shorts" --desc "Description" --tags "tag1,tag2" --visibility PUBLIC

# Bulk CSV (see sample_batch_upload.csv)
python manage.py queue-csv sample_batch_upload.csv

# Start upload worker
python worker.py --concurrency 1
```

---

## Troubleshooting

| Issue | Fix |
| :--- | :--- |
| `No Android device found via USB` | Check USB cable (must support data), enable **USB Debugging**, and run `.\platform-tools\adb.exe devices`. |
| `Phone [...] is unauthorized` | Unlock the phone screen and tap **Allow** on the USB debugging prompt (check *"Always allow"*). |
| IP doesn't change after rotation | Ensure PC internet is coming from the phone's **USB Tethering / Hotspot** (not home Wi-Fi). Some carriers briefly reassign the same IP—wait a second cycle. |
| `ProcessSingleton` / profile locked | Close any open Chrome window using that profile or stop lingering tasks via **Stop All Tasks** in the UI. |
| `python: can't open file ... manage.py` | Make sure your terminal is inside the project directory (`cd "path\to\Youtube-Automate-GitHub"`). |

---

## Privacy & Safety Note

Never commit your local data to Git. The included `.gitignore` already excludes:
* `profiles/` (live Google login cookies & sessions)
* `*.db`, `*.db-shm`, `*.db-wal` (account emails, channels, history)
* `platform-tools/` (local ADB binaries)
* `screenshots/`, `logs/`, `media/`, `__pycache__/`, `.env*`
