"""IEC 60255-151 inverse-time overcurrent relay model and grading checks.

Trip times follow the standard inverse-time equation

    t = TMS · k / ((I / I_s)^alpha - 1)

with the (k, alpha) pairs of IEC 60255-151 table 1. Definite-time elements
(ANSI 50/50N) trip at a fixed delay once the current exceeds pickup.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Literal

CurveName = Literal["SI", "VI", "EI", "LTI", "DT"]

#: (k, alpha) constants, IEC 60255-151 table 1.
CURVE_CONSTANTS: dict[str, tuple[float, float]] = {
    "SI": (0.14, 0.02),  # standard inverse
    "VI": (13.5, 1.0),  # very inverse
    "EI": (80.0, 2.0),  # extremely inverse
    "LTI": (120.0, 1.0),  # long-time inverse
}

CURVE_LABELS: dict[str, str] = {
    "SI": "SI · standard inverse",
    "VI": "VI · very inverse",
    "EI": "EI · extremely inverse",
    "LTI": "LTI · long-time inverse",
    "DT": "ANSI 50 · definite time",
}

GRADING_MARGIN_S = 0.30

#: IEEE C57.109 category II damage curve, t = K / (M^2 - 1) with K = 1250.
DAMAGE_CURVE_K = 1250.0


@dataclass(frozen=True)
class IDMTElement:
    """One inverse-time overcurrent element (ANSI 51 or 51N)."""

    name: str
    curve: CurveName
    psm: float
    tms: float
    ct_primary_a: float
    ct_secondary_a: float = 5.0
    definite_time_s: float = 0.5

    @property
    def pickup_current_a(self) -> float:
        """Primary pickup current I_s = CT ratio · plug setting multiplier."""
        return self.ct_primary_a * self.psm

    @property
    def ct_ratio(self) -> float:
        return self.ct_primary_a / self.ct_secondary_a

    def secondary_current_a(self, primary_current_a: float) -> float:
        return primary_current_a / self.ct_ratio

    def is_pickup(self, primary_current_a: float) -> bool:
        return primary_current_a > self.pickup_current_a

    def operate_time_s(self, primary_current_a: float, min_time_s: float = 0.0) -> float:
        """Trip time in seconds, ``inf`` when the element does not pick up."""
        ratio = primary_current_a / self.pickup_current_a
        if ratio <= 1.0:
            return math.inf
        if self.curve == "DT":
            return max(self.definite_time_s, min_time_s)
        k, alpha = CURVE_CONSTANTS[self.curve]
        return max(self.tms * k / (ratio**alpha - 1.0), min_time_s)


@dataclass(frozen=True)
class InstantaneousElement:
    """ANSI 50 high-set element: fixed delay above a current threshold."""

    name: str
    pickup_current_a: float
    delay_s: float = 0.05

    def operate_time_s(self, primary_current_a: float) -> float:
        if primary_current_a < self.pickup_current_a:
            return math.inf
        return self.delay_s


@dataclass(frozen=True)
class Relay:
    """A numerical feeder/incomer relay with an IDMT element and CT data."""

    name: str
    location: str
    element: IDMTElement
    instantaneous: InstantaneousElement | None = None
    ct_alf: float = 20.0
    breaker_time_s: float = 0.060

    def clearing_time_s(self, primary_current_a: float, min_time_s: float = 0.0) -> float:
        """Relay operate time plus breaker opening time, ``inf`` when no trip."""
        t_relay = self.element.operate_time_s(primary_current_a, min_time_s)
        if self.instantaneous is not None:
            t_inst = self.instantaneous.operate_time_s(primary_current_a)
            t_relay = min(t_relay, t_inst)
        return t_relay + self.breaker_time_s if math.isfinite(t_relay) else math.inf

    def operate_time_s(self, primary_current_a: float, min_time_s: float = 0.0) -> float:
        t_relay = self.element.operate_time_s(primary_current_a, min_time_s)
        if self.instantaneous is not None:
            t_inst = self.instantaneous.operate_time_s(primary_current_a)
            t_relay = min(t_relay, t_inst)
        return t_relay


@dataclass(frozen=True)
class CTSaturationCheck:
    """Steady-state CT dimensioning per IEC 61869-2."""

    ct_primary_a: float
    ct_alf: float
    fault_current_a: float

    @property
    def symmetry_factor(self) -> float:
        return self.fault_current_a / self.ct_primary_a

    @property
    def saturated(self) -> bool:
        return self.symmetry_factor > self.ct_alf

    @property
    def verdict(self) -> str:
        if self.saturated:
            return "CT saturates · raise class or ratio"
        if self.symmetry_factor > 0.8 * self.ct_alf:
            return "marginal · less than 20 % headroom"
        return "ok · ALF covers the fault current"


def grading_margin_s(upstream_time_s: float, downstream_time_s: float) -> float:
    """Selectivity margin Δt = t_upstream − t_downstream (positive = selective)."""
    return upstream_time_s - downstream_time_s


def is_selective(upstream_time_s: float, downstream_time_s: float) -> bool:
    margin = grading_margin_s(upstream_time_s, downstream_time_s)
    return math.isfinite(margin) and margin >= GRADING_MARGIN_S


def transformer_damage_time_s(
    current_a: float, rated_current_a: float, k: float = DAMAGE_CURVE_K
) -> float:
    """IEEE C57.109 category II thermal damage time for a transformer."""
    multiple = current_a / rated_current_a
    if multiple <= 1.0:
        return math.inf
    return k / (multiple**2 - 1.0)


def inrush_point(motor_rated_a: float, multiple: float = 6.5) -> tuple[float, float]:
    """Motor starting current and a typical 1 s locked-rotor duration."""
    return motor_rated_a * multiple, 1.0


def trip_sequence(
    relay: Relay, primary_current_a: float, inception_s: float = 0.0
) -> dict[str, float]:
    """Timeline of the protective trip: pickup, trip coil, breaker open."""
    operate = relay.operate_time_s(primary_current_a)
    if not math.isfinite(operate):
        return {
            "pickup": math.inf,
            "trip_coil": math.inf,
            "breaker_open": math.inf,
            "duration": math.inf,
        }
    trip_coil = inception_s + operate
    breaker_open = trip_coil + relay.breaker_time_s
    return {
        "pickup": inception_s + min(operate, 0.020),
        "trip_coil": trip_coil,
        "breaker_open": breaker_open,
        "duration": breaker_open - inception_s,
    }


def build_feeder_relay(
    ct_primary_a: float = 400.0,
    psm: float = 0.75,
    tms: float = 0.30,
    curve: CurveName = "VI",
    ct_alf: float = 40.0,
    with_50: bool = False,
) -> Relay:
    """Downstream relay on the 400 V industrial feeder.

    The defaults sit above the 200 A motor load (Is = 300 A) and use a very
    inverse curve so the 1 s motor start is ridden through while a feeder
    fault is still cleared well inside the incomer's operating time.
    """
    return Relay(
        name="R2 · feeder 51",
        location="400 V industrial feeder",
        element=IDMTElement(
            name="51",
            curve=curve,
            psm=psm,
            tms=tms,
            ct_primary_a=ct_primary_a,
        ),
        instantaneous=(
            InstantaneousElement(
                name="50", pickup_current_a=ct_primary_a * psm * 6.0, delay_s=0.05
            )
            if with_50
            else None
        ),
        ct_alf=ct_alf,
    )


def build_incomer_relay(
    ct_primary_a: float = 100.0,
    psm: float = 0.5,
    tms: float = 0.15,
    curve: CurveName = "SI",
    ct_alf: float = 40.0,
    with_50: bool = False,
) -> Relay:
    """Upstream relay on the 22 kV incomer."""
    return Relay(
        name="R1 · incomer 51",
        location="22 kV incomer",
        element=IDMTElement(
            name="51",
            curve=curve,
            psm=psm,
            tms=tms,
            ct_primary_a=ct_primary_a,
        ),
        instantaneous=(
            InstantaneousElement(
                name="50", pickup_current_a=ct_primary_a * psm * 6.0, delay_s=0.05
            )
            if with_50
            else None
        ),
        ct_alf=ct_alf,
    )
