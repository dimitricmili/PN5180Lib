"""Continuously scan for ISO15693 tags with the PN5180 reader."""

import time

from pn5180lib import ISO15693


POLL_INTERVAL_SECONDS = 1.0


def main() -> None:
    try:
        with ISO15693() as reader:
            print("Scanning for ISO15693 tags. Press Ctrl+C to stop.")
            while True:
                for uid in reader.inventory():
                    print(f"Tag found: {uid}")
                time.sleep(POLL_INTERVAL_SECONDS)
    except KeyboardInterrupt:
        print("\nInventory loop stopped.")


if __name__ == "__main__":
    main()