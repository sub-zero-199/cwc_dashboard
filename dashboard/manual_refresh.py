"""
Manual monitoring refresh script.
Runs the same monitoring cycle used by the scheduled background job.
"""

import argparse

from background_monitor import monitor_all_sites


def main():
    parser = argparse.ArgumentParser(description="Run monitoring cycle.")
    parser.add_argument("--site", help="Specific site name to refresh")
    args = parser.parse_args()

    target_sites = [args.site] if args.site else None

    print("=" * 60)
    print("MANUAL MONITORING CYCLE")
    print("=" * 60)
    monitor_all_sites(target_sites=target_sites, force_speedtest=True)
    print("=" * 60)
    print("Monitoring cycle completed.")


if __name__ == "__main__":
    main()

