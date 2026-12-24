import sqlite3
from contextlib import contextmanager
from datetime import datetime
from typing import Optional, List, Dict, Any, Iterator
from config import DB_PATH, PROFILES_DIR, TOTAL_PROFILES, CHANNELS_PER_PROFILE

@contextmanager
def get_connection() -> Iterator[sqlite3.Connection]:
    conn = sqlite3.connect(str(DB_PATH), timeout=15.0)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA synchronous=NORMAL;")
        conn.execute("PRAGMA busy_timeout=10000;")
        with conn:
            yield conn
    finally:
        conn.close()

def init_db():
    with get_connection() as conn:
        cursor = conn.cursor()
        
        # 1. Profiles Table (5 Main Gmail accounts)
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS profiles (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            email TEXT,
            proxy TEXT,
            user_data_dir TEXT NOT NULL,
            status TEXT DEFAULT 'ready',
            notes TEXT,
            last_login_at TIMESTAMP,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        """)

        # 2. Channels Table
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS channels (
            id TEXT PRIMARY KEY,
            profile_id TEXT NOT NULL,
            name TEXT NOT NULL,
            channel_id TEXT,
            handle TEXT,
            niche TEXT DEFAULT 'Personal',
            status TEXT DEFAULT 'active',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(profile_id) REFERENCES profiles(id) ON DELETE CASCADE
        );
        """)

        # 3. Watch / View Queue Table
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS watch_queue (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            channel_id TEXT NOT NULL,
            video_url TEXT NOT NULL,
            target_duration INTEGER NOT NULL, -- duration to watch in seconds
            actual_duration INTEGER DEFAULT 0,
            like_video INTEGER DEFAULT 0,
            status TEXT DEFAULT 'pending', -- 'pending', 'watching', 'completed', 'failed'
            error_message TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            completed_at TIMESTAMP,
            FOREIGN KEY(channel_id) REFERENCES channels(id) ON DELETE CASCADE
        );
        """)

        # 4. Upload Queue Table
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS upload_queue (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            channel_id TEXT NOT NULL,
            video_path TEXT NOT NULL,
            title TEXT NOT NULL,
            description TEXT DEFAULT '',
            tags TEXT DEFAULT '',
            visibility TEXT DEFAULT 'PUBLIC',
            publish_date TEXT,
            made_for_kids INTEGER DEFAULT 0,
            status TEXT DEFAULT 'pending', -- 'pending', 'in_progress', 'completed', 'failed'
            video_url TEXT,
            error_message TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            completed_at TIMESTAMP,
            FOREIGN KEY(channel_id) REFERENCES channels(id) ON DELETE CASCADE
        );
        """)

        # 5. Activity Logs
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS activity_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            level TEXT DEFAULT 'INFO',
            profile_id TEXT,
            channel_id TEXT,
            message TEXT NOT NULL
        );
        """)

        cursor.execute("CREATE INDEX IF NOT EXISTS idx_watch_queue_status_id ON watch_queue(status, id);")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_upload_queue_status_id ON upload_queue(status, id);")

        conn.commit()

# --- Profiles CRUD ---
def get_all_profiles() -> List[Dict[str, Any]]:
    with get_connection() as conn:
        rows = conn.execute("SELECT * FROM profiles ORDER BY id ASC").fetchall()
        return [dict(r) for r in rows]

def get_profile(profile_id: str) -> Optional[Dict[str, Any]]:
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM profiles WHERE id = ?", (profile_id,)).fetchone()
        return dict(row) if row else None

def update_profile(profile_id: str, **kwargs):
    fields = [f"{k} = ?" for k in kwargs.keys()]
    values = list(kwargs.values()) + [profile_id]
    with get_connection() as conn:
        conn.execute(f"UPDATE profiles SET {', '.join(fields)} WHERE id = ?", values)
        conn.commit()

# --- Channels CRUD ---
def get_all_channels(profile_id: Optional[str] = None) -> List[Dict[str, Any]]:
    with get_connection() as conn:
        if profile_id:
            rows = conn.execute("SELECT * FROM channels WHERE profile_id = ? ORDER BY id ASC", (profile_id,)).fetchall()
        else:
            rows = conn.execute("SELECT * FROM channels ORDER BY id ASC").fetchall()
        return [dict(r) for r in rows]

def get_channel(channel_id: str) -> Optional[Dict[str, Any]]:
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM channels WHERE id = ?", (channel_id,)).fetchone()
        return dict(row) if row else None

def update_channel(channel_id: str, **kwargs):
    fields = [f"{k} = ?" for k in kwargs.keys()]
    values = list(kwargs.values()) + [channel_id]
    with get_connection() as conn:
        conn.execute(f"UPDATE channels SET {', '.join(fields)} WHERE id = ?", values)
        conn.commit()

# --- Watch Queue CRUD ---
def add_watch_job(channel_id: str, video_url: str, target_duration: int, like_video: bool = False) -> int:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
        INSERT INTO watch_queue (channel_id, video_url, target_duration, like_video, status)
        VALUES (?, ?, ?, ?, 'pending')
        """, (channel_id, video_url, target_duration, 1 if like_video else 0))
        conn.commit()
        return cursor.lastrowid

def add_watch_jobs_batch(jobs: List[tuple]) -> int:
    """Bulk-insert watch jobs [(channel_id, video_url, target_duration, like_int), ...]."""
    if not jobs:
        return 0
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.executemany("""
        INSERT INTO watch_queue (channel_id, video_url, target_duration, like_video, status)
        VALUES (?, ?, ?, ?, 'pending')
        """, jobs)
        conn.commit()
        return len(jobs)

def get_pending_watch_jobs(limit: int = 1) -> List[Dict[str, Any]]:
    with get_connection() as conn:
        rows = conn.execute("""
        SELECT q.*, c.profile_id, c.name as channel_name, c.handle as channel_handle, p.user_data_dir, p.proxy, p.email as profile_email
        FROM watch_queue q
        JOIN channels c ON q.channel_id = c.id
        JOIN profiles p ON c.profile_id = p.id
        WHERE q.status = 'pending' AND p.status != 'paused'
        ORDER BY q.id ASC
        LIMIT ?
        """, (limit,)).fetchall()
        return [dict(r) for r in rows]

def get_pending_watch_jobs_distinct(limit: int = 1) -> List[Dict[str, Any]]:
    """
    Fetch pending watch jobs guaranteeing:
    1. Unique profile_id per batch (collision-free parallel execution).
    2. Balanced round-robin distribution across active video_urls (e.g. 8 parallel across 4 links = 2 bots/link).
    """
    with get_connection() as conn:
        rows = conn.execute("""
        SELECT q.*, c.profile_id, c.name as channel_name, c.handle as channel_handle, p.user_data_dir, p.proxy, p.email as profile_email
        FROM watch_queue q
        JOIN channels c ON q.channel_id = c.id
        JOIN profiles p ON c.profile_id = p.id
        WHERE q.status = 'pending' AND p.status != 'paused'
        ORDER BY q.id ASC
        """).fetchall()

        if not rows:
            return []

        # Group pending jobs by video_url in FIFO order
        by_url: Dict[str, List[Dict[str, Any]]] = {}
        for r in rows:
            d = dict(r)
            by_url.setdefault(d["video_url"], []).append(d)

        selected = []
        seen_profiles = set()
        seen_job_ids = set()
        url_keys = list(by_url.keys())

        # Round-robin across each link so parallel bots divide evenly across all links
        while len(selected) < limit:
            picked_in_pass = False
            for url in url_keys:
                if len(selected) >= limit:
                    break
                queue_for_url = by_url[url]
                for job in queue_for_url:
                    if job["id"] in seen_job_ids:
                        continue
                    if job["profile_id"] not in seen_profiles:
                        seen_profiles.add(job["profile_id"])
                        seen_job_ids.add(job["id"])
                        selected.append(job)
                        picked_in_pass = True
                        break
            if not picked_in_pass:
                break

        return selected

def update_watch_job_status(job_id: int, status: str, actual_duration: int = 0, error_message: str = None):
    with get_connection() as conn:
        completed_at = datetime.now().isoformat() if status in ('completed', 'failed') else None
        conn.execute("""
        UPDATE watch_queue
        SET status = ?, actual_duration = COALESCE(?, actual_duration), error_message = ?, completed_at = COALESCE(?, completed_at)
        WHERE id = ?
        """, (status, actual_duration if actual_duration > 0 else None, error_message, completed_at, job_id))
        conn.commit()

def get_watch_queue_summary() -> Dict[str, int]:
    with get_connection() as conn:
        rows = conn.execute("""
        SELECT status, COUNT(*) as count FROM watch_queue GROUP BY status
        """).fetchall()
        summary = {"pending": 0, "watching": 0, "completed": 0, "failed": 0, "cancelled": 0}
        for r in rows:
            if r["status"] in summary:
                summary[r["status"]] = r["count"]
        return summary

def cancel_all_watch_jobs() -> int:
    """Immediately marks all pending and watching jobs as cancelled."""
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
        UPDATE watch_queue 
        SET status = 'cancelled', error_message = 'Cancelled by user', completed_at = CURRENT_TIMESTAMP
        WHERE status IN ('pending', 'watching')
        """)
        conn.commit()
        return cursor.rowcount

def clear_completed_watch_jobs() -> int:
    """Removes all finished, cancelled, or failed jobs from history."""
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM watch_queue WHERE status IN ('completed', 'cancelled', 'failed')")
        conn.commit()
        return cursor.rowcount

def recover_interrupted_watch_jobs() -> int:
    """Resets watch jobs left in 'watching' from an unexpected exit back to 'pending'."""
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
        UPDATE watch_queue
        SET status = 'pending', error_message = NULL
        WHERE status = 'watching'
        """)
        conn.commit()
        return cursor.rowcount

# --- Network Seeding & Upload Queue CRUD ---
def seed_default_network():
    """Seeds default profiles and placeholder brand channels without overwriting existing rows."""
    with get_connection() as conn:
        cursor = conn.cursor()
        ch_num = 1
        for p_idx in range(1, TOTAL_PROFILES + 1):
            profile_id = f"profile_{p_idx}"
            user_data_dir = str((PROFILES_DIR / profile_id).resolve())
            cursor.execute("""
            INSERT OR IGNORE INTO profiles (id, name, user_data_dir, status)
            VALUES (?, ?, ?, 'needs_login')
            """, (profile_id, f"Profile {p_idx}", user_data_dir))

            for _ in range(CHANNELS_PER_PROFILE):
                channel_id = f"ch_{ch_num:03d}"
                cursor.execute("""
                INSERT OR IGNORE INTO channels (id, profile_id, name, status)
                VALUES (?, ?, ?, 'active')
                """, (channel_id, profile_id, f"Channel #{ch_num}"))
                ch_num += 1
        conn.commit()

def add_queue_job(
    channel_id: str,
    video_path: str,
    title: str,
    description: str = "",
    tags: str = "",
    visibility: str = "PUBLIC",
    publish_date: Optional[str] = None,
    made_for_kids: bool = False,
) -> int:
    """Adds a video upload job to upload_queue and returns its new row ID."""
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
        INSERT INTO upload_queue (channel_id, video_path, title, description, tags, visibility, publish_date, made_for_kids, status)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'pending')
        """, (channel_id, video_path, title, description, tags, visibility.upper(), publish_date, 1 if made_for_kids else 0))
        conn.commit()
        return cursor.lastrowid

def get_pending_jobs(limit: int = 1) -> List[Dict[str, Any]]:
    """Fetches pending upload jobs joined with channel and profile metadata."""
    with get_connection() as conn:
        rows = conn.execute("""
        SELECT q.*, c.profile_id, c.name as channel_name, p.user_data_dir, p.proxy
        FROM upload_queue q
        JOIN channels c ON q.channel_id = c.id
        JOIN profiles p ON c.profile_id = p.id
        WHERE q.status = 'pending' AND p.status != 'paused'
        ORDER BY q.id ASC
        LIMIT ?
        """, (limit,)).fetchall()
        return [dict(r) for r in rows]

def get_queue_summary() -> Dict[str, int]:
    """Returns counts of upload_queue jobs grouped by status."""
    with get_connection() as conn:
        rows = conn.execute("""
        SELECT status, COUNT(*) as count FROM upload_queue GROUP BY status
        """).fetchall()
        summary = {"pending": 0, "in_progress": 0, "completed": 0, "failed": 0}
        for r in rows:
            if r["status"] in summary:
                summary[r["status"]] = r["count"]
        return summary

def update_job_status(
    job_id: int,
    status: str,
    video_url: Optional[str] = None,
    error_message: Optional[str] = None,
):
    """Updates an upload_queue job's status and optional result/error metadata."""
    with get_connection() as conn:
        completed_at = datetime.now().isoformat() if status in ("completed", "failed") else None
        conn.execute("""
        UPDATE upload_queue
        SET status = ?,
            video_url = COALESCE(?, video_url),
            error_message = ?,
            completed_at = COALESCE(?, completed_at)
        WHERE id = ?
        """, (status, video_url, error_message, completed_at, job_id))
        conn.commit()

def recover_interrupted_upload_jobs() -> int:
    """Resets upload jobs left in 'in_progress' from an unexpected exit back to 'pending'."""
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
        UPDATE upload_queue
        SET status = 'pending', error_message = NULL
        WHERE status = 'in_progress'
        """)
        conn.commit()
        return cursor.rowcount

def log_activity(message: str, level: str = "INFO", profile_id: str = None, channel_id: str = None):
    with get_connection() as conn:
        conn.execute("""
        INSERT INTO activity_logs (level, profile_id, channel_id, message)
        VALUES (?, ?, ?, ?)
        """, (level, profile_id, channel_id, message))
        conn.commit()

# Ensure table exists on import
init_db()
