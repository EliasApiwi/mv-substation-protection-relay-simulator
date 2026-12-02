"""MV substation protection and coordination workstation (Streamlit).

Run with:  streamlit run app.py
"""

from __future__ import annotations

import math

import pandas as pd
import streamlit as st

from fault_solver import (
    FAULT_LABELS,
    LOCATION_LABELS,
    build_default_network,
    calculate_fault,
    current_at_voltage,
)
from oscillography import time_constant_s
from plots import (
    MOTOR_RATED_A,
    MOTOR_START_MULTIPLE,
    oscillography_figure,
    sld_figure,
    tcc_figure,
)
from protection_relay import (
    CURVE_LABELS,
    GRADING_MARGIN_S,
    CTSaturationCheck,
    IDMTElement,
    Relay,
    build_feeder_relay,
    build_incomer_relay,
    grading_margin_s,
    is_selective,
    transformer_damage_time_s,
)

st.set_page_config(
    page_title="MV Substation Protection · 22 kV / 400 V",
    page_icon="⚡",
    layout="wide",
)

CSS = """
<style>
:root {
  --bg: #070c16;
  --panel: #0e1626;
  --panel-2: #111c2e;
  --line: #22304a;
  --text: #c9d6ea;
  --muted: #7d8ca6;
  --accent: #f5a524;
  --cyan: #22d3ee;
  --ok: #34d399;
  --bad: #ef4444;
}
.stApp { background: radial-gradient(circle at 20% -10%, #12213a 0%, #070c16 55%); }
.block-container { padding-top: 1.4rem; padding-bottom: 2rem; max-width: 1500px; }
h1, h2, h3 { color: var(--text); letter-spacing: .02em; }
p, li, label, span, div { color: var(--text); }
.masthead {
  border: 1px solid var(--line); border-radius: 14px; padding: 16px 20px;
  background: linear-gradient(120deg, #0e1626 0%, #101d31 100%);
  display: flex; justify-content: space-between; align-items: center; gap: 18px;
  margin-bottom: 14px;
}
.masthead .title { font-size: 1.45rem; font-weight: 700; letter-spacing: .06em; }
.masthead .sub { color: var(--muted); font-size: .82rem; letter-spacing: .12em; text-transform: uppercase; }
.chips { display: flex; gap: 8px; flex-wrap: wrap; }
.chip {
  border: 1px solid var(--line); border-radius: 999px; padding: 4px 11px;
  font-size: .74rem; color: var(--muted); background: #0b1424; letter-spacing: .04em;
}
.chip b { color: var(--text); font-weight: 600; }
.metric-card {
  border: 1px solid var(--line); border-radius: 12px; padding: 12px 14px;
  background: var(--panel); height: 100%; min-height: 92px;
  display: flex; flex-direction: column; justify-content: space-between;
}
.metric-card .k { color: var(--muted); font-size: .72rem; text-transform: uppercase; letter-spacing: .12em; line-height: 1.3; }
.metric-card .v { color: var(--text); font-size: 1.5rem; font-weight: 700; font-variant-numeric: tabular-nums; line-height: 1.15; }
.metric-card .u { color: var(--muted); font-size: .78rem; line-height: 1.3; }
.metric-card.ok { border-left: 3px solid var(--ok); }
.metric-card.bad { border-left: 3px solid var(--bad); }
.metric-card.warn { border-left: 3px solid var(--accent); }
.metric-card.info { border-left: 3px solid var(--cyan); }
.soe { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: .8rem; color: var(--muted); }
[data-testid="stSidebar"] { background: #080f1b; border-right: 1px solid var(--line); }
[data-testid="stSidebar"] * { color: #dbe5f4 !important; }
[data-testid="stSidebar"] [data-testid="stCaptionContainer"] p,
[data-testid="stSidebar"] small { color: #a9b8d0 !important; }
[data-testid="stSidebar"] [data-testid="stSlider"] div,
[data-testid="stSidebar"] [data-testid="stSlider"] span,
[data-testid="stSidebar"] [data-testid="stSlider"] p { color: #dbe5f4 !important; }
[data-testid="stSidebar"] [data-testid="stWidgetLabel"] p { color: #a9b8d0 !important; }
.stButton button {
  background: var(--panel-2); color: var(--text); border: 1px solid var(--line);
  border-radius: 8px; font-size: .8rem; letter-spacing: .04em;
}
.stButton button:hover { border-color: var(--accent); color: var(--accent); }
.stTabs [data-baseweb="tab-list"] { gap: 6px; border-bottom: 1px solid var(--line); }
.stTabs [data-baseweb="tab"] { color: var(--muted); font-size: .82rem; letter-spacing: .06em; }
.stTabs [aria-selected="true"] { color: var(--accent); border-bottom-color: var(--accent); }
</style>
"""
st.markdown(CSS, unsafe_allow_html=True)

CURVE_OPTIONS = list(CURVE_LABELS)


def metric(label: str, value: str, unit: str = "", tone: str = "info") -> str:
    unit_html = f'<div class="u">{unit}</div>' if unit else ""
    return (
        f'<div class="metric-card {tone}"><div class="k">{label}</div>'
        f'<div class="v">{value}</div>{unit_html}</div>'
    )


def fmt_time(value: float) -> str:
    if not math.isfinite(value):
        return "no trip"
    if value >= 1.0:
        return f"{value:.2f} s"
    return f"{value * 1000:.0f} ms"


@st.cache_resource
def network():
    return build_default_network()


NET = network()

# ------------------------------------------------------------------ sidebar ---
with st.sidebar:
    st.markdown("### Fault injection")
    location = st.selectbox(
        "Fault location",
        options=list(LOCATION_LABELS),
        format_func=lambda key: LOCATION_LABELS[key],
        index=2,
    )
    fault_type = st.radio(
        "Fault type",
        options=list(FAULT_LABELS),
        format_func=lambda key: FAULT_LABELS[key],
        index=0,
    )
    fault_resistance = st.slider(
        "Fault resistance R_F (Ω)", 0.0, 0.10, 0.00, 0.005, format="%.3f Ω"
    )
    st.caption(
        "R_F is the arc/earth resistance at the fault point: added once for a "
        "three-phase fault and three times (3·R_F) for a line-to-ground fault."
    )

    st.markdown("---")
    st.markdown("### Upstream relay · R1 (22 kV incomer)")
    r1_ct = st.selectbox("CT1 ratio (A)", [75.0, 100.0, 150.0, 200.0], index=1)
    r1_psm = st.slider("Plug setting PSM · R1", 0.10, 1.00, 0.50, 0.05)
    r1_tms = st.slider("Time multiplier TMS · R1", 0.05, 0.60, 0.15, 0.01)
    r1_curve = st.selectbox(
        "Curve · R1", CURVE_OPTIONS, index=0, format_func=lambda c: CURVE_LABELS[c]
    )

    st.markdown("### Downstream relay · R2 (400 V feeder)")
    r2_ct = st.selectbox("CT2 ratio (A)", [200.0, 400.0, 630.0, 800.0], index=1)
    r2_psm = st.slider("Plug setting PSM · R2", 0.10, 1.00, 0.75, 0.05)
    r2_tms = st.slider("Time multiplier TMS · R2", 0.05, 0.60, 0.30, 0.01)
    r2_curve = st.selectbox(
        "Curve · R2", CURVE_OPTIONS, index=1, format_func=lambda c: CURVE_LABELS[c]
    )

    with st.expander("Earth-fault element · 51N / 51G", expanded=True):
        earth_pickup = st.slider("51N pickup (A primary)", 20.0, 200.0, 80.0, 10.0)
        earth_tms = st.slider("51N TMS", 0.05, 0.60, 0.10, 0.01)
        earth_curve = st.selectbox(
            "51N curve", CURVE_OPTIONS, index=0, format_func=lambda c: CURVE_LABELS[c]
        )

    with st.expander("CTs and breaker", expanded=True):
        ct_alf = st.slider("CT accuracy limit factor ALF", 10.0, 60.0, 40.0, 5.0)
        breaker_ms = st.slider("Breaker opening time (ms)", 40, 120, 60, 5)

# ------------------------------------------------------------------- relays ---
def _with_timing(relay: Relay) -> Relay:
    """Apply the CT class and breaker time chosen in the sidebar."""
    return Relay(
        name=relay.name,
        location=relay.location,
        element=relay.element,
        instantaneous=relay.instantaneous,
        ct_alf=ct_alf,
        breaker_time_s=breaker_ms / 1000.0,
    )


def _earth_relay(name: str, location: str, ct_primary: float) -> Relay:
    return Relay(
        name=name,
        location=location,
        element=IDMTElement(
            name="51N",
            curve=earth_curve,
            psm=earth_pickup / ct_primary,
            tms=earth_tms,
            ct_primary_a=ct_primary,
        ),
        ct_alf=ct_alf,
        breaker_time_s=breaker_ms / 1000.0,
    )


def _phase_relays() -> tuple[Relay, Relay]:
    return (
        _with_timing(
            build_incomer_relay(
                ct_primary_a=r1_ct, psm=r1_psm, tms=r1_tms, curve=r1_curve, ct_alf=ct_alf
            )
        ),
        _with_timing(
            build_feeder_relay(
                ct_primary_a=r2_ct, psm=r2_psm, tms=r2_tms, curve=r2_curve, ct_alf=ct_alf
            )
        ),
    )


def _earth_relays() -> tuple[Relay, Relay]:
    return (
        _earth_relay("R1 · 51N", "22 kV incomer", r1_ct),
        _earth_relay("R2 · 51N", "400 V feeder", r2_ct),
    )


#: Earth faults are cleared by the 51N element, phase faults by the 51 element.
ELEMENT_FOR_FAULT = {"3ph": "phase", "2ph": "phase", "1ph": "earth"}
RELAY_BUILDERS = {"phase": _phase_relays, "earth": _earth_relays}


def make_relays(fault_kind: str) -> tuple[Relay, Relay]:
    return RELAY_BUILDERS[ELEMENT_FOR_FAULT[fault_kind]]()


relay_up, relay_down = make_relays(fault_type)

# ------------------------------------------------------------------ results ---
fault = calculate_fault(NET, location, fault_type, fault_resistance)
location_is_hv = location == "bus1"

current_r2_a = 0.0 if location_is_hv else fault.current_ka * 1000.0
current_r1_a = (
    fault.current_ka * 1000.0
    if location_is_hv
    else current_at_voltage(fault.current_ka, fault.bus_voltage_kv, 22.0) * 1000.0
)

t_r1 = relay_up.operate_time_s(current_r1_a)
t_r2 = math.inf if location_is_hv else relay_down.operate_time_s(current_r2_a)
margin = grading_margin_s(t_r1, t_r2) if not location_is_hv else math.inf
selective = is_selective(t_r1, t_r2) if not location_is_hv else None

tripping_relay = relay_down if (not location_is_hv and t_r2 <= t_r1) else relay_up
tripping_current = current_r2_a if tripping_relay is relay_down else current_r1_a

chips = [
    f"<span class='chip'>GRID <b>{NET.source.short_circuit_mva:.0f} MVA</b></span>",
    f"<span class='chip'>T1 <b>{NET.transformer.rated_mva * 1000:.0f} kVA</b> · Uk {NET.transformer.uk_percent:.1f} %</span>",
    f"<span class='chip'>FAULT <b>{FAULT_LABELS[fault_type].split(' (')[0]}</b></span>",
    f"<span class='chip'>R_F <b>{fault_resistance:.3f} Ω</b></span>",
]
st.markdown(
    "<div class='masthead'><div><div class='title'>MV SUBSTATION · PROTECTION &amp; CONTROL</div>"
    "<div class='sub'>22 kV / 400 V · 50 Hz · radial industrial feeder</div></div>"
    f"<div class='chips'>{''.join(chips)}</div></div>",
    unsafe_allow_html=True,
)

tab_fault, tab_tcc, tab_trip, tab_schedule = st.tabs(
    ["SINGLE-LINE & BUSBARS", "TCC COORDINATION", "TRIP SEQUENCE", "PROTECTION SCHEDULE"]
)

with tab_fault:
    cols = st.columns(4)
    cols[0].markdown(
        metric("Fault current I″k", f"{fault.current_ka:.2f}", "kA at the faulted bus", "bad"),
        unsafe_allow_html=True,
    )
    cols[1].markdown(
        metric("Peak current i_p", f"{fault.peak_ka:.2f}", f"kA · κ = {fault.kappa:.2f}", "warn"),
        unsafe_allow_html=True,
    )
    cols[2].markdown(
        metric(
            "Breaker clearing",
            fmt_time(tripping_relay.clearing_time_s(tripping_current)),
            f"{tripping_relay.name} · 51 element",
            "info",
        ),
        unsafe_allow_html=True,
    )
    if selective is None:
        cols[3].markdown(
            metric("Grading", "n/a", "fault above T1", "info"), unsafe_allow_html=True
        )
    else:
        cols[3].markdown(
            metric(
                "Grading margin Δt",
                f"{margin:.2f} s",
                f"limit {GRADING_MARGIN_S:.2f} s · "
                + ("selective" if selective else "not selective"),
                "ok" if selective else "bad",
            ),
            unsafe_allow_html=True,
        )

    left, right = st.columns([1.55, 1.0])
    with left:
        st.pyplot(sld_figure(NET), use_container_width=True)
    with right:
        st.markdown("#### Busbar fault levels")
        rows = []
        for bus, kv in (("bus1", 22.0), ("transformer_lv", 0.4), ("feeder_end", 0.4)):
            for kind in ("3ph", "2ph", "1ph"):
                res = calculate_fault(NET, bus, kind, fault_resistance)
                rows.append(
                    {
                        "Busbar": LOCATION_LABELS[bus].split(" · ")[0],
                        "kV": kv,
                        "Fault": kind,
                        "I″k (kA)": round(res.current_ka, 2),
                        "i_p (kA)": round(res.peak_ka, 2),
                        "S″k (MVA)": round(res.short_circuit_mva, 1),
                    }
                )
        st.dataframe(
            pd.DataFrame(rows),
            hide_index=True,
            use_container_width=True,
            height=340,
        )
        st.caption(
            "IEC 60909 equivalent voltage source, c = 1.10. Peak current from "
            "method B: i_p = κ·√2·I″k with κ = 1.02 + 0.98·e^(−3R/X)."
        )

with tab_tcc:
    figure, times = tcc_figure(
        fault, relay_up, relay_down, NET.transformer.rated_current_lv, location_is_hv
    )
    st.pyplot(figure, use_container_width=True)

    cols = st.columns(3)
    cols[0].markdown(
        metric(
            "R1 oper. time",
            fmt_time(times.get("upstream", math.inf)),
            f"{relay_up.name} · sees {current_r1_a:,.0f} A",
            "warn",
        ),
        unsafe_allow_html=True,
    )
    cols[1].markdown(
        metric(
            "R2 oper. time",
            fmt_time(times.get("downstream", math.inf)),
            "not in the fault path" if location_is_hv else f"{relay_down.name} · sees {current_r2_a:,.0f} A",
            "info",
        ),
        unsafe_allow_html=True,
    )
    if location_is_hv:
        cols[2].markdown(
            metric("Grading", "n/a", "fault upstream of T1", "info"), unsafe_allow_html=True
        )
    else:
        cols[2].markdown(
            metric(
                "Grading margin",
                f"{margin:.2f} s",
                "selective" if selective else "check settings",
                "ok" if selective else "bad",
            ),
            unsafe_allow_html=True,
        )
    st.caption(
        "Both curves are drawn on the 400 V fault-current base; the incomer "
        "curve is the R1 characteristic referred through T1 (22/0.4 kV). "
        "The dashed red curve is the IEEE C57.109 category II transformer thermal limit."
    )

with tab_trip:
    reference = current_r2_a if not location_is_hv else current_r1_a
    figure, sequence = oscillography_figure(fault, tripping_relay, reference)
    st.pyplot(figure, use_container_width=True)

    cols = st.columns(4)
    cols[0].markdown(
        metric("Relay pickup", fmt_time(sequence["pickup"] - 0.0), "after inception", "info"),
        unsafe_allow_html=True,
    )
    cols[1].markdown(
        metric("Trip coil", fmt_time(sequence["trip_coil"]), "51 element operate", "warn"),
        unsafe_allow_html=True,
    )
    cols[2].markdown(
        metric("Breaker open", fmt_time(sequence["breaker_open"]), f"+{breaker_ms} ms mechanism", "ok"),
        unsafe_allow_html=True,
    )
    cols[3].markdown(
        metric("DC time constant τ", f"{time_constant_s(fault.r_over_x) * 1000:.0f}", "ms · X/R decay", "info"),
        unsafe_allow_html=True,
    )

    st.markdown("#### Sequence of events")
    st.markdown(
        "<div class='soe'>"
        f"000 ms &nbsp;· fault inception · {FAULT_LABELS[fault_type]} · R_F = {fault_resistance:.3f} Ω<br>"
        f"{sequence['pickup'] * 1000:6.0f} ms · {tripping_relay.name} pickup · I = {tripping_current:,.0f} A<br>"
        f"{sequence['trip_coil'] * 1000:6.0f} ms · trip coil energised · 86 lockout asserted<br>"
        f"{sequence['breaker_open'] * 1000:6.0f} ms · breaker open · fault cleared<br>"
        "</div>",
        unsafe_allow_html=True,
    )
    st.caption(
        "The waveform is the asymmetrical fault current i(t) = √2·I″k·[sin(ωt+ψ−φ) − "
        "e^(−t/τ)·sin(ψ−φ)] with ψ = 0, so the DC offset is at its half-wave maximum."
    )

with tab_schedule:
    st.markdown("#### Relay schedule")
    schedule = pd.DataFrame(
        [
            {
                "Relay": relay_up.name,
                "CT": f"{relay_up.element.ct_primary_a:.0f}/{relay_up.element.ct_secondary_a:.0f} A",
                "Is (A)": round(relay_up.element.pickup_current_a, 1),
                "Curve": relay_up.element.curve,
                "TMS": relay_up.element.tms,
                "k": CURVE_LABELS[relay_up.element.curve].split(" · ")[0],
            },
            {
                "Relay": relay_down.name,
                "CT": f"{relay_down.element.ct_primary_a:.0f}/{relay_down.element.ct_secondary_a:.0f} A",
                "Is (A)": round(relay_down.element.pickup_current_a, 1),
                "Curve": relay_down.element.curve,
                "TMS": relay_down.element.tms,
                "k": CURVE_LABELS[relay_down.element.curve].split(" · ")[0],
            },
        ]
    )
    st.dataframe(schedule, hide_index=True, use_container_width=True)

    st.markdown("#### Current-transformer duty")
    ct_rows = []
    for relay, current in ((relay_up, current_r1_a), (relay_down, current_r2_a)):
        if current <= 0.0:
            continue
        check = CTSaturationCheck(
            ct_primary_a=relay.element.ct_primary_a,
            ct_alf=ct_alf,
            fault_current_a=current,
        )
        ct_rows.append(
            {
                "Relay": relay.name,
                "K_ssc = I″k / I_1n": round(check.symmetry_factor, 1),
                "ALF": ct_alf,
                "Verdict": check.verdict,
            }
        )
    if ct_rows:
        st.dataframe(pd.DataFrame(ct_rows), hide_index=True, use_container_width=True)
    else:
        st.info("The downstream relay is not in the fault path for this fault location.")

    st.markdown("#### Thermal and load checks")
    damage = transformer_damage_time_s(
        current_r2_a if current_r2_a > 0 else current_r1_a,
        NET.transformer.rated_current_lv,
    )
    cols = st.columns(3)
    cols[0].markdown(
        metric("Transformer damage", fmt_time(damage), "C57.109 cat. II at this current", "warn"),
        unsafe_allow_html=True,
    )
    cols[1].markdown(
        metric(
            "Motor start",
            fmt_time(relay_down.operate_time_s(MOTOR_RATED_A * MOTOR_START_MULTIPLE)),
            "51 ride-through vs 1 s locked rotor",
            "ok" if relay_down.operate_time_s(MOTOR_RATED_A * MOTOR_START_MULTIPLE) > 1.0 else "bad",
        ),
        unsafe_allow_html=True,
    )
    cols[2].markdown(
        metric(
            "Relay load margin",
            f"{relay_down.element.pickup_current_a / NET.transformer.rated_current_lv * 100:.0f} %",
            "R2 pickup vs transformer rating",
            "ok" if relay_down.element.pickup_current_a > NET.transformer.rated_current_lv * 1.1 else "bad",
        ),
        unsafe_allow_html=True,
    )

st.markdown(
    "<div style='color:#5c6b85;font-size:.72rem;letter-spacing:.08em;margin-top:18px'>"
    "IEC 60909-0 short-circuit currents · IEC 60255-151 inverse-time curves · "
    "IEC 61869-2 CT dimensioning · IEEE C57.109 transformer thermal limit"
    "</div>",
    unsafe_allow_html=True,
)
