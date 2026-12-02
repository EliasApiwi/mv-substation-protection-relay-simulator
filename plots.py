"""Figures for the protection workstation: SLD, TCC coordination, oscillography.

All three are drawn on the dark palette of the interface so the PNGs in
``assets/`` and the live plots look the same.
"""

from __future__ import annotations

import math

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import Circle, Rectangle

from fault_solver import LOCATION_LABELS, FaultResult, Network, current_at_voltage
from oscillography import dc_envelope_ka, fault_waveform
from protection_relay import (
    DAMAGE_CURVE_K,
    GRADING_MARGIN_S,
    Relay,
    trip_sequence,
)

BG = "#0b1220"
PANEL = "#0e1626"
GRID = "#22304a"
TEXT = "#c9d6ea"
MUTED = "#7d8ca6"
UPSTREAM = "#f5a524"
DOWNSTREAM = "#22d3ee"
DAMAGE = "#ef4444"
INRUSH = "#a78bfa"
FAULT = "#f8fafc"
OK = "#34d399"

MOTOR_RATED_A = 200.0
MOTOR_START_MULTIPLE = 6.5


def _style(fig: plt.Figure, *axes: plt.Axes) -> None:
    fig.patch.set_facecolor(BG)
    for ax in axes:
        ax.set_facecolor(PANEL)
        ax.tick_params(colors=TEXT, labelsize=9)
        ax.grid(True, which="both", color=GRID, linewidth=0.6, alpha=0.8)
        for spine in ax.spines.values():
            spine.set_color(GRID)
        ax.xaxis.label.set_color(TEXT)
        ax.yaxis.label.set_color(TEXT)
        ax.title.set_color(TEXT)


def sld_figure(network: Network) -> plt.Figure:
    """Single-line diagram of the substation with the protection devices."""
    fig, ax = plt.subplots(figsize=(11, 7.2), dpi=150)
    _style(fig, ax)
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 100)
    ax.axis("off")
    ax.grid(False)

    def busbar(y: float, label: str, kv: str, label_dy: float = 4.2) -> None:
        ax.add_patch(Rectangle((10, y), 82, 1.5, color=TEXT, alpha=0.9))
        ax.text(20, y + label_dy, f"{label}  ·  {kv}", color=TEXT, fontsize=10,
                weight="bold", va="center")

    def label(x: float, y: float, text: str, color: str = MUTED, size: int = 8,
              ha: str = "left") -> None:
        ax.text(x, y, text, color=color, fontsize=size, ha=ha, va="center")

    def breaker(x: float, y: float, tag: str) -> None:
        ax.add_patch(Rectangle((x - 1.3, y - 1.6), 2.6, 3.2, fill=False, ec=TEXT, lw=1.4))
        ax.plot([x - 1.3, x + 1.3], [y + 1.6, y - 1.6], color=TEXT, lw=1.0)
        label(x + 2.2, y, tag, TEXT, 8)

    def ct(x: float, y: float, tag: str) -> None:
        ax.add_patch(Circle((x, y), 1.5, fill=False, ec=DOWNSTREAM, lw=1.4))
        label(x + 2.2, y, tag, DOWNSTREAM, 8)

    def relay_box(x: float, y: float, tag: str, color: str) -> None:
        ax.add_patch(Rectangle((x, y), 24, 4.4, fill=True, fc="#111c2e", ec=color, lw=1.4))
        ax.text(x + 12, y + 2.2, tag, color=color, fontsize=8, ha="center", va="center")

    x_chain = 15.0

    # 22 kV side
    busbar(88, "BUS 1 — incomer", "22 kV")
    ax.add_patch(Rectangle((1.5, 84.5), 7.6, 7, fill=False, ec=UPSTREAM, lw=1.4))
    label(1.9, 89.6, "GRID", UPSTREAM, 8)
    label(1.9, 86.9, "500 MVA", MUTED, 6.5)
    ax.plot([9, 10], [88, 88], color=TEXT, lw=1.6)

    ax.plot([x_chain, x_chain], [88, 84.1], color=TEXT, lw=1.6)
    breaker(x_chain, 82.5, "Q0 · VCB")
    ax.plot([x_chain, x_chain], [80.9, 77.5], color=TEXT, lw=1.6)
    ct(x_chain, 76, "CT1 100/5")
    ax.plot([x_chain, x_chain], [74.5, 67], color=TEXT, lw=1.6)
    relay_box(24, 73.8, "R1 · 50/51/50N/51N", UPSTREAM)
    label(24, 80.0, "22 kV XLPE 3×1×240 mm² Al · 3.0 km", MUTED, 8)

    # Transformer
    ax.add_patch(Circle((x_chain, 64), 3.0, fill=False, ec=TEXT, lw=1.5))
    ax.add_patch(Circle((x_chain, 59), 3.0, fill=False, ec=TEXT, lw=1.5))
    label(24, 64.4, "T1  22/0.4 kV  Dyn11", TEXT, 9)
    label(24, 61.2, f"{network.transformer.rated_mva:.1f} MVA · Uk {network.transformer.uk_percent:.1f} % · "
                     f"Pn {network.transformer.pk_kw:.0f} kW", MUTED, 8)
    ax.plot([x_chain, x_chain], [56, 51.5], color=TEXT, lw=1.6)

    # 400 V side
    busbar(50, "BUS 2 — transformer LV", "400 V")
    ax.plot([x_chain, x_chain], [48.5, 46.5], color=TEXT, lw=1.6)
    ct(x_chain, 45, "CT2 400/5")
    ax.plot([x_chain, x_chain], [43.5, 41.1], color=TEXT, lw=1.6)
    breaker(x_chain, 39.5, "Q1 · ACB")
    relay_box(28, 40.5, "R2 · 50/51/50N/51N", DOWNSTREAM)
    ax.plot([x_chain, x_chain], [37.9, 31.5], color=TEXT, lw=1.6)
    label(18, 34.6, "400 V XLPE 4×240 mm² Cu · 0.15 km", MUTED, 8)

    busbar(30, "BUS 3 — industrial feeder", "400 V", label_dy=-3.6)

    # Loads
    ax.plot([62, 62], [28.5, 24], color=TEXT, lw=1.4)
    ax.add_patch(Rectangle((60.7, 22.4), 2.6, 3.2, fill=False, ec=TEXT, lw=1.2))
    ax.plot([60.7, 63.3], [22.4, 25.6], color=TEXT, lw=0.8)
    label(64.2, 24.0, "Q2 · MCCB", TEXT, 8)
    ax.plot([62, 62], [22.4, 19], color=TEXT, lw=1.4)
    ax.add_patch(Circle((62, 16), 3.0, fill=False, ec=TEXT, lw=1.4))
    ax.text(62, 16, "M", color=TEXT, fontsize=10, ha="center", va="center")
    label(66.5, 16, "M1  110 kW motor", TEXT, 8)

    ax.plot([84, 84], [28.5, 21.5], color=TEXT, lw=1.4)
    ax.plot([80.5, 87.5], [21.5, 21.5], color=TEXT, lw=1.4)
    ax.plot([80.5, 87.5], [19.0, 19.0], color=TEXT, lw=1.4)
    label(88.5, 20.2, "Plant loads", TEXT, 8)

    ax.text(4, 6, "110 V DC trip supply · 86 lockout · TCS trip-circuit supervision · "
                  "CTs 5P40, 5 A secondary", color=MUTED, fontsize=8)
    return fig


def tcc_figure(
    fault: FaultResult,
    upstream: Relay,
    downstream: Relay,
    transformer_rated_a: float,
    location_is_hv: bool = False,
) -> tuple[plt.Figure, dict[str, float]]:
    """Log-log time-current coordination plot; returns the figure and times."""
    fig, ax = plt.subplots(figsize=(11, 6.6), dpi=150)
    _style(fig, ax)
    ax.set_xscale("log")
    ax.set_yscale("log")

    fault_a = fault.current_ka * 1000.0
    ratio = 22.0 / 0.4
    times: dict[str, float] = {}

    if location_is_hv:
        i_max = fault_a * 4.0
        i_up = fault_a
        times["upstream"] = upstream.operate_time_s(i_up)
        currents = np.logspace(
            math.log10(upstream.element.pickup_current_a * 0.9), math.log10(i_max), 600
        )
        t_up = np.array([upstream.operate_time_s(i) for i in currents])
        ax.plot(currents, t_up, color=UPSTREAM, lw=2.2, label="R1 incomer 51 (22 kV base)")
        ax.axvline(fault_a, color=FAULT, ls="--", lw=1.2)
        ax.annotate(
            f"I″k = {fault.current_ka:.2f} kA",
            xy=(fault_a, 1.0),
            xytext=(6, 0),
            textcoords="offset points",
            color=FAULT,
            fontsize=9,
        )
        ax.set_xlabel("Current at 22 kV bus (A)")
        ax.set_xlim(upstream.element.pickup_current_a * 0.9, i_max)
    else:
        i_max = max(fault_a * 1.6, 40000.0)
        times["downstream"] = downstream.operate_time_s(fault_a)
        times["upstream"] = upstream.operate_time_s(fault_a / ratio)

        currents = np.logspace(
            math.log10(min(upstream.element.pickup_current_a * ratio, downstream.element.pickup_current_a) * 0.9),
            math.log10(i_max),
            800,
        )
        t_dn = np.array([downstream.operate_time_s(i) for i in currents])
        t_up = np.array([upstream.operate_time_s(i / ratio) for i in currents])
        ax.plot(currents, t_dn, color=DOWNSTREAM, lw=2.2, label="R2 feeder 51 (400 V)")
        ax.plot(currents, t_up, color=UPSTREAM, lw=2.2, label="R1 incomer 51 (referred to 400 V)")

        # Transformer thermal damage curve (IEEE C57.109 category II).
        damage_x = np.logspace(
            math.log10(transformer_rated_a * 1.02), math.log10(i_max), 500
        )
        damage_t = DAMAGE_CURVE_K / ((damage_x / transformer_rated_a) ** 2 - 1.0)
        keep = damage_t > 0.01
        ax.plot(damage_x[keep], damage_t[keep], color=DAMAGE, lw=1.4, ls="-.",
                label="T1 damage curve (C57.109)")

        inrush_a = MOTOR_RATED_A * MOTOR_START_MULTIPLE
        ax.plot([inrush_a], [1.0], marker="*", ms=13, color=INRUSH,
                label=f"M1 inrush {inrush_a:.0f} A / 1 s")
        ax.axvline(inrush_a, color=INRUSH, lw=0.8, ls=":", alpha=0.6)

        ax.axvline(fault_a, color=FAULT, ls="--", lw=1.2)
        ax.annotate(
            f"I″k = {fault.current_ka:.2f} kA",
            xy=(fault_a, 0.02),
            xytext=(6, 0),
            textcoords="offset points",
            color=FAULT,
            fontsize=9,
        )
        if math.isfinite(times["downstream"]):
            ax.plot([fault_a], [times["downstream"]], "o", color=DOWNSTREAM, ms=7)
        if math.isfinite(times["upstream"]):
            ax.plot([fault_a], [times["upstream"]], "o", color=UPSTREAM, ms=7)
        ax.set_xlabel("Fault current at 400 V base (A)")
        ax.set_xlim(100.0, i_max)

    ax.set_ylim(0.01, 1000.0)
    ax.set_ylabel("Operating time (s)")
    ax.set_title(
        f"Time-current coordination · {LOCATION_LABELS[fault.location]} · {fault.label}",
        fontsize=11,
        loc="left",
    )
    legend = ax.legend(loc="upper right", fontsize=8, facecolor=PANEL, edgecolor=GRID)
    for text in legend.get_texts():
        text.set_color(TEXT)

    if not location_is_hv:
        margin = times.get("upstream", math.inf) - times.get("downstream", math.inf)
        verdict_ok = math.isfinite(margin) and margin >= GRADING_MARGIN_S
        ax.text(
            0.015,
            0.06,
            f"Δt = {margin:.3f} s   "
            + ("SELECTIVE" if verdict_ok else "NOT SELECTIVE"),
            transform=ax.transAxes,
            color=OK if verdict_ok else DAMAGE,
            fontsize=10,
            weight="bold",
            bbox={"facecolor": PANEL, "edgecolor": OK if verdict_ok else DAMAGE, "pad": 6},
        )
    return fig, times


def oscillography_figure(
    fault: FaultResult, relay: Relay, reference_current_a: float
) -> tuple[plt.Figure, dict[str, float]]:
    """Fault current with DC offset, relay pickup, trip coil and breaker opening."""
    fig, ax = plt.subplots(figsize=(11, 4.8), dpi=150)
    _style(fig, ax)

    sequence = trip_sequence(relay, reference_current_a)
    duration = 0.24
    if math.isfinite(sequence["breaker_open"]):
        duration = max(0.16, min(sequence["breaker_open"] * 1.5, 0.6))

    t, i = fault_waveform(fault.current_ka, fault.r_over_x, duration_s=duration)
    breaker_open = sequence.get("breaker_open", math.inf)
    cleared = math.isfinite(breaker_open) and breaker_open < duration
    if cleared:
        i = i.copy()
        i[t > breaker_open] = 0.0
    ax.plot(t * 1000.0, i, color=DOWNSTREAM, lw=1.1, label="Phase current i(t)")
    envelope = dc_envelope_ka(fault.current_ka, fault.r_over_x, t)
    ax.plot(t * 1000.0, envelope, color=MUTED, lw=0.9, ls="--", label="DC envelope")
    ax.axhline(0.0, color=GRID, lw=0.8)

    markers = [
        ("pickup", "Relay pickup", UPSTREAM),
        ("trip_coil", "Trip coil energised", DAMAGE),
        ("breaker_open", "Breaker open", OK),
    ]
    for key, text, colour in markers:
        moment = sequence.get(key, math.inf)
        if math.isfinite(moment) and moment <= duration:
            ax.axvline(moment * 1000.0, color=colour, lw=1.2, ls=":")
            ax.text(
                moment * 1000.0,
                ax.get_ylim()[1] * 0.92,
                f" {text}\n {moment * 1000.0:.0f} ms",
                color=colour,
                fontsize=8,
                va="top",
            )
    if math.isfinite(sequence["breaker_open"]):
        ax.axvspan(
            sequence["breaker_open"] * 1000.0,
            duration * 1000.0,
            color=OK,
            alpha=0.07,
        )

    ax.set_xlabel("Time after fault inception (ms)")
    ax.set_ylabel("Instantaneous current (kA)")
    ax.set_title(
        f"Fault oscillography · {fault.label} · κ = {fault.kappa:.2f}",
        fontsize=11,
        loc="left",
    )
    legend = ax.legend(loc="lower right", fontsize=8, facecolor=PANEL, edgecolor=GRID)
    for text in legend.get_texts():
        text.set_color(TEXT)
    return fig, sequence


def verify_grading(fault: FaultResult, upstream: Relay, downstream: Relay) -> float:
    """Grading margin in seconds for the LV-side fault shown in the plot."""
    fault_a = fault.current_ka * 1000.0
    return upstream.operate_time_s(fault_a / (22.0 / 0.4)) - downstream.operate_time_s(
        fault_a
    )


def fault_current_at_relay(fault: FaultResult, relay_voltage_kv: float) -> float:
    """Fault current seen by a relay, referred through the transformer."""
    return current_at_voltage(fault.current_ka, fault.bus_voltage_kv, relay_voltage_kv)
