"""Fault-current oscillography: asymmetrical current with decaying DC offset.

For a fault on a mostly inductive network the current after inception is

    i(t) = sqrt(2)·I″k·[ sin(ωt + ψ − φ) − e^(−t/τ)·sin(ψ − φ) ]

with φ = atan(X/R), τ = (X/R)/ω and ψ the voltage angle at inception. The
exponential term is the DC component the breaker must interrupt, and it is
what the peak current i_p in IEC 60909 describes.
"""

from __future__ import annotations

import math

import numpy as np

FREQ_HZ = 50.0


def phase_angle_rad(r_over_x: float) -> float:
    """Impedance angle φ = atan(X/R)."""
    if r_over_x <= 0.0:
        return math.pi / 2.0
    return math.atan(1.0 / r_over_x)


def time_constant_s(r_over_x: float) -> float:
    """DC time constant τ = (X/R)/ω."""
    if r_over_x <= 0.0:
        return math.inf
    return (1.0 / r_over_x) / (2.0 * math.pi * FREQ_HZ)


def fault_waveform(
    current_ka: float,
    r_over_x: float,
    duration_s: float = 0.20,
    closing_angle_rad: float = 0.0,
    samples_per_cycle: int = 200,
) -> tuple[np.ndarray, np.ndarray]:
    """Return (time, instantaneous current in kA) for the fault interval."""
    if current_ka <= 0.0:
        raise ValueError("fault current must be positive")
    if duration_s <= 0.0:
        raise ValueError("duration must be positive")

    omega = 2.0 * math.pi * FREQ_HZ
    phi = phase_angle_rad(r_over_x)
    tau = time_constant_s(r_over_x)
    samples = max(math.ceil(duration_s * FREQ_HZ * samples_per_cycle), 2)
    t = np.linspace(0.0, duration_s, samples)

    steady = np.sin(omega * t + closing_angle_rad - phi)
    if math.isfinite(tau):
        dc = np.exp(-t / tau) * math.sin(closing_angle_rad - phi)
    else:
        dc = np.zeros_like(t)
    i = math.sqrt(2.0) * current_ka * (steady - dc)
    return t, i


def dc_envelope_ka(current_ka: float, r_over_x: float, t: np.ndarray) -> np.ndarray:
    """Upper envelope of the DC component, for the plot's decay curve."""
    tau = time_constant_s(r_over_x)
    phi = phase_angle_rad(r_over_x)
    amplitude = math.sqrt(2.0) * current_ka * math.sin(phi)
    if not math.isfinite(tau):
        return np.zeros_like(t)
    return amplitude * np.exp(-t / tau)
