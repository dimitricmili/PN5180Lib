# PN5180Lib

A small Python library for the **PN5180 NFC reader from NXP**. It was built for use with the **Raspberry Pi Zero 2 W**, and its SPI and GPIO settings can be customized for other Raspberry Pi models and wiring setups.

This library was originally built as a part of another project, the Fat Cat Feeder ([fc-feeder](https://github.com/dimitricmili/fc-feeder)). I thought it best to turn it into it's own library for others to use. Fat Cat Feeder is an availible simple example this library's use.

## Scope

This is a simple, basic implementation of the PN5180 interface—not a complete implementation of every PN5180 command or feature.

Currently, the library supports **ISO15693 inventory scans**. **ISO/IEC 14443 support is planned but is not implemented yet.**

With RPi-GPIO deprecated and not supported on the Raspberry Pi 5, This library does not currently support that board. Plans to test RPi-LGPIO for replacement are underway to widen the scope of the library.

## Wiring

The default configuration uses SPI0 and BCM GPIO numbering. Connect the PN5180 module to the Raspberry Pi as follows:

| PN5180 signal | Raspberry Pi physical pin | BCM GPIO | Notes |
|---|---:|---:|---|
| 3.3V | 1 | — | Power |
| GND | 6 | — | Ground |
| SCK | 23 | GPIO 11 | SPI0 clock |
| MOSI | 19 | GPIO 10 | SPI0 MOSI |
| MISO | 21 | GPIO 9 | SPI0 MISO |
| NSS / CS | 24 | GPIO 8 | Manually controlled chip select |
| RST | 18 | GPIO 24 | Reset |
| BUSY | 22 | GPIO 25 | Busy status |

Use a 3.3V-compatible connection and check your PN5180 module’s power requirements before wiring. The library uses BCM GPIO numbering; the physical-pin numbers above refer to the Raspberry Pi header.

The default SPI configuration is bus 0, device 0, mode 0, at 125 kHz. Chip select is controlled manually on GPIO 8.

## Basic usage

```python
from pn5180lib import ISO15693

with ISO15693() as reader:
    uids = reader.inventory()
    print(uids)