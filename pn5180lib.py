"""Minimal PN5180 driver for Raspberry Pi SPI.

This module implements the small subset of the PN5180 host interface needed
to bring up the reader, run ISO15693 inventory scans, and expose a simple
Python API for the feeder application.
"""

from __future__ import annotations

import time
from abc import ABC, abstractmethod

try:
	import spidev  # type: ignore[import-not-found]
	import RPi.GPIO as GPIO  # type: ignore[import-not-found]
except ImportError as exc:  # pragma: no cover - makes local editing clearer
	raise SystemExit(
		"pn5180lib.py requires spidev and RPi.GPIO on a Raspberry Pi."
	) from exc


# PN5180 direct commands.
PN5180_WRITE_REGISTER = 0x00
PN5180_WRITE_REGISTER_OR_MASK = 0x01
PN5180_WRITE_REGISTER_AND_MASK = 0x02
PN5180_READ_REGISTER = 0x04
PN5180_WRITE_EEPROM = 0x06
PN5180_READ_EEPROM = 0x07
PN5180_SEND_DATA = 0x09
PN5180_READ_DATA = 0x0A
PN5180_SWITCH_MODE = 0x0B
PN5180_LOAD_RF_CONFIG = 0x11
PN5180_RF_ON = 0x16
PN5180_RF_OFF = 0x17


# PN5180 registers used by the inventory flow.
SYSTEM_CONFIG = 0x00
IRQ_ENABLE = 0x01
IRQ_STATUS = 0x02
IRQ_CLEAR = 0x03
IRQ_TX_RF_ON = 1 << 9
TRANSCEIVE_CONTROL = 0x04
TIMER1_RELOAD = 0x0C
TIMER1_CONFIG = 0x0F
RX_WAIT_CONFIG = 0x11
CRC_RX_CONFIG = 0x12
RX_STATUS = 0x13
CRC_TX_CONFIG = 0x19
RF_STATUS = 0x1D
SYSTEM_STATUS = 0x24
TEMP_CONTROL = 0x25

MAX_ISO15693_INVENTORY_RESPONSE_BYTES = 12


class PN5180Error(RuntimeError):
	"""Base error for PN5180 communication failures."""


class PN5180(ABC):
	"""Base PN5180 transport and helper methods."""

	def __init__(
		self,
		bus: int = 0,
		device: int = 0,
		debug: bool = False,
		busy_pin: int = 25,
		reset_pin: int = 24,
		cs_pin: int = 8,
		spi_speed_hz: int = 125_000,
	) -> None:
		self._spi = spidev.SpiDev()
		self._spi.open(bus, device)
		self._spi.no_cs = True
		self._spi.mode = 0
		self._spi.max_speed_hz = spi_speed_hz
		self._spi.bits_per_word = 8

		self._busy_pin = busy_pin
		self._reset_pin = reset_pin
		self._cs_pin = cs_pin
		self._debug = debug

		GPIO.setwarnings(False)
		GPIO.setmode(GPIO.BCM)
		GPIO.setup(self._busy_pin, GPIO.IN)
		GPIO.setup(self._reset_pin, GPIO.OUT, initial=GPIO.HIGH)
		GPIO.setup(self._cs_pin, GPIO.OUT, initial=GPIO.HIGH)

		self._reset()

	def close(self) -> None:
		"""Release SPI and GPIO resources."""
		try:
			self._spi.close()
		finally:
			GPIO.cleanup([self._busy_pin, self._reset_pin, self._cs_pin])

	def __enter__(self) -> "PN5180":
		return self

	def __exit__(self, exc_type, exc, tb) -> None:
		self.close()

	def _log(self, *args) -> None:
		if self._debug:
			print(*args)

	@staticmethod
	def _log_format_hex(data) -> str:
		return " ".join(f"0x{value:02X}" for value in data)

	def _wait_ready(self, timeout_s: float = 1.0) -> None:
		start = time.monotonic()
		while GPIO.input(self._busy_pin):
			if time.monotonic() - start > timeout_s:
				raise PN5180Error("PN5180 BUSY line did not go low")
			time.sleep(0.001)

	def _wait_busy(self, timeout_s: float = 1.0) -> None:
		start = time.monotonic()
		while not GPIO.input(self._busy_pin):
			if time.monotonic() - start > timeout_s:
				raise PN5180Error("PN5180 BUSY line did not go high")
			time.sleep(0.001)

	def _wait_for_irq(self, mask: int, timeout_s: float, description: str) -> int:
		deadline = time.monotonic() + timeout_s
		while True:
			status = int.from_bytes(self._read_register(IRQ_STATUS), byteorder="little")
			if status & mask:
				return status
			if time.monotonic() >= deadline:
				raise PN5180Error(f"Timed out waiting for {description} IRQ")
			time.sleep(0.005)

	def _reset(self) -> None:
		"""Pulse the hardware reset line to place the PN5180 in a known state."""
		GPIO.output(self._reset_pin, GPIO.LOW)
		time.sleep(0.02)
		GPIO.output(self._reset_pin, GPIO.HIGH)
		time.sleep(0.08)

	def _send(self, frame) -> None:
		self._wait_ready()
		GPIO.output(self._cs_pin, GPIO.LOW)
		try:
			time.sleep(0.005)
			self._spi.writebytes(list(frame))
			self._wait_busy()
		finally:
			GPIO.output(self._cs_pin, GPIO.HIGH)
		time.sleep(0.005)
		self._wait_ready()
		self._log("TX:", self._log_format_hex(frame))

	def _read(self, length: int):
		self._wait_ready()
		GPIO.output(self._cs_pin, GPIO.LOW)
		try:
			time.sleep(0.005)
			data = self._spi.readbytes(length)
			self._wait_busy()
		finally:
			GPIO.output(self._cs_pin, GPIO.HIGH)
		time.sleep(0.005)
		self._wait_ready()
		self._log("RX:", self._log_format_hex(data))
		return data

	def _send_string(self, text: str) -> None:
		self._send([ord(character) for character in text])

	def _write_register(self, address: int, content) -> None:
		payload = [PN5180_WRITE_REGISTER, address]
		payload.extend(list(content))
		self._send(payload)

	def _write_register_or_mask(self, address: int, content) -> None:
		payload = [PN5180_WRITE_REGISTER_OR_MASK, address]
		payload.extend(list(content))
		self._send(payload)

	def _write_register_and_mask(self, address: int, content) -> None:
		payload = [PN5180_WRITE_REGISTER_AND_MASK, address]
		payload.extend(list(content))
		self._send(payload)

	def _read_register(self, address: int):
		self._send([PN5180_READ_REGISTER, address])
		return self._read(4)

	def _card_has_responded(self) -> bool:
		"""Return True when the current RF transaction received bytes."""
		result = self._read_register(RX_STATUS)
		irq_status = self._read_register(IRQ_STATUS)

		self._log("RX_STATUS:", self._log_format_hex(result))
		self._log("IRQ_STATUS:", self._log_format_hex(irq_status))

		bytes_received = int.from_bytes(result, byteorder="little", signed=False) & 0x1FF
		if bytes_received > MAX_ISO15693_INVENTORY_RESPONSE_BYTES:
			self._bytes_in_card_buffer = 0
			raise PN5180Error(
				"Implausible ISO15693 RX byte count "
				f"{bytes_received}; RX_STATUS was {self._log_format_hex(result)}"
			)

		self._bytes_in_card_buffer = bytes_received
		self._collision_flag = bool((int.from_bytes(result, byteorder="little", signed=False) >> 18) & 1)
		self._collision_position = (
			int.from_bytes(result, byteorder="little", signed=False) >> 19
		) & 0x3F
		return bytes_received > 0

	@abstractmethod
	def _inventory(self):
		raise NotImplementedError

	@staticmethod
	def _format_uid(uid, reverse: bool = False) -> str:
		uid_bytes = list(uid)
		if reverse:
			uid_bytes.reverse()
		return " ".join(f"{byte:02X}" for byte in uid_bytes)

	def inventory(self, raw: bool = False):
		cards = self._inventory()
		if raw:
			return cards
		return [self._format_uid(card) for card in cards]


class ISO15693(PN5180):
	"""PN5180 reader configured for ISO15693 inventory scans."""

	def __init__(
		self,
		bus: int = 0,
		device: int = 0,
		debug: bool = False,
		busy_pin: int = 25,
		reset_pin: int = 24,
		cs_pin: int = 8,
		spi_speed_hz: int = 125_000,
	):
		super().__init__(
			bus=bus,
			device=device,
			debug=debug,
			busy_pin=busy_pin,
			reset_pin=reset_pin,
			cs_pin=cs_pin,
			spi_speed_hz=spi_speed_hz,
		)

	def _format_uid(self, uid):
		return super()._format_uid(uid, reverse=True)

	def _inventory(self):
		uids = []

		self._send([PN5180_LOAD_RF_CONFIG, 0x0D, 0x8D])
		self._send([PN5180_WRITE_REGISTER, IRQ_CLEAR, 0xFF, 0xFF, 0x0F, 0x00])
		self._send([PN5180_RF_ON, 0x00])
		try:
			self._wait_for_irq(IRQ_TX_RF_ON, 0.5, "RF field-on")
		except PN5180Error:
			self._send([PN5180_RF_OFF, 0x00])
			raise
		self._send([PN5180_WRITE_REGISTER, IRQ_CLEAR, 0xFF, 0xFF, 0x0F, 0x00])
		self._send([PN5180_WRITE_REGISTER_AND_MASK, SYSTEM_CONFIG, 0xF8, 0xFF, 0xFF, 0xFF])
		self._send([PN5180_WRITE_REGISTER_OR_MASK, SYSTEM_CONFIG, 0x03, 0x00, 0x00, 0x00])
		self._send([PN5180_SEND_DATA, 0x00, 0x06, 0x01, 0x00])

		try:
			for _slot in range(16):
				if self._card_has_responded():
					self._send([PN5180_READ_DATA, 0x00])
					response = self._read(self._bytes_in_card_buffer)
					self._log("Inventory response:", self._log_format_hex(response))

					if not self._collision_flag:
						if len(response) not in (10, 12):
							raise PN5180Error(
								"Invalid ISO15693 inventory response length "
								f"{len(response)} (expected 10 or 12 bytes)"
							)

						# The response contains flags, DSFID, the 8-byte UID,
						# and optionally the CRC bytes.
						uid = response[2:10]
						if len(uid) != 8:
							raise PN5180Error("ISO15693 inventory response has no complete UID")
						uids.append(uid)
					else:
						self._log("Ignoring collided ISO15693 inventory response")

				# EOF advances the reader to the next inventory slot. Send it
				# even when the current slot did not produce a response.
				self._send(
					[PN5180_WRITE_REGISTER_AND_MASK, 0x18, 0x3F, 0xFB, 0xFF, 0xFF]
				)
				self._send(
					[PN5180_WRITE_REGISTER_AND_MASK, SYSTEM_CONFIG, 0xF8, 0xFF, 0xFF, 0xFF]
				)
				self._send(
					[PN5180_WRITE_REGISTER_OR_MASK, SYSTEM_CONFIG, 0x03, 0x00, 0x00, 0x00]
				)
				self._send([PN5180_WRITE_REGISTER, IRQ_CLEAR, 0xFF, 0xFF, 0x0F, 0x00])
				self._send([PN5180_SEND_DATA, 0x00])
		finally:
			self._send([PN5180_RF_OFF, 0x00])

		return uids


class ISO14443(PN5180):
	"""Placeholder ISO14443 reader for API compatibility.

	The feeder currently uses ISO15693 tags, so this class is kept minimal.
	"""

	def _inventory(self):
		raise NotImplementedError("ISO14443 inventory is not implemented in this minimal driver.")


__all__ = [
	"PN5180",
	"ISO15693",
	"ISO14443",
	"PN5180Error",
]

