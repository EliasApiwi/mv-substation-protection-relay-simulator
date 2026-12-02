"""Checks on the IEC 60909 fault engine and the IEC 60255 relay model."""

from __future__ import annotations

import math

import pytest

from fault_solver import (
    GridSource,
    build_default_network,
    calculate_fault,
    current_at_voltage,
)
from oscillography import fault_waveform, time_constant_s
from protection_relay import (
    CURVE_CONSTANTS,
    DAMAGE_CURVE_K,
    GRADING_MARGIN_S,
    CTSaturationCheck,
    IDMTElement,
    build_feeder_relay,
    build_incomer_relay,
    grading_margin_s,
    is_selective,
    transformer_damage_time_s,
    trip_sequence,
)

NET = build_default_network()


# ---------------------------------------------------------------- IEC 60255 ---


@pytest.mark.parametrize(
    ("curve", "multiple", "expected_s"),
    [
        ("SI", 10.0, 2.97),  # IEC 60255-151 published values, TMS = 1
        ("SI", 2.0, 10.03),
        ("VI", 10.0, 1.50),
        ("EI", 10.0, 0.808),
        ("LTI", 10.0, 13.33),
    ],
)
def test_curve_matches_published_trip_times(curve, multiple, expected_s):
    element = IDMTElement(
        name="51", curve=curve, psm=0.5, tms=1.0, ct_primary_a=400.0
    )
    trip = element.operate_time_s(element.pickup_current_a * multiple)
    assert trip == pytest.approx(expected_s, rel=0.01)


def test_curve_constants_are_the_standard_pairs():
    assert CURVE_CONSTANTS["SI"] == (0.14, 0.02)
    assert CURVE_CONSTANTS["VI"] == (13.5, 1.0)
    assert CURVE_CONSTANTS["EI"] == (80.0, 2.0)
    assert CURVE_CONSTANTS["LTI"] == (120.0, 1.0)


def test_below_pickup_never_trips():
    element = IDMTElement(name="51", curve="SI", psm=0.5, tms=0.1, ct_primary_a=400.0)
    assert element.operate_time_s(element.pickup_current_a * 0.99) == math.inf
    assert math.isfinite(element.operate_time_s(element.pickup_current_a * 1.01))


def test_tms_scales_the_trip_time_linearly():
    slow = IDMTElement(name="51", curve="VI", psm=0.5, tms=0.20, ct_primary_a=400.0)
    fast = IDMTElement(name="51", curve="VI", psm=0.5, tms=0.10, ct_primary_a=400.0)
    current = 4000.0
    assert slow.operate_time_s(current) == pytest.approx(
        2.0 * fast.operate_time_s(current), rel=1e-9
    )


def test_definite_time_ignores_current_magnitude():
    element = IDMTElement(
        name="50", curve="DT", psm=1.0, tms=1.0, ct_primary_a=400.0, definite_time_s=0.4
    )
    assert element.operate_time_s(1000.0) == pytest.approx(0.4)
    assert element.operate_time_s(20000.0) == pytest.approx(0.4)


def test_pickup_current_combines_ct_ratio_and_plug_setting():
    relay = build_feeder_relay(ct_primary_a=400.0, psm=0.75)
    assert relay.element.pickup_current_a == pytest.approx(300.0)


def test_secondary_current_divides_by_ct_ratio():
    relay = build_feeder_relay(ct_primary_a=400.0)
    assert relay.element.ct_ratio == pytest.approx(80.0)
    assert relay.element.secondary_current_a(8000.0) == pytest.approx(100.0)


# ------------------------------------------------------------- CT and thermal ---


def test_ct_saturation_check_flags_insufficient_alf():
    check = CTSaturationCheck(ct_primary_a=100.0, ct_alf=20.0, fault_current_a=9430.0)
    assert check.symmetry_factor == pytest.approx(94.3)
    assert check.saturated is True


def test_ct_saturation_check_accepts_covered_fault():
    check = CTSaturationCheck(ct_primary_a=400.0, ct_alf=40.0, fault_current_a=11430.0)
    assert check.saturated is False
    assert "ok" in check.verdict


def test_transformer_damage_curve_follows_c57_109():
    # t = K / (M^2 - 1) at twice rated current
    assert transformer_damage_time_s(2000.0, 1000.0) == pytest.approx(
        DAMAGE_CURVE_K / 3.0
    )
    # the curve must fall monotonically with current
    times = [transformer_damage_time_s(m * 1000.0, 1000.0) for m in (2, 4, 8)]
    assert times[0] > times[1] > times[2]


# --------------------------------------------------------------- IEC 60909 ---


def test_lv_bolted_three_phase_fault_matches_hand_calculation():
    # Independent arithmetic straight from the nameplate data.
    z_source = 1.10 * 22.0**2 / 500.0
    x_source = z_source / math.sqrt(1.0 + 0.1**2)
    z_hv = complex(0.1 * x_source, x_source) + complex(0.161, 0.100) * 3.0
    z_t = complex(
        0.016 * 0.4**2 / 1.6**2,
        math.sqrt((0.06 * 0.4**2 / 1.6) ** 2 - (0.016 * 0.4**2 / 1.6**2) ** 2),
    )
    z_lv = z_hv * (0.4 / 22.0) ** 2 + z_t
    expected_ka = 1.10 * 400.0 / (math.sqrt(3.0) * abs(z_lv)) / 1000.0

    result = calculate_fault(NET, "transformer_lv", "3ph", 0.0)
    assert result.current_ka == pytest.approx(expected_ka, rel=0.005)
    assert result.current_ka == pytest.approx(39.22, rel=0.002)


def test_line_to_line_fault_is_root_three_over_two_of_three_phase():
    bolted = calculate_fault(NET, "feeder_end", "3ph", 0.0)
    two_phase = calculate_fault(NET, "feeder_end", "2ph", 0.0)
    assert two_phase.current_ka == pytest.approx(
        bolted.current_ka * math.sqrt(3.0) / 2.0, rel=1e-9
    )


def test_earth_fault_is_lowest_of_the_three_on_the_lv_side():
    three = calculate_fault(NET, "feeder_end", "3ph", 0.0)
    two = calculate_fault(NET, "feeder_end", "2ph", 0.0)
    one = calculate_fault(NET, "feeder_end", "1ph", 0.0)
    assert three.current_ka > two.current_ka > one.current_ka


def test_fault_current_falls_along_the_radial_feeder():
    lv = calculate_fault(NET, "transformer_lv", "3ph", 0.0)
    end = calculate_fault(NET, "feeder_end", "3ph", 0.0)
    assert lv.current_ka > end.current_ka


def test_fault_resistance_reduces_the_current():
    currents = [
        calculate_fault(NET, "feeder_end", "3ph", rf).current_ka
        for rf in (0.0, 0.005, 0.02)
    ]
    assert currents[0] > currents[1] > currents[2]


def test_peak_current_follows_the_kappa_formula():
    result = calculate_fault(NET, "transformer_lv", "3ph", 0.0)
    kappa = 1.02 + 0.98 * math.exp(-3.0 * result.r_over_x)
    assert result.kappa == pytest.approx(kappa, rel=1e-12)
    assert result.peak_ka == pytest.approx(kappa * math.sqrt(2.0) * result.current_ka)


def test_stiffer_grid_raises_the_fault_current():
    stiff = build_default_network()
    stiff = type(stiff)(
        source=GridSource("stiff", 22.0, 1000.0, 0.1),
        hv_cable=stiff.hv_cable,
        transformer=stiff.transformer,
        lv_cable=stiff.lv_cable,
        neutral_earthing_ohm=stiff.neutral_earthing_ohm,
    )
    assert (
        calculate_fault(stiff, "transformer_lv", "3ph", 0.0).current_ka
        > calculate_fault(NET, "transformer_lv", "3ph", 0.0).current_ka
    )


def test_current_referral_through_the_transformer():
    assert current_at_voltage(11430.0, 0.4, 22.0) == pytest.approx(207.82, rel=1e-3)


def test_transformer_rated_currents_follow_the_nameplate():
    assert NET.transformer.rated_current_lv == pytest.approx(2309.4, rel=1e-3)
    assert NET.transformer.rated_current_hv == pytest.approx(42.0, rel=1e-3)


def test_zero_sequence_impedance_only_enters_the_earth_fault():
    # A delta winding blocks zero-sequence current, so a larger neutral earth
    # resistance leaves the three-phase fault untouched but reduces I_k1.
    base = calculate_fault(NET, "feeder_end", "1ph", 0.0)
    unearthed = type(NET)(
        source=NET.source,
        hv_cable=NET.hv_cable,
        transformer=NET.transformer,
        lv_cable=NET.lv_cable,
        neutral_earthing_ohm=0.5,
    )
    assert calculate_fault(unearthed, "feeder_end", "1ph", 0.0).current_ka < base.current_ka
    assert calculate_fault(unearthed, "feeder_end", "3ph", 0.0).current_ka == pytest.approx(
        calculate_fault(NET, "feeder_end", "3ph", 0.0).current_ka
    )


# ------------------------------------------------------------------ grading ---


def _fault_currents_for_grading():
    fault = calculate_fault(NET, "feeder_end", "3ph", 0.0)
    lv_current = fault.current_ka * 1000.0
    hv_current = current_at_voltage(fault.current_ka, 0.4, 22.0) * 1000.0
    return lv_current, hv_current


def test_default_settings_grade_selectively():
    lv_current, hv_current = _fault_currents_for_grading()
    downstream = build_feeder_relay().operate_time_s(lv_current)
    upstream = build_incomer_relay().operate_time_s(hv_current)
    margin = grading_margin_s(upstream, downstream)
    assert margin >= GRADING_MARGIN_S
    assert is_selective(upstream, downstream) is True


def test_default_feeder_relay_rides_through_the_motor_start():
    # 110 kW motor, 200 A rated, 6.5 * In locked rotor for 1 s.
    start_current = 200.0 * 6.5
    assert build_feeder_relay().operate_time_s(start_current) > 1.0


def test_upstream_setting_faster_than_downstream_loses_the_margin():
    lv_current, hv_current = _fault_currents_for_grading()
    downstream = build_feeder_relay(tms=0.10).operate_time_s(lv_current)
    upstream = build_incomer_relay(tms=0.05).operate_time_s(hv_current)
    # Equal TMS would still grade, because the incomer sees a far lower current
    # multiple; only a deliberately faster incomer breaks selectivity.
    assert grading_margin_s(upstream, downstream) < GRADING_MARGIN_S
    assert is_selective(upstream, downstream) is False


def test_selectivity_threshold_is_three_hundred_milliseconds():
    assert is_selective(1.0, 0.7) is True
    assert is_selective(1.0, 0.71) is False
    assert GRADING_MARGIN_S == pytest.approx(0.30)


# ----------------------------------------------------------------- waveform ---


def test_trip_sequence_orders_the_events():
    relay = build_feeder_relay()
    sequence = trip_sequence(relay, 8000.0)
    assert sequence["pickup"] <= sequence["trip_coil"] < sequence["breaker_open"]
    assert sequence["breaker_open"] - sequence["trip_coil"] == pytest.approx(
        relay.breaker_time_s
    )


def test_no_trip_sequence_when_the_relay_does_not_pick_up():
    relay = build_feeder_relay()
    sequence = trip_sequence(relay, relay.element.pickup_current_a * 0.5)
    assert sequence["breaker_open"] == math.inf


def test_waveform_starts_at_zero_and_peaks_above_the_rms_value():
    t, i = fault_waveform(11.43, 0.1, duration_s=0.1)
    assert t[0] == pytest.approx(0.0)
    assert abs(i[0]) < 1e-9
    assert max(abs(i)) > math.sqrt(2.0) * 11.43


def test_dc_time_constant_matches_x_over_r():
    # X/R = 10 at 50 Hz gives tau = 10 / (2*pi*50)
    assert time_constant_s(0.1) == pytest.approx(10.0 / (2.0 * math.pi * 50.0))


def test_waveform_offset_decays_with_time():
    _, i = fault_waveform(10.0, 0.1, duration_s=0.2)
    first_cycle_peak = max(abs(i[:200]))
    last_cycle_peak = max(abs(i[-200:]))
    assert last_cycle_peak < first_cycle_peak
