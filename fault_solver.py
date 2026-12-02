"""IEC 60909 short-circuit engine for a 22 kV / 400 V industrial substation.

The network is the one drawn in the single-line diagram: a 22 kV grid infeed,
a 3 km 22 kV XLPE cable run to the incomer bus, a Dyn11 distribution
transformer and a short 400 V XLPE feeder to the industrial bus.

Fault currents are calculated with the equivalent voltage source at the fault
location (IEC 60909-0:2016, clause 4.2.1), voltage factor ``c`` taken from
table 1, and the peak current from method B, ``i_p = kappa * sqrt(2) * I"k``
with ``kappa = 1.02 + 0.98 * exp(-3 R/X)``.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Literal

FREQ_HZ = 50.0

#: IEC 60909 table 1 voltage factors, cmax for the +10 % tolerance band.
C_MAX_HV = 1.10
C_MAX_LV = 1.10

FaultType = Literal["3ph", "2ph", "1ph"]
FaultLocation = Literal["bus1", "transformer_lv", "feeder_end"]

FAULT_LABELS: dict[FaultType, str] = {
    "3ph": "3-phase (ANSI 50/51)",
    "2ph": "Line-to-line (ANSI 50/51)",
    "1ph": "Line-to-ground (ANSI 50N/51N)",
}

LOCATION_LABELS: dict[FaultLocation, str] = {
    "bus1": "Bus 1 · 22 kV incomer",
    "transformer_lv": "Transformer LV · 400 V terminals",
    "feeder_end": "Feeder end · industrial bus",
}


@dataclass(frozen=True)
class GridSource:
    """External grid described by its short-circuit power at the connection point."""

    name: str
    nominal_kv: float
    short_circuit_mva: float
    r_over_x: float = 0.1

    def impedance(self, voltage_factor: float = C_MAX_HV) -> complex:
        z_abs = voltage_factor * self.nominal_kv**2 / self.short_circuit_mva
        x = z_abs / math.sqrt(1.0 + self.r_over_x**2)
        return complex(self.r_over_x * x, x)


@dataclass(frozen=True)
class Transformer:
    """Two-winding distribution transformer, impedance referred to the LV side."""

    name: str
    rated_mva: float
    hv_kv: float
    lv_kv: float
    uk_percent: float
    pk_kw: float
    vector_group: str = "Dyn11"

    def impedance_lv(self) -> complex:
        z_abs = self.uk_percent / 100.0 * self.lv_kv**2 / self.rated_mva
        r = self.pk_kw / 1000.0 * self.lv_kv**2 / self.rated_mva**2
        x = math.sqrt(max(z_abs**2 - r**2, 0.0))
        return complex(r, x)

    @property
    def rated_current_lv(self) -> float:
        return self.rated_mva * 1e6 / (math.sqrt(3.0) * self.lv_kv * 1e3)

    @property
    def rated_current_hv(self) -> float:
        return self.rated_mva * 1e6 / (math.sqrt(3.0) * self.hv_kv * 1e3)


@dataclass(frozen=True)
class Cable:
    """Three-core or single-core cable run, positive-sequence impedance per km."""

    name: str
    length_km: float
    r_ohm_per_km: float
    x_ohm_per_km: float
    zero_seq_factor: float = 3.5

    def impedance(self) -> complex:
        return complex(self.r_ohm_per_km, self.x_ohm_per_km) * self.length_km

    def zero_sequence_impedance(self) -> complex:
        return self.impedance() * self.zero_seq_factor


@dataclass(frozen=True)
class Network:
    """Radial network: grid -> 22 kV cable -> Dyn11 transformer -> 400 V cable."""

    source: GridSource
    hv_cable: Cable
    transformer: Transformer
    lv_cable: Cable
    neutral_earthing_ohm: float = 0.05

    @property
    def turns_ratio(self) -> float:
        return self.transformer.hv_kv / self.transformer.lv_kv


@dataclass(frozen=True)
class FaultResult:
    """Fault quantities at one busbar for one fault type."""

    location: FaultLocation
    fault_type: FaultType
    fault_resistance_ohm: float
    bus_voltage_kv: float
    z1_ohm: complex
    z0_ohm: complex
    current_ka: float
    peak_ka: float
    kappa: float
    r_over_x: float
    short_circuit_mva: float

    @property
    def label(self) -> str:
        return FAULT_LABELS[self.fault_type]


def _bus_positive_sequence(
    network: Network, location: FaultLocation
) -> tuple[complex, complex, float]:
    """Return (Z1, Z0, bus voltage in kV) at the selected fault location."""
    source_z = network.source.impedance(C_MAX_HV)
    hv_cable_z = network.hv_cable.impedance()
    hv_z = source_z + hv_cable_z
    hv_z0 = source_z + network.hv_cable.zero_sequence_impedance()

    if location == "bus1":
        return hv_z, hv_z0, network.source.nominal_kv

    ratio = network.turns_ratio
    transformer_z = network.transformer.impedance_lv()
    lv_cable_z = network.lv_cable.impedance()

    # The 22 kV side impedance referred to the 400 V side.
    referred_hv = hv_z / ratio**2
    referred_hv0 = hv_z0 / ratio**2

    if location == "transformer_lv":
        z1 = referred_hv + transformer_z
        # Dyn11: the delta winding blocks zero sequence from the 22 kV side, so
        # the LV earth fault is fed through the transformer zero-sequence
        # impedance (equal to Z1 for a two-winding unit) and the neutral earth.
        z0 = transformer_z + 3.0 * network.neutral_earthing_ohm
        return z1, z0, network.transformer.lv_kv

    z1 = referred_hv + transformer_z + lv_cable_z
    z0 = (
        transformer_z
        + 3.0 * network.neutral_earthing_ohm
        + network.lv_cable.zero_sequence_impedance()
    )
    _ = referred_hv0  # kept for symmetry with the HV branch above
    return z1, z0, network.transformer.lv_kv


@dataclass(frozen=True)
class FaultModel:
    """How one fault type combines the sequence impedances.

    ``I″k = scale · c · Un / |Z1 + Z2 + zero·Z0 + resistance·R_F|`` reproduces
    IEC 60909-0 clause 4.2.1: the three-phase fault uses Z1 alone with a 1/√3
    factor, the line-to-line fault uses Z1 + Z2 and the earth fault uses all
    three sequence impedances with 3·R_F.
    """

    scale: float
    negative_sequence: float
    zero_sequence: float
    resistance: float


FAULT_MODELS: dict[FaultType, FaultModel] = {
    "3ph": FaultModel(
        scale=1.0 / math.sqrt(3.0),
        negative_sequence=0.0,
        zero_sequence=0.0,
        resistance=1.0,
    ),
    "2ph": FaultModel(
        scale=1.0, negative_sequence=1.0, zero_sequence=0.0, resistance=1.0
    ),
    "1ph": FaultModel(
        scale=math.sqrt(3.0), negative_sequence=1.0, zero_sequence=1.0, resistance=3.0
    ),
}


def calculate_fault(
    network: Network,
    location: FaultLocation = "feeder_end",
    fault_type: FaultType = "3ph",
    fault_resistance_ohm: float = 0.0,
) -> FaultResult:
    """Calculate the fault current at ``location`` for the given fault type.

    ``fault_resistance_ohm`` is the arc/earth resistance at the fault point:
    it is added once for a three-phase fault, once between phases for a
    line-to-line fault and three times (3 * R_F) for a line-to-ground fault,
    as required by IEC 60909-0 clause 4.2.1.
    """
    if fault_resistance_ohm < 0.0:
        raise ValueError("fault resistance must not be negative")
    model = FAULT_MODELS.get(fault_type)
    if model is None:
        raise ValueError(f"unsupported fault type: {fault_type}")

    z1, z0, bus_kv = _bus_positive_sequence(network, location)
    z2 = z1
    rf = complex(fault_resistance_ohm, 0.0)

    z_total = (
        z1
        + model.negative_sequence * z2
        + model.zero_sequence * z0
        + model.resistance * rf
    )
    current_a = model.scale * C_MAX_LV * bus_kv * 1e3 / abs(z_total)

    current_ka = current_a / 1e3
    r_over_x = z_total.real / abs(z_total.imag) if z_total.imag else math.inf
    kappa = 1.02 + 0.98 * math.exp(-3.0 * r_over_x) if math.isfinite(r_over_x) else 1.02
    peak_ka = kappa * math.sqrt(2.0) * current_ka
    sc_mva = math.sqrt(3.0) * bus_kv * current_ka

    return FaultResult(
        location=location,
        fault_type=fault_type,
        fault_resistance_ohm=fault_resistance_ohm,
        bus_voltage_kv=bus_kv,
        z1_ohm=z1,
        z0_ohm=z0,
        current_ka=current_ka,
        peak_ka=peak_ka,
        kappa=kappa,
        r_over_x=r_over_x,
        short_circuit_mva=sc_mva,
    )


def fault_sweep(network: Network, fault_type: FaultType, rf: float) -> list[FaultResult]:
    """Fault current at every busbar, for the busbar summary table."""
    return [
        calculate_fault(network, location, fault_type, rf)
        for location in ("bus1", "transformer_lv", "feeder_end")
    ]


def current_at_voltage(current_ka: float, from_kv: float, to_kv: float) -> float:
    """Refer a current through an ideal transformer (kV ratio)."""
    return current_ka * from_kv / to_kv


def build_default_network() -> Network:
    """The reference network used by the workstation and the documentation."""
    return Network(
        source=GridSource(
            name="Utility infeed 22 kV",
            nominal_kv=22.0,
            short_circuit_mva=500.0,
            r_over_x=0.1,
        ),
        hv_cable=Cable(
            name="22 kV XLPE 3x1x240 mm² Al",
            length_km=3.0,
            r_ohm_per_km=0.161,
            x_ohm_per_km=0.100,
            zero_seq_factor=3.5,
        ),
        transformer=Transformer(
            name="T1 22/0.4 kV Dyn11",
            rated_mva=1.6,
            hv_kv=22.0,
            lv_kv=0.4,
            uk_percent=6.0,
            pk_kw=16.0,
            vector_group="Dyn11",
        ),
        lv_cable=Cable(
            name="400 V XLPE 4x240 mm² Cu",
            length_km=0.15,
            r_ohm_per_km=0.0754,
            x_ohm_per_km=0.080,
            zero_seq_factor=3.5,
        ),
        neutral_earthing_ohm=0.05,
    )
