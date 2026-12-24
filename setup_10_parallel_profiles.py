import os
import sys
import shutil
import time
import psutil
from pathlib import Path
import db

def kill_profile_chromes():
    print("[*] Ensuring no Chrome processes are locking profile folders...")
    profiles_dir_marker = str((Path(__file__).parent / "profiles").resolve()).lower()
    for proc in psutil.process_iter(['pid', 'name', 'cmdline']):
        try:
            if (proc.info.get('name') or '').lower() == 'chrome.exe':
                cmd = ' '.join(proc.info.get('cmdline') or []).lower()
                if profiles_dir_marker in cmd or 'profiles/profile_' in cmd or 'profiles\\profile_' in cmd:
                    proc.kill()
        except Exception:
            pass
    time.sleep(1)

def clone_profiles():
    base_dir = Path(__file__).parent.resolve()
    profiles_dir = base_dir / "profiles"
    
    mapping = {
        "profile_1": "profile_1_b",
        "profile_2": "profile_2_b",
        "profile_3": "profile_3_b",
        "profile_4": "profile_4_b",
        "profile_5": "profile_5_b",
    }
    
    ignore_func = shutil.ignore_patterns('*Cache*', 'Crashpad', '*.log', 'lockfile', 'Singleton*')
    
    for src_id, dst_id in mapping.items():
        src_path = profiles_dir / src_id
        dst_path = profiles_dir / dst_id
        
        if not src_path.exists():
            print(f"[!] Source profile folder {src_path} does not exist!")
            continue
            
        if dst_path.exists():
            print(f"[*] Removing existing destination folder {dst_path}...")
            shutil.rmtree(dst_path, ignore_errors=True)
            time.sleep(0.5)
            
        print(f"[*] Cloning {src_id} -> {dst_id}...")
        t0 = time.time()
        shutil.copytree(src_path, dst_path, ignore=ignore_func)
        t1 = time.time()
        print(f"    [OK] Cloned {dst_id} in {t1 - t0:.2f}s")

def update_database():
    print("\n[*] Updating SQLite database to link 10 distinct profiles...")
    
    profile_clones = [
        ("profile_1_b", "Profile 1 (Worker B)", "example.gmail.com", "profile_1_b"),
        ("profile_2_b", "Profile 2 (Worker B)", "example.gmail.com", "profile_2_b"),
        ("profile_3_b", "Profile 3 (Worker B)", "example.gmail.com", "profile_3_b"),
        ("profile_4_b", "Profile 4 (Worker B)", "example.gmail.com", "profile_4_b"),
        ("profile_5_b", "Profile 5 (Worker B)", "example.gmail.com", "profile_5_b"),
    ]
    
    channel_reassignments = {
        "ch_002": "profile_1_b",  # Lucas Bennett
        "ch_022": "profile_2_b",  # Luke Peterson
        "ch_042": "profile_3_b",  # Alice Ward
        "ch_062": "profile_4_b",  # Henry Miller
        "ch_082": "profile_5_b",  # Madeline Scott
    }
    
    with db.get_connection() as conn:
        # Register new profiles
        for pid, name, email, folder_name in profile_clones:
            user_data_dir = str((Path(__file__).parent / "profiles" / folder_name).resolve())
            conn.execute("""
            INSERT INTO profiles (id, name, email, user_data_dir, status, notes)
            VALUES (?, ?, ?, ?, 'ready', 'Dedicated parallel worker clone')
            ON CONFLICT(id) DO UPDATE SET
                user_data_dir = excluded.user_data_dir,
                status = 'ready',
                notes = 'Dedicated parallel worker clone'
            """, (pid, name, email, user_data_dir))
            print(f"    [OK] Profile '{pid}' saved.")
            
        # Reassign secondary channels to their dedicated worker profile
        for ch_id, new_pid in channel_reassignments.items():
            conn.execute("UPDATE channels SET profile_id = ? WHERE id = ?", (new_pid, ch_id))
            ch_info = conn.execute("SELECT name FROM channels WHERE id = ?", (ch_id,)).fetchone()
            ch_name = ch_info["name"] if ch_info else ch_id
            print(f"    [OK] Reassigned channel '{ch_name}' ({ch_id}) to '{new_pid}'")
            
        conn.commit()

def verify_10_concurrency():
    print("\n[*] Verifying 10-channel distinct batch scheduler...")
    jobs = db.get_pending_watch_jobs_distinct(limit=10)
    print(f"[*] Pulled {len(jobs)} jobs in a single batch (limit=10):")
    for j in jobs:
        print(f"    - Task #{j['id']} | Channel: {j['channel_name']} | Profile: {j['profile_id']}")
        
    all_profiles = db.get_all_profiles()
    print(f"\n[OK] Total active profiles in DB: {len(all_profiles)}")

if __name__ == "__main__":
    kill_profile_chromes()
    clone_profiles()
    update_database()
    verify_10_concurrency()
    print("\n[SUCCESS] 10x Parallel execution is now fully configured!")
