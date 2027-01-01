"""Tests of the link status against the fake Cube (synthetic frames, no Home Assistant, no hardware)."""

from __future__ import annotations

import base64
import socket
import threading
from collections.abc import Iterator
from typing import Any

import pytest
from fake_cube import (
    MODE_AUTO,
    MODE_BOOST,
    MODE_MANUAL,
    MODE_VACATION,
    FakeCube,
)
from maxcube.device import (
    MAX_DEVICE_BATTERY_LOW,
    MAX_DEVICE_BATTERY_OK,
    MAX_THERMOSTAT,
    MAX_WALL_THERMOSTAT,
    MAX_WINDOW_SHUTTER,
    MaxDevice,
)
from maxcube.windowshutter import MaxWindowShutter
from maxcube_local import cube as cube_module
from maxcube_local import schedule
from maxcube_local.linkstatus import LinkLossWatch, LinkStatusMaxCube

STALE_AFTER = 90.0


def connect(fake: FakeCube) -> LinkStatusMaxCube:
    """Connect the way the coordinator does: one short connection per poll (see ``_connect``)."""
    linked = LinkStatusMaxCube(host="127.0.0.1", port=fake.port)
    linked.use_persistent_connection = False
    linked.disconnect()
    return linked


def device_at(linked: LinkStatusMaxCube, rf_address: str) -> MaxDevice:
    device = linked.device_by_rf(rf_address)
    assert device is not None, rf_address
    return device


@pytest.fixture
def cube() -> Iterator[FakeCube]:
    """Two rooms and four devices: a thermostat, a window contact, a thermostat and a wall thermostat."""
    with FakeCube() as fake:
        fake.add_room(1, "Living room")
        fake.add_room(2, "Bedroom")
        fake.add_device(
            "0A1B01",
            "Thermostat living",
            room_id=1,
            valve=30,
            setpoint=21.5,
            actual=20.5,
            mode=MODE_MANUAL,
        )
        fake.add_device("0A1B02", "Window bedroom", kind="window", room_id=2)
        fake.add_device("0A1B03", "Thermostat bedroom", room_id=2, setpoint=17.0, actual=18.0)
        fake.add_device(
            "0A1B04", "Wall thermostat", kind="wall", room_id=1, setpoint=19.0, actual=25.6
        )
        yield fake


def test_devices_and_rooms_are_read(cube: FakeCube) -> None:
    linked = connect(cube)
    assert [(d.rf_address, d.type, d.name, d.room_id) for d in linked.devices] == [
        ("0A1B01", MAX_THERMOSTAT, "Thermostat living", 1),
        ("0A1B02", MAX_WINDOW_SHUTTER, "Window bedroom", 2),
        ("0A1B03", MAX_THERMOSTAT, "Thermostat bedroom", 2),
        ("0A1B04", MAX_WALL_THERMOSTAT, "Wall thermostat", 1),
    ]
    assert [(r.id, r.name) for r in linked.rooms] == [(1, "Living room"), (2, "Bedroom")]
    assert [d.serial for d in linked.devices] == [
        "ZZZ0000010",
        "ZZZ0000011",
        "ZZZ0000012",
        "ZZZ0000013",
    ]


def test_serial_and_firmware_of_the_cube_are_read(cube: FakeCube) -> None:
    linked = connect(cube)
    assert linked.serial == "ZZZ0000001"
    assert linked.firmware_version == "01.13"
    assert linked.rf_address == "0A1B2C"


def test_duty_cycle_and_free_slots_come_from_the_h_line(cube: FakeCube) -> None:
    cube.set_duty_cycle(42, 7)
    linked = connect(cube)
    assert (linked.duty_cycle, linked.free_memory_slots) == (42, 7)


def test_the_battery_flag_is_read_and_cleared(cube: FakeCube) -> None:
    cube.set_battery("0A1B01", True)
    linked = connect(cube)
    assert device_at(linked, "0A1B01").battery == MAX_DEVICE_BATTERY_LOW
    assert device_at(linked, "0A1B03").battery == MAX_DEVICE_BATTERY_OK

    cube.set_battery("0A1B01", False)
    linked.update()
    assert device_at(linked, "0A1B01").battery == MAX_DEVICE_BATTERY_OK


def test_the_link_flags_are_read_per_device(cube: FakeCube) -> None:
    cube.set_flags("0A1B03", initialized=False, error=True, link_error=True)
    linked = connect(cube)

    # bits1 0x12 (bit 4 and initialized), bits2 0x01 (manual)
    living = linked.device_status("0A1B01", STALE_AFTER)
    assert (living.initialized, living.error, living.link_error) == (True, False, False)
    assert living.raw_flags == "1201"
    assert living.stale is False
    assert living.last_heard is not None

    # bits1 0x18 (bit 4, error), bits2 0x40 (link error, auto)
    bedroom = linked.device_status("0A1B03", STALE_AFTER)
    assert (bedroom.initialized, bedroom.error, bedroom.link_error) == (False, True, True)
    assert bedroom.raw_flags == "1840"


def test_a_device_not_in_any_frame_is_unknown_and_stale(cube: FakeCube) -> None:
    status = connect(cube).device_status("FFFFFF", STALE_AFTER)
    assert (status.initialized, status.error, status.link_error, status.raw_flags) == (None,) * 4
    assert status.stale is True


def test_a_window_contact_with_six_bytes_does_not_crash(cube: FakeCube) -> None:
    linked = connect(cube)
    window = device_at(linked, "0A1B02")
    assert window.is_windowshutter()
    assert "0A1B02" in linked.last_heard
    # The thermostat behind the contact is still read correctly.
    bedroom = device_at(linked, "0A1B03")
    assert bedroom.target_temperature == 17.0
    assert bedroom.actual_temperature == pytest.approx(18.0)


def test_a_short_dead_telegram_does_not_crash() -> None:
    with FakeCube() as fake:
        fake.add_room(1, "Living room")
        fake.add_device("0A1B01", "Dead thermostat", short_telegram=True, valve=0, setpoint=20.0)
        fake.add_device("0A1B02", "Healthy thermostat", mode=MODE_MANUAL, valve=55, setpoint=21.0)
        linked = connect(fake)

    dead = linked.device_status("0A1B01", STALE_AFTER)
    assert dead.last_heard is not None
    assert (dead.initialized, dead.error, dead.link_error, dead.raw_flags) == (None,) * 4
    healthy = device_at(linked, "0A1B02")
    assert healthy.valve_position == 55
    assert healthy.target_temperature == 21.0


def test_a_short_telegram_as_last_entry_keeps_the_other_devices() -> None:
    with FakeCube() as fake:
        fake.add_room(1, "Living room")
        fake.add_device(
            "0A1B01",
            "Healthy thermostat",
            mode=MODE_MANUAL,
            valve=55,
            setpoint=21.0,
            actual=20.0,
            initialized=False,
            error=True,
        )
        fake.add_device("0A1B02", "Dead thermostat", short_telegram=True)
        linked = connect(fake)

    healthy = device_at(linked, "0A1B01")
    assert (healthy.valve_position, healthy.target_temperature) == (55, 21.0)
    healthy_status = linked.device_status("0A1B01", STALE_AFTER)
    assert (healthy_status.initialized, healthy_status.error, healthy_status.link_error) == (
        False,
        True,
        False,
    )

    # The 5-byte entry carries only the address: the measured values are unknown, not garbage.
    dead = device_at(linked, "0A1B02")
    assert (dead.valve_position, dead.target_temperature, dead.actual_temperature) == (None,) * 3
    assert (dead.mode, dead.battery) == (None, None)
    dead_status = linked.device_status("0A1B02", STALE_AFTER)
    assert dead_status.last_heard is not None
    assert dead_status.stale is False
    assert (
        dead_status.initialized,
        dead_status.error,
        dead_status.link_error,
        dead_status.raw_flags,
    ) == (None,) * 4


def test_a_window_contact_as_last_entry_keeps_the_other_devices() -> None:
    with FakeCube() as fake:
        fake.add_room(1, "Living room")
        fake.add_device(
            "0A1B01",
            "Thermostat",
            mode=MODE_MANUAL,
            valve=40,
            setpoint=19.5,
            actual=18.5,
            initialized=False,
            error=True,
        )
        fake.add_device("0A1B02", "Window", kind="window")
        linked = connect(fake)

    thermostat = device_at(linked, "0A1B01")
    assert (thermostat.valve_position, thermostat.target_temperature) == (40, 19.5)
    status = linked.device_status("0A1B01", STALE_AFTER)
    assert (status.initialized, status.error, status.link_error) == (False, True, False)

    # A 6-byte contact has no status byte inside its entry. Its open state is unknown, not a
    # guessed "closed" taken from the library's default.
    window = device_at(linked, "0A1B02")
    assert window.is_windowshutter()
    assert window.is_open is None
    window_status = linked.device_status("0A1B02", STALE_AFTER)
    assert window_status.last_heard is not None
    assert (window_status.initialized, window_status.link_error, window_status.raw_flags) == (
        None,
        None,
        None,
    )


@pytest.mark.parametrize(
    ("bits2", "expected"),
    [(0x00, False), (0x01, True), (0x02, True), (0x80, False), (0x81, True)],
)
def test_a_full_window_entry_reports_the_open_bit(bits2: int, expected: bool) -> None:
    window = MaxWindowShutter()
    window.type = MAX_WINDOW_SHUTTER
    # The length byte counts the following bytes: 11 means a 12-byte entry. bits2 sits at
    # offset 6, i.e. payload index 5, and either of its two low bits means "open".
    payload = bytearray(11)
    payload[0:3] = bytes.fromhex("0A1B02")
    payload[5] = bits2
    entry = bytes([11]) + bytes(payload)
    assert cube_module.split_l_entries(entry) == [entry]
    cube_module._apply_window_value(window, entry)
    assert window.is_open is expected


def test_a_bad_length_in_the_middle_discards_the_rest_of_the_l_message() -> None:
    good = bytes([11]) + bytes(11)
    bad = bytes([2]) + bytes(2)
    assert cube_module.split_l_entries(good + bad + good) == [good]


def test_a_window_reports_unknown_after_a_short_entry_replaces_an_open_one() -> None:
    """A later 6-byte telegram must clear a previously reported open state."""
    window = MaxWindowShutter()
    window.type = MAX_WINDOW_SHUTTER
    window.rf_address = "0A1B02"
    linked = object.__new__(cube_module.MaxCubeWithStatus)
    linked.devices = [window]
    full = bytearray(11)
    full[0:3] = bytes.fromhex("0A1B02")
    full[5] = 0x81  # bits2 at entry offset 6: open, battery low
    short = b"\x05" + bytes.fromhex("0A1B02") + b"\x00\x00"

    linked.parse_l_message(base64.b64encode(bytes([11]) + bytes(full)).decode())
    assert window.is_open is True
    linked.parse_l_message(base64.b64encode(short).decode())
    assert window.is_open is None


def test_thermostat_reads_actual_temperature_in_auto_and_manual(cube: FakeCube) -> None:
    cube.set_actual("0A1B01", 19.5)
    linked = connect(cube)
    assert device_at(linked, "0A1B01").actual_temperature == pytest.approx(19.5)

    cube.set_mode("0A1B01", MODE_AUTO)
    linked = connect(cube)
    assert device_at(linked, "0A1B01").actual_temperature == pytest.approx(19.5)


def test_wall_thermostat_reads_setpoint_and_actual_temperature_with_high_bit(
    cube: FakeCube,
) -> None:
    linked = connect(cube)
    wall = device_at(linked, "0A1B04")
    assert wall.is_wallthermostat()
    assert wall.target_temperature == 19.0
    assert wall.actual_temperature == pytest.approx(25.6)


def test_the_frame_carries_the_actual_temperature_in_boost(cube: FakeCube) -> None:
    """Sanity check of the fake itself: in boost mode the bytes of the frame hold the value."""
    cube.set_mode("0A1B01", MODE_BOOST)
    cube.set_actual("0A1B01", 21.0)
    l_line = cube.frames()[-1]
    data = base64.b64decode(l_line.removeprefix("L:"))
    assert data[0] == 11  # first entry: the living room thermostat
    assert (data[9] << 8) + data[10] == 210


@pytest.mark.xfail(
    strict=True, reason="library drops the actual temperature outside auto/manual mode"
)
@pytest.mark.parametrize("mode", [MODE_VACATION, MODE_BOOST])
def test_actual_temperature_is_read_in_boost_and_vacation(cube: FakeCube, mode: int) -> None:
    cube.set_mode("0A1B01", mode)
    cube.set_actual("0A1B01", 21.0)
    linked = connect(cube)
    assert device_at(linked, "0A1B01").actual_temperature == pytest.approx(21.0)


def test_several_polls_in_a_row_each_read_the_cube(cube: FakeCube) -> None:
    linked = connect(cube)
    for _ in range(3):
        linked.update()
        assert device_at(linked, "0A1B01").valve_position == 30
        assert device_at(linked, "0A1B01").target_temperature == 21.5


def test_a_change_between_two_polls_arrives(cube: FakeCube) -> None:
    linked = connect(cube)
    cube.set_valve("0A1B01", 75)
    cube.set_setpoint("0A1B01", 22.0)
    cube.set_battery("0A1B01", True)
    linked.update()
    living = device_at(linked, "0A1B01")
    assert (living.valve_position, living.target_temperature) == (75, 22.0)
    assert living.battery == MAX_DEVICE_BATTERY_LOW


def test_a_radio_command_is_sent_and_answered(cube: FakeCube) -> None:
    linked = connect(cube)
    assert linked.set_mode(device_at(linked, "0A1B01"), MODE_AUTO) is True
    # Set-temperature command: flag 00 (single device), RF address, room 01, target 00 (auto).
    assert cube.radio_messages == ["000040000000" + "0A1B01" + "01" + "00"]


def test_a_setpoint_command_addresses_the_device_and_keeps_manual_mode(cube: FakeCube) -> None:
    linked = connect(cube)
    assert linked.set_temperature_mode(device_at(linked, "0A1B01"), 21.5, MODE_MANUAL) is True
    # 21.5 * 2 = 43, plus MANUAL (1 << 6 = 64) = 107 = 0x6B.
    assert cube.radio_messages[-1] == "000040000000" + "0A1B01" + "01" + f"{int(21.5 * 2) + 64:02X}"
    assert cube.radio_messages[-1][-2:] == "6B"


@pytest.mark.parametrize(
    ("temperature", "value"), [(5.0, "4A"), (17.0, "62"), (21.5, "6B"), (30.0, "7C")]
)
def test_the_manual_mode_bit_is_64_plus_twice_the_temperature(
    cube: FakeCube, temperature: float, value: str
) -> None:
    linked = connect(cube)
    assert linked.set_temperature_mode(device_at(linked, "0A1B01"), temperature, MODE_MANUAL)
    assert cube.radio_messages[-1][-2:] == value
    # The Cube reads the same mode and setpoint back from the value.
    reread = device_at(connect(cube), "0A1B01")
    assert (reread.mode, reread.target_temperature) == (MODE_MANUAL, temperature)


def send_radio(fake: FakeCube, message: str) -> None:
    """Send one radio telegram (hex) the way the integration does (``s:``) and wait for the answer."""
    payload = base64.b64encode(bytes.fromhex(message)).decode("ascii")
    with socket.create_connection(("127.0.0.1", fake.port), timeout=5) as sock:
        sock.sendall(f"s:{payload}\r\n".encode("ascii"))
        answer = b""
        while b"S:" not in answer:
            chunk = sock.recv(4096)
            if not chunk:
                break
            answer += chunk


def test_a_single_device_command_leaves_the_other_thermostats_of_its_room_alone(
    cube: FakeCube,
) -> None:
    """Flag 00 addresses one device: the wall thermostat in the same room keeps its setpoint."""
    linked = connect(cube)
    assert linked.set_temperature_mode(device_at(linked, "0A1B01"), 17.0, MODE_MANUAL) is True

    after = connect(cube)
    assert device_at(after, "0A1B01").target_temperature == 17.0
    wall = device_at(after, "0A1B04")
    assert (wall.mode, wall.target_temperature) == (MODE_AUTO, 19.0)


def test_a_room_group_command_reaches_every_thermostat_of_that_room(cube: FakeCube) -> None:
    """Flag 04 is a group command: the living room thermostat and the wall thermostat both change.

    The bedroom thermostat (another room ID) must not change. The bedroom setpoint is 17.0 and the
    group value is 17.5, so an unchanged bedroom shows that the room ID was respected.
    """
    # 00 04 40 00 00 00 | address of the living room thermostat | room 01 | 17.5 * 2 + 64 = 99 = 0x63
    send_radio(cube, "000440000000" + "0A1B01" + "01" + f"{int(17.5 * 2) + 64:02X}")

    after = connect(cube)
    living = device_at(after, "0A1B01")
    wall = device_at(after, "0A1B04")
    bedroom = device_at(after, "0A1B03")
    assert (living.mode, living.target_temperature) == (MODE_MANUAL, 17.5)
    assert (wall.mode, wall.target_temperature) == (MODE_MANUAL, 17.5)
    assert (bedroom.mode, bedroom.target_temperature) == (MODE_AUTO, 17.0)


def test_a_link_status_loss_of_three_devices_in_one_poll_starts_one_event(cube: FakeCube) -> None:
    """End to end: three devices lose ``initialized`` in one poll; the event starts once and ends on recovery."""
    flagged = ("0A1B01", "0A1B03", "0A1B04")
    watch = LinkLossWatch()
    linked = connect(cube)
    assert watch.update(linked.initialized, linked.raw_flags).active is False

    for rf_address in flagged:
        cube.set_flags(rf_address, initialized=False)
    linked.update()
    started = watch.update(linked.initialized, linked.raw_flags)
    assert (started.started, started.active, started.devices) == (True, True, frozenset(flagged))

    linked.update()
    again = watch.update(linked.initialized, linked.raw_flags)
    assert (again.started, again.active) == (False, True)

    for rf_address in flagged:
        cube.set_flags(rf_address, initialized=True)
    linked.update()
    recovered = watch.update(linked.initialized, linked.raw_flags)
    assert (recovered.started, recovered.active) == (False, False)


def test_the_programme_of_a_thermostat_is_read_from_the_c_line() -> None:
    with FakeCube() as fake:
        fake.add_room(1, "Living room")
        fake.add_device(
            "0A1B01",
            "Thermostat",
            schedule={"monday": [("06:30", 17.5), ("24:00", 20.5)]},
        )
        linked = connect(fake)
    programme = device_at(linked, "0A1B01").schedule
    assert programme["monday"] == [
        {"until": "06:30", "temp": 17.5},
        {"until": "24:00", "temp": 20.5},
    ]
    assert programme["sunday"] == [{"until": "24:00", "temp": 20.0}]


def test_the_fake_releases_its_port_and_thread_on_exit() -> None:
    with FakeCube() as fake:
        port = fake.port
        assert port > 0
    assert not any(thread.name == "fake-cube" for thread in threading.enumerate())
    with pytest.raises(OSError):
        socket.create_connection(("127.0.0.1", port), timeout=1)


# --- round trip of the weekly programme (encoder in schedule.py, parser in schedule.py) -------------

PERIOD_CASES: list[Any] = [
    pytest.param([{"until": "24:00", "temperature": 21.0}], id="one-section"),
    pytest.param(
        [
            {"until": "06:30", "temperature": 17.5},
            {"until": "08:00", "temperature": 21.5},
            {"until": "11:45", "temperature": 18.0},
            {"until": "17:00", "temperature": 20.5},
            {"until": "21:55", "temperature": 22.0},
            {"until": "23:00", "temperature": 19.0},
            {"until": "24:00", "temperature": 16.5},
        ],
        id="seven-sections",
    ),
    pytest.param(
        [{"until": "06:30", "temperature": 17.5}, {"until": "24:00", "temperature": 20.5}],
        id="half-degrees",
    ),
    pytest.param([{"until": "24:00", "temperature": 4.5}], id="off-limit"),
]
DAYS = ["monday", "saturday", "sunday"]
HEADER_BYTES = 11  # command bytes, RF address, room and day, before the setpoints


@pytest.mark.parametrize("day", DAYS)
@pytest.mark.parametrize("periods", PERIOD_CASES)
def test_a_day_survives_the_round_trip(periods: list[dict[str, Any]], day: str) -> None:
    slots = schedule.validate_periods(periods)
    raw = bytes.fromhex(schedule.encode_set_programme("0A1B01", 1, day, slots))
    assert len(raw) == HEADER_BYTES + 14  # always seven setpoints, however many are used
    assert raw[6:9] == bytes.fromhex("0A1B01")
    assert raw[9] == 1
    assert raw[10] == schedule.CUBE_DAY_ORDER.index(day)

    # The setpoints go into the day's block of the weekly programme, which the parser reads back.
    block = raw[HEADER_BYTES:].ljust(26, b"\x00")
    week = bytes(26 * schedule.CUBE_DAY_ORDER.index(day)) + block
    decoded = schedule.parse_week_program(week)[day]
    assert decoded == [{"until": s["until"], "temp": s["temp"]} for s in slots]


@pytest.mark.parametrize(
    "periods",
    [
        pytest.param([], id="no-periods"),
        pytest.param([{"until": "06:30", "temperature": 17.5}], id="does-not-end-at-midnight"),
        pytest.param([{"until": "24:00", "temperature": 17.25}], id="quarter-degree"),
    ],
)
def test_invalid_days_are_refused(periods: list[dict[str, Any]]) -> None:
    with pytest.raises(schedule.ScheduleError):
        schedule.validate_periods(periods)


def test_zero_radiator_actual_temperature_is_not_a_fake_reading() -> None:
    entry = bytearray(12)
    entry[9] = 0
    entry[10] = 0
    assert cube_module._thermostat_actual_temperature(bytes(entry), 1) is None


def test_radiator_actual_temperature_reads_only_the_9_bit_value() -> None:
    entry = bytearray(12)
    entry[9] = 0x01
    entry[10] = 0x32
    assert cube_module._thermostat_actual_temperature(bytes(entry), 1) == pytest.approx(30.6)
