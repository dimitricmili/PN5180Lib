"""Simple PN5180 UID test.

Run this on the Raspberry Pi with the PN5180 wired to SPI0, BUSY on GPIO 25,
and RST on GPIO 24. It waits for a single ISO15693 card, prints the UID, and
exits.
"""

import time

from pn5180lib import ISO15693


def main() -> None:
    print("PN5180 UID test")
    print("Hold one ISO15693 card near the reader...\n")

    with ISO15693(debug=False) as reader:
        while True:
            try:
                cards = reader.inventory()
            except Exception as exc:
                print(f"Reader error: {exc}")
                time.sleep(1)
                continue

            if cards:
                uid = cards[0]
                print(f"Card detected. UID: {uid}")
                return

            time.sleep(0.2)


if __name__ == "__main__":
    main()