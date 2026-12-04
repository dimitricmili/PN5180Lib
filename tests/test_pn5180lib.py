import importlib
import sys
import types
import unittest
from unittest.mock import Mock, call, patch


def load_driver():
	gpio = types.ModuleType("RPi.GPIO")
	gpio.BCM = 11
	gpio.IN = 1
	gpio.OUT = 0
	gpio.HIGH = 1
	gpio.LOW = 0
	gpio.setwarnings = Mock()
	gpio.setmode = Mock()
	gpio.setup = Mock()
	gpio.cleanup = Mock()
	gpio.input = Mock(return_value=0)
	gpio.output = Mock()

	rpi = types.ModuleType("RPi")
	rpi.GPIO = gpio

	spidev = types.ModuleType("spidev")
	spi = Mock()
	spidev.SpiDev = Mock(return_value=spi)
	spidev.test_spi = spi

	with patch.dict(sys.modules, {"RPi": rpi, "RPi.GPIO": gpio, "spidev": spidev}):
		sys.modules.pop("pn5180lib", None)
		return importlib.import_module("pn5180lib")


driver = load_driver()


class PN5180ResponseTests(unittest.TestCase):
	def test_default_busy_and_reset_pins_match_project_wiring(self):
		driver.GPIO.setup.reset_mock()
		reader = driver.ISO15693()

		driver.GPIO.setup.assert_any_call(25, driver.GPIO.IN)
		driver.GPIO.setup.assert_any_call(24, driver.GPIO.OUT, initial=driver.GPIO.HIGH)
		driver.GPIO.setup.assert_any_call(8, driver.GPIO.OUT, initial=driver.GPIO.HIGH)
		self.assertTrue(driver.spidev.test_spi.no_cs)
		reader.close()

	def test_send_holds_manual_cs_through_busy_handshake(self):
		reader = object.__new__(driver.ISO15693)
		reader._busy_pin = 25
		reader._cs_pin = 8
		reader._debug = False
		reader._spi = Mock()
		gpio_input = Mock(side_effect=[0, 1, 0])
		with patch.object(driver.GPIO, "input", gpio_input), patch.object(
			driver.time, "sleep"
		):
			reader._send([0x16, 0x00])

		reader._spi.writebytes.assert_called_once_with([0x16, 0x00])
		self.assertEqual(
			driver.GPIO.output.call_args_list[-2:],
			[call(8, driver.GPIO.LOW), call(8, driver.GPIO.HIGH)],
		)

	def test_read_holds_manual_cs_through_busy_handshake(self):
		reader = object.__new__(driver.ISO15693)
		reader._busy_pin = 25
		reader._cs_pin = 8
		reader._debug = False
		reader._spi = Mock()
		reader._spi.readbytes.return_value = [0xA5, 0x5A]
		gpio_input = Mock(side_effect=[0, 1, 0])
		with patch.object(driver.GPIO, "input", gpio_input), patch.object(
			driver.time, "sleep"
		):
			self.assertEqual(reader._read(2), [0xA5, 0x5A])

		reader._spi.readbytes.assert_called_once_with(2)
		self.assertEqual(
			driver.GPIO.output.call_args_list[-2:],
			[call(8, driver.GPIO.LOW), call(8, driver.GPIO.HIGH)],
		)

	def test_rf_on_wait_checks_completion_irq(self):
		reader = object.__new__(driver.ISO15693)
		reader._read_register = Mock(return_value=(1 << 9).to_bytes(4, "little"))

		self.assertEqual(reader._wait_for_irq(1 << 9, 0.5, "RF field-on"), 1 << 9)

	def test_valid_rx_status_extracts_nine_bit_byte_count(self):
		reader = object.__new__(driver.ISO15693)
		reader._debug = False
		reader._read_register = Mock(
			side_effect=[(10).to_bytes(4, "little"), bytes(4)]
		)

		self.assertTrue(reader._card_has_responded())
		self.assertEqual(reader._bytes_in_card_buffer, 10)

	def test_implausible_rx_status_is_reported(self):
		reader = object.__new__(driver.ISO15693)
		reader._debug = False
		reader._read_register = Mock(
			side_effect=[(63).to_bytes(4, "little"), bytes(4)]
		)

		with self.assertRaises(driver.PN5180Error):
			reader._card_has_responded()

	def test_empty_slots_still_send_eof(self):
		reader = object.__new__(driver.ISO15693)
		reader._debug = False
		reader._send = Mock()
		reader._card_has_responded = Mock(return_value=False)
		reader._wait_for_irq = Mock(return_value=driver.IRQ_TX_RF_ON)

		self.assertEqual(reader._inventory(), [])
		eof_frames = [
			call.args[0]
			for call in reader._send.call_args_list
			if call.args[0] == [driver.PN5180_SEND_DATA, 0x00]
		]
		self.assertEqual(len(eof_frames), 16)
		self.assertIn([driver.PN5180_RF_OFF, 0x00], [
			call.args[0] for call in reader._send.call_args_list
		])

	def test_inventory_returns_only_uid_bytes(self):
		reader = object.__new__(driver.ISO15693)
		reader._debug = False
		reader._send = Mock()
		reader._bytes_in_card_buffer = 12
		reader._collision_flag = False
		uid_lsb_first = bytes.fromhex("BE 93 A0 82 00 01 04 E0")
		reader._card_has_responded = Mock(
			side_effect=[True] + [False] * 15
		)
		reader._wait_for_irq = Mock(return_value=driver.IRQ_TX_RF_ON)
		reader._read = Mock(return_value=[0x00, 0x00] + list(uid_lsb_first) + [0x00, 0x00])

		self.assertEqual(reader._inventory(), [list(uid_lsb_first)])
		self.assertEqual(reader._format_uid(uid_lsb_first), "E0 04 01 00 82 A0 93 BE")

	def test_malformed_frame_still_turns_rf_off(self):
		reader = object.__new__(driver.ISO15693)
		reader._debug = False
		reader._send = Mock()
		reader._bytes_in_card_buffer = 9
		reader._collision_flag = False
		reader._card_has_responded = Mock(return_value=True)
		reader._wait_for_irq = Mock(return_value=driver.IRQ_TX_RF_ON)
		reader._read = Mock(return_value=[0] * 9)

		with self.assertRaises(driver.PN5180Error):
			reader._inventory()

		self.assertEqual(
			reader._send.call_args_list[-1].args[0],
			[driver.PN5180_RF_OFF, 0x00],
		)


if __name__ == "__main__":
	unittest.main()
