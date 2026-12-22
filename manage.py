import sys
import csv
import argparse
from pathlib import Path
from tabulate import tabulate

import db
import config
from browser import launch_manual_login
from worker import run_worker_loop
from channel_creator import create_channels_for_profile

def cmd_init(args):
    print("[*] Initializing database...")
    db.init_db()
    db.seed_default_network()
    print("[OK] Database initialized and seeded with:")
    print(f"     - {config.TOTAL_PROFILES} Main Gmail Profiles (profile_1 to profile_{config.TOTAL_PROFILES})")
    print(f"     - {config.TOTAL_PROFILES * config.CHANNELS_PER_PROFILE} Brand Channels (20 per Gmail = 100 total)")
    print("\nNext step: Run 'python manage.py profiles' to inspect them, or 'python manage.py login profile_1' to log in.")

def cmd_profiles(args):
    profiles = db.get_all_profiles()
    if not profiles:
        print("[!] No profiles found. Run 'python manage.py init' first.")
        return

    table_data = []
    for p in profiles:
        channels = db.get_all_channels(profile_id=p["id"])
        status_display = p["status"].upper()
        if p["status"] == "ready":
            status_display = f"\033[92m{status_display}\033[0m"
        elif p["status"] == "needs_login":
            status_display = f"\033[93m{status_display}\033[0m"

        table_data.append([
            p["id"],
            p["name"],
            p["email"] or "(not set)",
            p["proxy"] or "(direct / no proxy)",
            len(channels),
            status_display,
            p["notes"] or ""
        ])

    headers = ["Profile ID", "Name", "Email", "Proxy", "Channels", "Status", "Notes"]
    print("\n=== 5 MAIN GMAIL PROFILES ===")
    print(tabulate(table_data, headers=headers, tablefmt="rounded_grid"))
    print("\nTip: To log into a profile, run: python manage.py login <profile_id>")

def cmd_channels(args):
    channels = db.get_all_channels(profile_id=args.profile)
    if not channels:
        print(f"[!] No channels found{' for profile ' + args.profile if args.profile else ''}.")
        return

    table_data = []
    for c in channels:
        table_data.append([
            c["id"],
            c["profile_id"],
            c["name"],
            c["niche"] or "General",
            c["status"].upper()
        ])

    headers = ["Channel ID", "Profile ID", "Channel Name", "Niche", "Status"]
    filter_msg = f" (Profile: {args.profile})" if args.profile else f" (Total: {len(channels)})"
    print(f"\n=== YOUTUBE CHANNELS{filter_msg} ===")
    print(tabulate(table_data[:50], headers=headers, tablefmt="rounded_grid"))
    if len(table_data) > 50:
        print(f"... and {len(table_data) - 50} more channels. Use '--profile profile_1' to filter.")

def cmd_login(args):
    profile = db.get_profile(args.profile_id)
    if not profile:
        print(f"[!] Profile '{args.profile_id}' not found. Check 'python manage.py profiles'.")
        return
    launch_manual_login(args.profile_id)

def cmd_set_proxy(args):
    profile = db.get_profile(args.profile_id)
    if not profile:
        print(f"[!] Profile '{args.profile_id}' not found.")
        return
    db.update_profile(args.profile_id, proxy=args.proxy)
    print(f"[OK] Updated proxy for {args.profile_id} to: {args.proxy or '(direct / no proxy)'}")

def cmd_set_channel(args):
    ch = db.get_channel(args.channel_id)
    if not ch:
        print(f"[!] Channel '{args.channel_id}' not found.")
        return
    updates = {}
    if args.name:
        updates["name"] = args.name
    if args.niche:
        updates["niche"] = args.niche
    if args.status:
        updates["status"] = args.status
    if updates:
        db.update_channel(args.channel_id, **updates)
        print(f"[OK] Updated channel {args.channel_id}: {updates}")

def cmd_queue_add(args):
    ch = db.get_channel(args.channel_id)
    if not ch:
        print(f"[!] Channel '{args.channel_id}' not found. Check 'python manage.py channels'.")
        return

    video_path = Path(args.video_path).resolve()
    if not video_path.exists():
        print(f"[!] Error: Video file does not exist at: {video_path}")
        return

    job_id = db.add_queue_job(
        channel_id=args.channel_id,
        video_path=str(video_path),
        title=args.title,
        description=args.desc or "",
        tags=args.tags or "",
        visibility=args.visibility.upper(),
        publish_date=args.schedule,
        made_for_kids=args.kids
    )
    print(f"[OK] Added Job #{job_id} to queue for Channel '{ch['name']}' ({args.channel_id})")

def cmd_queue_csv(args):
    csv_path = Path(args.csv_file).resolve()
    if not csv_path.exists():
        print(f"[!] CSV file not found: {csv_path}")
        return

    added = 0
    with open(csv_path, mode="r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            ch_id = row.get("channel_id", "").strip()
            v_path = row.get("video_path", "").strip()
            title = row.get("title", "").strip()
            if not ch_id or not v_path or not title:
                continue

            resolved_path = Path(v_path)
            if not resolved_path.is_absolute():
                resolved_path = (csv_path.parent / v_path).resolve()

            db.add_queue_job(
                channel_id=ch_id,
                video_path=str(resolved_path),
                title=title,
                description=row.get("description", ""),
                tags=row.get("tags", ""),
                visibility=row.get("visibility", "PUBLIC").upper(),
                publish_date=row.get("publish_date"),
                made_for_kids=row.get("made_for_kids", "0") in ("1", "true", "True")
            )
            added += 1

    print(f"[OK] Successfully imported {added} jobs into the upload queue from {csv_path.name}")

def cmd_queue_list(args):
    summary = db.get_queue_summary()
    print("\n=== UPLOAD QUEUE SUMMARY ===")
    print(f"Pending: {summary['pending']} | In Progress: {summary['in_progress']} | Completed: {summary['completed']} | Failed: {summary['failed']}")
    
    with db.get_connection() as conn:
        rows = conn.execute("""
        SELECT q.id, q.channel_id, c.profile_id, c.name as channel_name, q.title, q.visibility, q.status, q.video_url, q.error_message
        FROM upload_queue q
        JOIN channels c ON q.channel_id = c.id
        ORDER BY q.id DESC
        LIMIT 30
        """).fetchall()

    if not rows:
        print("\nNo jobs in queue. Add one with 'python manage.py queue-add' or 'python manage.py queue-csv'.")
        return

    table_data = []
    for r in rows:
        status_disp = r["status"].upper()
        if r["status"] == "completed":
            status_disp = f"\033[92m{status_disp}\033[0m"
        elif r["status"] == "failed":
            status_disp = f"\033[91m{status_disp}\033[0m"
        elif r["status"] == "pending":
            status_disp = f"\033[93m{status_disp}\033[0m"

        table_data.append([
            r["id"],
            f"{r['channel_name']} ({r['channel_id']})",
            r["profile_id"],
            r["title"][:30],
            r["visibility"],
            status_disp,
            r["video_url"] or r["error_message"] or ""
        ])

    headers = ["Job ID", "Target Channel", "Profile", "Title", "Visibility", "Status", "Result / URL"]
    print("\nRecent Queue Items:")
    print(tabulate(table_data, headers=headers, tablefmt="rounded_grid"))

def cmd_run(args):
    run_worker_loop(concurrency=args.concurrency, continuous=args.continuous, headless=not args.headful)

def cmd_stats(args):
    profiles = db.get_all_profiles()
    channels = db.get_all_channels()
    queue = db.get_queue_summary()

    ready_p = sum(1 for p in profiles if p["status"] == "ready")
    login_p = sum(1 for p in profiles if p["status"] == "needs_login")
    active_c = sum(1 for c in channels if c["status"] == "active")

    print("\n" + "=" * 45)
    print("      YOUTUBE NETWORK OVERVIEW (100 CHANNELS)")
    print("=" * 45)
    print(f"  Total Gmail Profiles:   {len(profiles)}")
    print(f"    - Ready & Verified:   {ready_p}")
    print(f"    - Needs Login:        {login_p}")
    print(f"  Total Brand Channels:   {len(channels)}")
    print(f"    - Active:             {active_c}")
    print(f"  Upload Queue:")
    print(f"    - Pending:            {queue['pending']}")
    print(f"    - In Progress:        {queue['in_progress']}")
    print(f"    - Completed:          {queue['completed']}")
    print(f"    - Failed:             {queue['failed']}")
    print("=" * 45 + "\n")

def cmd_create_channels(args):
    create_channels_for_profile(args.profile_id, count=args.count, headful=args.headful)

def main():
    parser = argparse.ArgumentParser(description="100 YouTube Channels Automation Control Center")
    subparsers = parser.add_subparsers(dest="command", help="Command to execute")

    # init
    subparsers.add_parser("init", help="Initialize database and seed 5 Gmail profiles & 100 channels")

    # profiles
    subparsers.add_parser("profiles", help="List all 5 Gmail profiles and their status")

    # channels
    ch_parser = subparsers.add_parser("channels", help="List brand channels")
    ch_parser.add_argument("--profile", type=str, help="Filter channels by profile ID (e.g. profile_1)")

    # login
    login_parser = subparsers.add_parser("login", help="Open a profile browser for manual Google login")
    login_parser.add_argument("profile_id", type=str, help="Profile ID to log in (e.g. profile_1)")

    # set-proxy
    proxy_parser = subparsers.add_parser("set-proxy", help="Set proxy for a profile")
    proxy_parser.add_argument("profile_id", type=str, help="Profile ID (e.g. profile_1)")
    proxy_parser.add_argument("proxy", type=str, nargs="?", default="", help="Proxy URL (e.g. http://user:pass@ip:port or empty to clear)")

    # set-channel
    sc_parser = subparsers.add_parser("set-channel", help="Update channel name or niche")
    sc_parser.add_argument("channel_id", type=str, help="Channel ID (e.g. ch_001)")
    sc_parser.add_argument("--name", type=str, help="New channel name")
    sc_parser.add_argument("--niche", type=str, help="Channel niche")
    sc_parser.add_argument("--status", type=str, choices=["active", "paused"], help="Channel status")

    # queue-add
    qa_parser = subparsers.add_parser("queue-add", help="Queue a video upload for a channel")
    qa_parser.add_argument("channel_id", type=str, help="Target channel ID (e.g. ch_001)")
    qa_parser.add_argument("video_path", type=str, help="Path to the video file")
    qa_parser.add_argument("title", type=str, help="Video title")
    qa_parser.add_argument("--desc", type=str, default="", help="Video description")
    qa_parser.add_argument("--tags", type=str, default="", help="Comma-separated tags")
    qa_parser.add_argument("--visibility", type=str, default="PUBLIC", choices=["PUBLIC", "UNLISTED", "PRIVATE"], help="Visibility")
    qa_parser.add_argument("--schedule", type=str, help="ISO schedule time (optional)")
    qa_parser.add_argument("--kids", action="store_true", help="Mark as made for kids")

    # queue-csv
    qc_parser = subparsers.add_parser("queue-csv", help="Bulk queue uploads from a CSV file")
    qc_parser.add_argument("csv_file", type=str, help="Path to CSV file")

    # queue-list
    subparsers.add_parser("queue-list", help="View upload queue status and recent items")

    # run
    run_parser = subparsers.add_parser("run", help="Run the upload worker (1-by-1 or 2-by-2)")
    run_parser.add_argument("--concurrency", type=int, default=1, choices=[1, 2], help="Simultaneous jobs (1 or 2)")
    run_parser.add_argument("--headful", action="store_true", help="Show browser window during uploads")
    run_parser.add_argument("--continuous", action="store_true", help="Keep running and polling for new jobs")

    # stats
    subparsers.add_parser("stats", help="Overview of network and queue statistics")

    # create-channels
    cc_parser = subparsers.add_parser("create-channels", help="Automatically create realistic brand channels on YouTube")
    cc_parser.add_argument("profile_id", type=str, help="Target profile ID (e.g. profile_1)")
    cc_parser.add_argument("--count", type=int, default=20, help="Number of channels to create (default: 20)")
    cc_parser.add_argument("--headful", action="store_true", help="Show browser window while creating")

    args = parser.parse_args()
    if not args.command:
        parser.print_help()
        sys.exit(1)

    cmds = {
        "init": cmd_init,
        "profiles": cmd_profiles,
        "channels": cmd_channels,
        "login": cmd_login,
        "set-proxy": cmd_set_proxy,
        "set-channel": cmd_set_channel,
        "queue-add": cmd_queue_add,
        "queue-csv": cmd_queue_csv,
        "queue-list": cmd_queue_list,
        "run": cmd_run,
        "stats": cmd_stats,
        "create-channels": cmd_create_channels,
    }
    cmds[args.command](args)

if __name__ == "__main__":
    main()
