import time
import db
from channel_creator import create_channels_for_profile, sync_channels_from_youtube

PROFILES = ["profile_1", "profile_2", "profile_3", "profile_4", "profile_5"]
TARGET_COUNT = 20

def main():
    print("=" * 60)
    print("🎬 SEQUENTIAL 1-BY-1 CHANNEL CREATOR (100 TOTAL CHANNELS)")
    print(f"Goal: {TARGET_COUNT} Realistic Brand Channels per Account")
    print("=" * 60)

    for idx, p_id in enumerate(PROFILES, 1):
        print(f"\n===========================================================")
        print(f"[{idx}/{len(PROFILES)}] STARTING ACCOUNT: {p_id}")
        print(f"===========================================================")
        
        try:
            create_channels_for_profile(p_id, count=TARGET_COUNT, headful=False)
            print(f"[OK] {p_id} completed successfully!")
        except Exception as e:
            print(f"[!] Error on {p_id}: {e}")

        # Small 5s breath before opening next profile
        time.sleep(5)

    print("\n" + "=" * 60)
    print("🎉 ALL 5 ACCOUNTS PROCESSED! SYNCING FINAL OVERVIEW...")
    print("=" * 60)
    for p_id in PROFILES:
        sync_channels_from_youtube(p_id)

if __name__ == "__main__":
    main()
