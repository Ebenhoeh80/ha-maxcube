"""Tests of the M message (rooms and devices) when the Cube sends it empty or unreadable.

Some Cubes send ``M:`` with no argument on every connection. The library then reads no rooms and no
devices, so after a restart Home Assistant would have no entities. The integration remembers the
last readable M message and uses it in that case (synthetic addresses and names, no hardware).
"""

from __future__ import annotations

import base64
import logging
from collections.abc import Iterator

import pytest
from fake_cube import (
    MODE_MANUAL,
    FakeCube,
    FakeDevice,
    FakeRoom,
    build_c_line,
    build_h_line,
    build_l_line,
    build_m_line,
)
from maxcube_local.cube import MaxCubeWithStatus
from maxcube_local.linkstatus import LinkStatusMaxCube

try:
    import pytest_socket
except ImportError:  # the plain job has no socket guard; the Home Assistant job has one
    pytest_socket = None

WARNING_TEXT = "Error processing response message"
ROOMS = [FakeRoom(1, "Living room")]
DEVICES = [
    FakeDevice("0A1B01", "Thermostat living", "ZZZ0000010", 1, "thermostat"),
    FakeDevice("0A1B02", "Window bedroom", "ZZZ0000011", 1, "window"),
]


@pytest.fixture(autouse=True)
def _allow_loopback_only() -> Iterator[None]:
    """Open loopback for the fake Cube where pytest-socket blocks sockets, then block again."""
    if pytest_socket is None:
        yield
        return
    pytest_socket.enable_socket()
    pytest_socket.socket_allow_hosts(["127.0.0.1"])
    yield
    pytest_socket.disable_socket(allow_unix_socket=True)


def m_argument(devices: list[FakeDevice], rooms: list[FakeRoom]) -> str:
    """The argument of a full M message (what follows ``M:``)."""
    return build_m_line(devices, rooms)[len("M:") :]


def bare_cube() -> MaxCubeWithStatus:
    """A cube object without a connection, for feeding the M parser directly."""
    cube = object.__new__(MaxCubeWithStatus)
    cube.rooms = []
    cube.devices = []
    cube._fallback_c_configs = {}
    cube._fallback_devices = set()
    cube._fallback_device_names = {}
    return cube


def names(cube: MaxCubeWithStatus) -> dict[str, str]:
    return {device.rf_address: device.name for device in cube.devices}


def test_empty_m_without_memory_gives_no_devices_and_no_library_warning(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.WARNING)
    with FakeCube() as fake:
        fake.add_room(1, "Living room")
        fake.add_device("0A1B01", "Thermostat living", room_id=1)
        fake.set_empty_m(True)
        linked = LinkStatusMaxCube(host="127.0.0.1", port=fake.port)
        linked.disconnect()
    assert linked.device_by_rf("0A1B01") is not None
    assert linked.m_message_missing is True
    assert WARNING_TEXT not in caplog.text


def test_empty_m_uses_the_remembered_message_after_a_fresh_connection() -> None:
    with FakeCube() as fake:
        fake.add_room(1, "Living room")
        fake.add_device("0A1B01", "Thermostat living", room_id=1)
        first = LinkStatusMaxCube(host="127.0.0.1", port=fake.port)
        first.disconnect()
        remembered = first.last_m_message
        assert remembered
        fake.set_empty_m(True)
        # A new object, as after a restart of Home Assistant: only the saved message is known.
        second = LinkStatusMaxCube(host="127.0.0.1", port=fake.port, last_m_message=remembered)
        second.disconnect()
    assert names(second) == {"0A1B01": "Thermostat living"}
    assert second.rooms and second.rooms[0].name == "Living room"
    assert second.m_message_missing is True


def test_a_valid_m_replaces_the_remembered_one() -> None:
    old_remembered = m_argument(DEVICES, ROOMS).split(",")[2]  # the saved form: Base64 only
    renamed = [FakeDevice("0A1B01", "Kitchen", "ZZZ0000010", 1, "thermostat")]
    with FakeCube() as fake:
        fake.add_room(1, "Living room")
        fake.add_device("0A1B01", "Kitchen", room_id=1)
        linked = LinkStatusMaxCube(host="127.0.0.1", port=fake.port, last_m_message=old_remembered)
        linked.disconnect()
    assert names(linked) == {"0A1B01": "Kitchen"}
    assert linked.m_message_missing is False
    assert linked.last_m_message != old_remembered
    assert linked.last_m_message == m_argument(renamed, ROOMS).split(",")[2]


def test_a_v2_m_payload_with_daylight_byte_rebuilds_the_live_layout() -> None:
    v2 = bytearray([86, 2, 1, 1, 1])
    v2 += b"R"
    v2 += bytes.fromhex("0A1B01")
    v2.append(1)
    v2.append(1)
    v2 += bytes.fromhex("0A1B01")
    v2 += b"ZZZ0000010"
    v2.append(1)
    v2 += b"D"
    v2.append(1)
    v2.append(1)  # V2 daylight-saving byte

    payload = base64.b64encode(bytes(v2)).decode("ascii")
    cube = bare_cube()
    cube.parse_m_message(f"00,01,{payload}")

    assert cube.m_message_missing is False
    assert cube.last_m_message == payload
    assert len(cube.rooms) == 1
    assert cube.rooms[0].name == "R"
    assert names(cube) == {"0A1B01": "D"}


def test_an_unreadable_m_with_memory_uses_the_memory() -> None:
    cube = bare_cube()
    cube.parse_m_message(m_argument(DEVICES, ROOMS))
    cube.parse_m_message("00,01,!!!not base64!!!")
    assert names(cube) == {"0A1B01": "Thermostat living", "0A1B02": "Window bedroom"}
    assert cube.m_message_missing is True


def test_a_broken_remembered_message_is_discarded_without_failing_the_poll() -> None:
    cube = bare_cube()
    cube.last_m_message = "!!!not base64!!!"

    cube.parse_m_message("00,01,")

    assert cube.devices == []
    assert cube.m_message_missing is True
    assert cube.last_m_message is None


def test_a_semantically_empty_remembered_message_is_discarded() -> None:
    cube = bare_cube()
    cube.last_m_message = m_argument([], []).split(",", 2)[2]

    cube.parse_m_message("00,01,")

    assert cube.devices == []
    assert cube.rooms == []
    assert cube.m_message_missing is True
    assert cube.last_m_message is None


def test_a_semantically_empty_m_payload_is_not_a_complete_device_list() -> None:
    cube = bare_cube()
    cube.parse_m_message(m_argument([], []))
    assert cube.devices == []
    assert cube.rooms == []
    assert cube.m_message_missing is True


def test_m_with_only_an_unsupported_device_type_is_not_complete() -> None:
    data = bytearray([0, 0, 1, 1, 1])
    data += b"R"
    data += bytes.fromhex("0A1B01")
    data.append(1)
    data.append(5)  # unsupported Eco/push type
    data += bytes.fromhex("0A1B01")
    data += b"ZZZ0000010"
    data.append(1)
    data += b"D"
    data.append(1)
    payload = base64.b64encode(bytes(data)).decode("ascii")

    cube = bare_cube()
    cube.parse_m_message(f"00,01,{payload}")
    assert cube.devices == []
    assert cube.rooms == []
    assert cube.m_message_missing is True


@pytest.mark.parametrize("message", ["", "00,01", "00,01,"])
def test_an_empty_or_short_m_without_memory_does_nothing(message: str) -> None:
    cube = bare_cube()
    cube.parse_m_message(message)
    assert cube.devices == []
    assert cube.rooms == []
    assert cube.m_message_missing is True


def test_a_c_payload_rebuilds_a_minimal_device_when_m_is_missing() -> None:
    cube = bare_cube()
    cube.m_message_missing = True
    cube._fallback_c_configs = {}
    payload = bytearray(29 + 182)
    payload[1:4] = bytes.fromhex("0A1B01")
    payload[4] = 1
    payload[5] = 1
    payload[8:18] = b"ZZZ0000010"

    cube.parse_c_message("0A1B01," + base64.b64encode(bytes(payload)).decode())

    device = cube.device_by_rf("0A1B01")
    assert device is not None
    assert device.is_thermostat()
    assert device.room_id == 1
    assert device.serial == "ZZZ0000010"


def test_saved_serial_names_are_used_by_the_c_fallback() -> None:
    cube = bare_cube()
    cube.m_message_missing = True
    cube._fallback_c_configs = {}
    cube._fallback_device_names = {"ZZZ0000010": "Thermostat Bad"}
    payload = bytearray(29 + 182)
    payload[1:4] = bytes.fromhex("0A1B01")
    payload[4] = 1
    payload[5] = 1
    payload[8:18] = b"ZZZ0000010"

    cube.parse_c_message("0A1B01," + base64.b64encode(bytes(payload)).decode())

    device = cube.device_by_rf("0A1B01")
    assert device is not None
    assert device.name == "Thermostat Bad"


def test_c_fallback_does_not_mutate_a_device_restored_from_m() -> None:
    cube = bare_cube()
    cube.parse_m_message(m_argument(DEVICES, ROOMS))
    device = cube.device_by_rf("0A1B01")
    assert device is not None
    original_type = device.type
    original_room = device.room_id
    original_serial = device.serial

    payload = bytearray(29 + 182)
    payload[1:4] = bytes.fromhex("0A1B01")
    payload[4] = 3
    payload[5] = 9
    payload[8:18] = b"OTHER000001"
    cube.m_message_missing = True
    cube.parse_c_message("0A1B01," + base64.b64encode(bytes(payload)).decode())

    assert device.type == original_type
    assert device.room_id == original_room
    assert device.serial == original_serial


def test_a_valid_m_without_memory_is_read_and_remembered() -> None:
    cube = bare_cube()
    cube.parse_m_message(m_argument(DEVICES, ROOMS))
    assert names(cube) == {"0A1B01": "Thermostat living", "0A1B02": "Window bedroom"}
    assert cube.m_message_missing is False
    assert cube.last_m_message == m_argument(DEVICES, ROOMS).split(",")[2]


def test_a_valid_m_read_twice_does_not_duplicate_devices_or_rooms() -> None:
    cube = bare_cube()
    message = m_argument(DEVICES, ROOMS)
    cube.parse_m_message(message)
    first_devices = list(cube.devices)
    cube.parse_m_message(message)
    assert cube.devices == first_devices
    assert len(cube.rooms) == 1


def test_a_complete_m_rebuilds_the_device_and_room_lists() -> None:
    cube = bare_cube()
    cube.parse_m_message(m_argument(DEVICES, ROOMS))
    thermostat = cube.device_by_rf("0A1B01")
    thermostat.target_temperature = 21.5

    replacement_devices = [FakeDevice("0A1B01", "Renamed", "ZZZ0000010", 1, "thermostat")]
    cube.parse_m_message(m_argument(replacement_devices, ROOMS))

    assert names(cube) == {"0A1B01": "Renamed"}
    assert cube.device_by_rf("0A1B01") is thermostat
    assert thermostat.target_temperature == 21.5


def test_a_multi_fragment_m_does_not_replace_the_remembered_configuration() -> None:
    cube = bare_cube()
    complete = m_argument(DEVICES, ROOMS)
    cube.parse_m_message(complete)

    cube.parse_m_message("2,3," + complete.split(",", 2)[2])

    assert names(cube) == {"0A1B01": "Thermostat living", "0A1B02": "Window bedroom"}
    assert cube.m_message_missing is True


def test_a_fragment_does_not_replace_the_remembered_configuration() -> None:
    cube = bare_cube()
    complete = m_argument(DEVICES, ROOMS)
    cube.parse_m_message(complete)

    fragment = complete.replace("00,01,", "00,02,")
    cube.parse_m_message(fragment)

    assert names(cube) == {"0A1B01": "Thermostat living", "0A1B02": "Window bedroom"}
    assert cube.m_message_missing is True


def test_remembered_m_keeps_the_values_already_read() -> None:
    cube = bare_cube()
    cube.parse_m_message(m_argument(DEVICES, ROOMS))
    thermostat = cube.device_by_rf("0A1B01")
    thermostat.target_temperature = 21.5
    thermostat.mode = MODE_MANUAL
    cube.parse_m_message("")
    assert cube.device_by_rf("0A1B01") is thermostat
    assert thermostat.target_temperature == 21.5
    assert thermostat.mode == MODE_MANUAL


class NoMCube(FakeCube):
    """A Cube that sends H, C and L on connect, but no M line at all."""

    def frames(self) -> list[str]:
        return [line for line in super().frames() if not line.startswith("M:")]


def test_a_connection_without_m_line_uses_the_remembered_message() -> None:
    with FakeCube() as fake:
        fake.add_room(1, "Living room")
        fake.add_device("0A1B01", "Thermostat living", room_id=1)
        first = LinkStatusMaxCube(host="127.0.0.1", port=fake.port)
        first.disconnect()
        remembered = first.last_m_message
    assert remembered
    with NoMCube() as fake:
        fake.add_room(1, "Living room")
        fake.add_device("0A1B01", "Thermostat living", room_id=1)
        second = LinkStatusMaxCube(host="127.0.0.1", port=fake.port, last_m_message=remembered)
        second.disconnect()
    assert names(second) == {"0A1B01": "Thermostat living"}
    assert second.m_message_missing is True


def test_without_m_and_without_memory_rebuilds_devices_from_c_and_l() -> None:
    class NoMemoryCube(FakeCube):
        def frames(self) -> list[str]:
            return [line for line in super().frames() if not line.startswith("M:")]

    with NoMemoryCube() as fake:
        fake.add_room(1, "Living room")
        fake.add_device("0A1B01", "Thermostat living", room_id=1, setpoint=21.5, actual=19.0)
        cube = LinkStatusMaxCube(host="127.0.0.1", port=fake.port)
        try:
            device = cube.device_by_rf("0A1B01")
            assert device is not None
            assert device.target_temperature == 21.5
            assert device.actual_temperature == 19.0
            assert cube.m_message_missing is True
        finally:
            cube.disconnect()


def test_c_before_empty_m_still_rebuilds_a_fallback_device() -> None:
    class CBeforeEmptyM(FakeCube):
        def frames(self) -> list[str]:
            with self._lock:
                lines = [build_h_line(self.serial, self.firmware, self.duty_cycle, self.free_slots)]
                lines += [build_c_line(d) for d in self.devices if d.kind != "window"]
                lines.append("M:")
                lines.append(build_l_line(self.devices))
            return lines

    with CBeforeEmptyM() as fake:
        fake.add_room(1, "Living room")
        fake.add_device("0A1B01", "Thermostat living", room_id=1, setpoint=21.5)
        fake.set_empty_m(True)
        cube = LinkStatusMaxCube(host="127.0.0.1", port=fake.port)
        try:
            device = cube.device_by_rf("0A1B01")
            assert device is not None
            assert device.is_thermostat()
            assert device.room_id == 1
            assert device.target_temperature == 21.5
            assert cube.m_message_missing is True
        finally:
            cube.disconnect()


def test_persistent_polls_without_m_line_keep_the_device_list() -> None:
    with FakeCube() as fake:
        fake.add_room(1, "Living room")
        fake.add_device("0A1B01", "Thermostat living", room_id=1)
        cube = LinkStatusMaxCube(host="127.0.0.1", port=fake.port)
        try:
            devices = list(cube.devices)
            cube.last_m_message = m_argument(
                [FakeDevice("0A1B01", "Kitchen", "ZZZ0000010", 1, "thermostat")], ROOMS
            ).split(",")[2]
            cube.update()
            cube.update()
        finally:
            cube.disconnect()
    assert cube.devices == devices
    assert names(cube) == {"0A1B01": "Thermostat living"}
    assert cube.m_message_missing is False


def test_the_missing_flag_follows_each_poll() -> None:
    cube = bare_cube()
    cube.parse_m_message(m_argument(DEVICES, ROOMS))
    flags = []
    for message in ["", "", "", m_argument(DEVICES, ROOMS), ""]:
        cube.parse_m_message(message)
        flags.append(cube.m_message_missing)
    assert flags == [True, True, True, False, True]
    assert names(cube) == {"0A1B01": "Thermostat living", "0A1B02": "Window bedroom"}
