import subprocess
import time
import sys
import os
import logging
import urllib.request
import re
from pathlib import Path

# Automatically ensure local platform-tools is in PATH and resolve absolute adb.exe
LOCAL_PLATFORM_TOOLS = Path(__file__).resolve().parent / "platform-tools"
ADB_BIN = str(LOCAL_PLATFORM_TOOLS / "adb.exe") if (LOCAL_PLATFORM_TOOLS / "adb.exe").exists() else "adb"

if LOCAL_PLATFORM_TOOLS.exists():
    os.environ["PATH"] = str(LOCAL_PLATFORM_TOOLS) + os.pathsep + os.environ["PATH"]

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)]
)

def get_current_public_ip():
    """Fetches the laptop's current public IPv4 address quickly."""
    endpoints = ["https://api.ipify.org", "https://ifconfig.me/ip", "https://icanhazip.com"]
    for url in endpoints:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "curl/7.88.1"})
            with urllib.request.urlopen(req, timeout=3.5) as resp:
                ip = resp.read().decode().strip()
                if ip and re.match(r"^\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}$", ip):
                    return ip
        except Exception:
            continue
    return "Unknown"

def find_physical_phone_serial():
    """Finds the physical Android phone serial number from ADB."""
    try:
        out = subprocess.run([ADB_BIN, "devices"], capture_output=True, text=True, timeout=10).stdout
        lines = out.strip().splitlines()[1:]
        for line in lines:
            parts = line.split()
            if len(parts) >= 2:
                serial, state = parts[0], parts[1]
                if serial.startswith("127.0.0.1:") or serial.startswith("emulator-"):
                    continue
                if state == "device":
                    return serial, "device"
                elif state == "unauthorized":
                    return serial, "unauthorized"
    except Exception as e:
        logging.warning(f"Error checking adb devices: {e}")
    return None, None

def rotate_mobile_data(serial):
    """Toggles mobile data via ADB shell."""
    cmd = "svc data disable; sleep 1.5; svc data enable"
    try:
        subprocess.run([ADB_BIN, "-s", serial, "shell", cmd], capture_output=True, text=True, timeout=10)
        return True
    except Exception as e:
        logging.error(f"Failed to toggle data on {serial}: {e}")
        return False

def rotate_once() -> dict:
    """Performs an immediate single rotation and returns status dict."""
    serial, state = find_physical_phone_serial()
    if not serial:
        return {"success": False, "error": "No Android device found via USB."}
    if state == "unauthorized":
        return {"success": False, "error": f"Phone [{serial}] is unauthorized. Allow USB debugging."}

    old_ip = get_current_public_ip()
    rotate_mobile_data(serial)
    
    # Wait for carrier network negotiation & verify DNS/IP is back online
    time.sleep(2.5)
    new_ip = "Unknown"
    for _ in range(8):
        new_ip = get_current_public_ip()
        if new_ip != "Unknown":
            break
        time.sleep(1.0)
    
    changed = (new_ip != old_ip and new_ip != "Unknown")
    return {
        "success": True,
        "phone_serial": serial,
        "old_ip": old_ip,
        "new_ip": new_ip,
        "changed": changed
    }

def main():
    if len(sys.argv) > 1 and sys.argv[1] == "--test":
        res = rotate_once()
        if res["success"]:
            print(f"[SUCCESS] IP Rotated: {res['old_ip']} -> {res['new_ip']}")
        else:
            print(f"[!] Rotation failed: {res.get('error')}")
        return

    interval_seconds = 60
    logging.info("=" * 60)
    logging.info("FAST HEADLESS MOBILE DATA IP ROTATOR")
    logging.info(f"Using ADB: {ADB_BIN}")
    logging.info("=" * 60)

    phone_serial = None
    while not phone_serial:
        serial, state = find_physical_phone_serial()
        if not serial:
            logging.info("Searching for connected physical phone via USB... (Ensure USB Debugging is ON)")
            time.sleep(3)
        elif state == "unauthorized":
            logging.warning(f"Phone [{serial}] detected but UNAUTHORIZED! Tap 'Allow USB debugging' on your phone screen.")
            time.sleep(3)
        else:
            phone_serial = serial

    logging.info(f"Connected to Physical Phone: [{phone_serial}]")
    initial_ip = get_current_public_ip()
    logging.info(f"Initial Laptop Public IP: {initial_ip}")
    logging.info(f"Starting automatic 1-minute IP rotation loop...\n")

    cycle = 1
    while True:
        try:
            logging.info(f"--- [CYCLE #{cycle}] Triggering Instant Mobile Data Rotation on {phone_serial} ---")
            old_ip = get_current_public_ip()
            rotate_mobile_data(phone_serial)
            time.sleep(3)
            new_ip = get_current_public_ip()
            
            if new_ip != old_ip and new_ip != "Unknown":
                logging.info(f"SUCCESS: IP Changed from {old_ip} -> {new_ip}")
            else:
                logging.info(f"Data cycled. Current IP: {new_ip}")

            cycle += 1
            logging.info(f"Next IP rotation in {interval_seconds}s. Waiting...")
            for remaining in range(interval_seconds, 0, -10):
                time.sleep(min(10, remaining))
        except KeyboardInterrupt:
            logging.info("Rotator stopped by user.")
            break
        except Exception as e:
            logging.error(f"Unexpected error in loop: {e}")
            time.sleep(5)

if __name__ == "__main__":
    main()
