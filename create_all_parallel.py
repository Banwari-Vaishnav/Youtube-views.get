import time
from concurrent.futures import ThreadPoolExecutor, as_completed
import db
from channel_creator import create_channels_for_profile, sync_channels_from_youtube

PROFILES = ["profile_1", "profile_2", "profile_3", "profile_4", "profile_5"]
TARGET_COUNT = 20

def run_worker_for_profile(profile_id: str):
    print(f"\n[>>> WORKER STARTED] Profile: {profile_id}")
    try:
        create_channels_for_profile(profile_id, count=TARGET_COUNT, headful=False)
        print(f"\n[<<< WORKER FINISHED] Profile: {profile_id} reached target {TARGET_COUNT} channels!")
    except Exception as e:
        print(f"[!] Error on {profile_id}: {e}")

def main():
    print("=" * 60)
    print("🚀 LAUNCHING 5-WAY PARALLEL CHANNEL CREATION")
    print(f"Goal: {TARGET_COUNT} Brand Channels per Gmail (100 Channels Total)")
    print(f"Profiles: {', '.join(PROFILES)}")
    print("=" * 60)

    # Launch all 5 profile workers concurrently in parallel
    with ThreadPoolExecutor(max_workers=len(PROFILES)) as executor:
        futures = {executor.submit(run_worker_for_profile, p_id): p_id for p_id in PROFILES}
        for future in as_completed(futures):
            p_id = futures[future]
            try:
                future.result()
            except Exception as e:
                print(f"[ERROR] Worker for {p_id} encountered an exception: {e}")

    print("\n" + "=" * 60)
    print("🎉 ALL 5 PROFILES COMPLETED PARALLEL CHANNEL CREATION!")
    print("=" * 60)

    # Final summary check
    for p_id in PROFILES:
        sync_channels_from_youtube(p_id)

if __name__ == "__main__":
    main()
