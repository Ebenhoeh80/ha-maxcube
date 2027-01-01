"""Tests for the detection of a Cube event in which several devices lose their link status together."""

from __future__ import annotations

from maxcube_local.linkstatus import LinkLossWatch

A, B, C, D = "0A1B01", "0A1B02", "0A1B03", "0A1B04"


def flags(
    initialized: dict[str, bool], raw: str = "1000"
) -> tuple[dict[str, bool], dict[str, str]]:
    return initialized, dict.fromkeys(initialized, raw)


def test_the_first_poll_starts_no_event_when_all_devices_are_fine() -> None:
    watch = LinkLossWatch()
    state = watch.update(*flags({A: True, B: True, C: True}, raw="1201"))
    assert (state.started, state.active, state.devices) == (False, False, frozenset())


def test_two_devices_losing_the_bit_are_not_a_cube_event() -> None:
    watch = LinkLossWatch()
    watch.update(*flags({A: True, B: True, C: True, D: True}, raw="1201"))
    state = watch.update(*flags({A: False, B: False, C: True, D: True}, raw="1000"))
    assert (state.started, state.active) == (False, False)


def test_three_devices_losing_the_bit_in_one_poll_start_one_event() -> None:
    watch = LinkLossWatch()
    watch.update(*flags({A: True, B: True, C: True, D: True}, raw="1201"))
    state = watch.update(*flags({A: False, B: False, C: False, D: True}, raw="1000"))
    assert (state.started, state.active) == (True, True)
    assert state.devices == frozenset({A, B, C})


def test_the_event_is_announced_only_once_while_it_lasts() -> None:
    watch = LinkLossWatch()
    watch.update(*flags({A: True, B: True, C: True}, raw="1201"))
    watch.update(*flags({A: False, B: False, C: False}, raw="1000"))
    again = watch.update(*flags({A: False, B: False, C: False}, raw="1000"))
    assert (again.started, again.active) == (False, True)


def test_devices_that_lost_the_bit_in_separate_polls_are_not_a_cube_event() -> None:
    watch = LinkLossWatch()
    watch.update(*flags({A: True, B: True, C: True}, raw="1201"))
    first = watch.update(*flags({A: False, B: True, C: True}, raw="1000"))
    second = watch.update(*flags({A: False, B: False, C: True}, raw="1000"))
    assert (first.started, second.started) == (False, False)


def test_all_devices_reading_0000_start_an_event_even_without_a_previous_poll() -> None:
    watch = LinkLossWatch()
    state = watch.update(*flags({A: False, B: False, C: False}, raw="0000"))
    assert (state.started, state.active) == (True, True)
    assert state.devices == frozenset({A, B, C})


def test_a_few_devices_at_0000_among_healthy_ones_are_not_an_event() -> None:
    watch = LinkLossWatch()
    state = watch.update(
        {A: False, B: False, C: True, D: True},
        {A: "0000", B: "0000", C: "1201", D: "1201"},
    )
    assert (state.started, state.active) == (False, False)


def test_the_event_ends_when_all_its_devices_report_initialized_again() -> None:
    watch = LinkLossWatch()
    watch.update(*flags({A: True, B: True, C: True}, raw="1201"))
    watch.update(*flags({A: False, B: False, C: False}, raw="1000"))
    partly = watch.update(*flags({A: True, B: False, C: False}, raw="1201"))
    assert (partly.active, partly.devices) == (True, frozenset({B, C}))
    done = watch.update(*flags({A: True, B: True, C: True}, raw="1201"))
    assert (done.started, done.active, done.devices) == (False, False, frozenset())


def test_a_new_event_after_recovery_is_announced_again() -> None:
    watch = LinkLossWatch()
    watch.update(*flags({A: True, B: True, C: True}, raw="1201"))
    watch.update(*flags({A: False, B: False, C: False}, raw="1000"))
    watch.update(*flags({A: True, B: True, C: True}, raw="1201"))
    again = watch.update(*flags({A: False, B: False, C: False}, raw="1000"))
    assert again.started is True


def test_a_device_without_flag_bytes_is_not_counted() -> None:
    """A device whose entry carries no flags (window contact, short telegram) is not counted as lost.

    With three devices in the first poll and two of them lost in the second (the third sends no flags),
    the two alone are below the threshold: no event.
    """
    watch = LinkLossWatch()
    watch.update({A: True, B: True, C: True}, {A: "1201", B: "1201", C: "1201"})
    state = watch.update({A: False, B: False}, {A: "1000", B: "1000"})
    assert state.started is False
    assert state.devices == frozenset()
