"""Regenerate the figures in assets/ for the README.

    python3 scripts/make_assets.py
"""

from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from fault_solver import build_default_network, calculate_fault
from plots import oscillography_figure, sld_figure, tcc_figure
from protection_relay import (
    build_feeder_relay,
    build_incomer_relay,
)

ASSETS = ROOT / "assets"


def main() -> None:
    ASSETS.mkdir(exist_ok=True)
    network = build_default_network()
    upstream = build_incomer_relay()
    downstream = build_feeder_relay()
    fault = calculate_fault(network, "feeder_end", "3ph", 0.0)

    sld_figure(network).savefig(ASSETS / "sld.png", facecolor="#0b1220", bbox_inches="tight")

    tcc, times = tcc_figure(
        fault,
        upstream,
        downstream,
        network.transformer.rated_current_lv,
    )
    tcc.savefig(ASSETS / "tcc_grading.png", facecolor="#0b1220", bbox_inches="tight")

    wave, sequence = oscillography_figure(fault, downstream, fault.current_ka * 1000.0)
    wave.savefig(ASSETS / "oscillography.png", facecolor="#0b1220", bbox_inches="tight")

    print(f"fault {fault.current_ka:.2f} kA, margin "
          f"{times['upstream'] - times['downstream']:.3f} s, "
          f"breaker open {sequence['breaker_open'] * 1000:.0f} ms")


if __name__ == "__main__":
    main()
