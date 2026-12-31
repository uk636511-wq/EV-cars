import os, base64
import streamlit as st
import pandas as pd
import numpy as np
import plotly.graph_objects as go
from plotly.subplots import make_subplots

BASE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")
st.set_page_config(page_title="EV Performance Hub", layout="wide")

def path(name):
    return os.path.join(BASE, name)

def first_existing(*paths):
    return next((p for p in paths if os.path.exists(p)), "")

def b64(p):
    if not p or not os.path.exists(p):
        return ""
    with open(p, "rb") as f:
        return "data:image/jpeg;base64," + base64.b64encode(f.read()).decode()

# --- 2. DATA ---
vehicles = [
    {"manufacturer": "Porsche", "model": "Taycan (Performance Battery)",
     "battery_kWh": 82.3, "mass_kg": 2090, "Cd": 0.22, "area_m2": 2.33, "fr": 0.012},
    {"manufacturer": "Rimac", "model": "Nevera",
     "battery_kWh": 120.0, "mass_kg": 2300, "Cd": 0.30, "area_m2": 2.2, "fr": 0.012},
]

def full_name(c):
    return f"{c['manufacturer']} {c['model']}"

vehicle_options = [full_name(c) for c in vehicles]
MODES = {"Eco": 60, "Normal": 80, "Sport": 100}

def get_car(name):
    return next((c for c in vehicles if full_name(c) == name), vehicles[0])

def specs_text(name):
    c = get_car(name)
    return (f"☑ Battery: **{c['battery_kWh']} kWh** | ⚖ Mass: **{c['mass_kg']} kg** | "
            f"Cd: **{c['Cd']}** | ━ Area: **{c['area_m2']} m²**")

# --- 3. CALCULATIONS ---
def calculate(car, speed, wind, load, soc_i, soc_min, dist, heating):
    m, v = car["mass_kg"] + load, speed / 3.6
    Fr = car["fr"] * m * 9.81
    Fa = 0.5 * 1.2 * car["Cd"] * car["area_m2"] * (v - wind) * abs(v - wind)
    P = (Fr + Fa) * v / 0.95 + (1000 if heating else 210)
    t = dist / speed
    E = P * t / 1000
    E100 = E / dist * 100
    batt = car["battery_kWh"]
    return {"Fr": Fr, "Fa": Fa, "power": P, "time": t, "energy": E, "e100": E100,
            "total": batt * (soc_i / 100) / E100 * 100,
            "usable": batt * (soc_i - soc_min) / 100 / E100 * 100,
            "soc": soc_i - E / batt * 100}

def comparison_table(car, wind, load, soc_i, soc_min, dist, heating):
    rows = []
    for mode, speed in MODES.items():
        r = calculate(car, speed, wind, load, soc_i, soc_min, dist, heating)
        rows.append({"Mode": mode, "Speed": f"{speed} km/h", "Energy": f"{r['energy']:.1f} kWh",
                     "Time": f"{r['time']:.2f} h", "SOC": f"{r['soc']:.1f}%"})
    return pd.DataFrame(rows)

# --- 4. GRAPHS ---
def axis(title):
    return dict(title=dict(text=title, font=dict(size=10, color="#64748B")),
                tickfont=dict(size=9, color="#64748B"), gridcolor="#E2E8F0")

def style(fig, title, **extra):
    fig.update_layout(title=dict(text=title, font=dict(size=12, color="#0F172A")),
                      template="plotly_white", paper_bgcolor="rgba(0,0,0,0)",
                      plot_bgcolor="rgba(0,0,0,0)", height=260,
                      margin=dict(l=35, r=15, t=35, b=35), **extra)
    return fig

def line(x, y, color, **kw):
    return go.Scatter(x=x, y=y, line=dict(color=color, width=2.5), **kw)

def make_plots(car, speed, wind, load, soc_i, soc_min, dist, heating):
    speeds = np.arange(40, 131, 5)
    res = [calculate(car, s, wind, load, soc_i, soc_min, 100, heating) for s in speeds]

    p1 = style(go.Figure(line(speeds, [r["e100"] for r in res], "#EA580C", mode="lines+markers")),
               "Energy Consumption vs Speed", xaxis=axis("Speed (km/h)"), yaxis=axis("E100 (kWh/100 km)"))

    p2 = go.Figure([line(speeds, [r["total"] for r in res], "#10b981", mode="lines", name="Total Range"),
                    go.Scatter(x=speeds, y=[r["usable"] for r in res], mode="lines", name="Usable Range", line=dict(color="#f43f5e", dash="dash", width=2))])
    style(p2, "Range Performance vs Speed", xaxis=axis("Speed (km/h)"), yaxis=axis("Range (km)"), legend=dict(font=dict(size=8, color="#0F172A"), yanchor="top", y=0.99, xanchor="right", x=0.99))

    r = calculate(car, speed, wind, load, soc_i, soc_min, 100, heating)
    per_km = (soc_i - r["soc"]) / 100
    end = min(dist, soc_i / per_km) if per_km > 0 else dist
    ds = np.linspace(0, end, 100)
    p3 = go.Figure(line(ds, soc_i - per_km * ds, "#a855f7", mode="lines"))
    p3.add_hline(y=soc_min, line_dash="dash", line_color="#ef4444")
    style(p3, "SOC Profile Over Distance", xaxis=axis("Distance (km)"), yaxis=axis("SOC (%)"))

    names = list(MODES)
    md = [calculate(car, s, wind, load, soc_i, soc_min, dist, heating) for s in MODES.values()]
    p4 = make_subplots(rows=1, cols=3, subplot_titles=("Energy (kWh)", "Duration (h)", "Final SOC (%)"))
    p4.add_trace(go.Bar(x=names, y=[m["energy"] for m in md], marker_color="#06b6d4"), row=1, col=1)
    p4.add_trace(go.Bar(x=names, y=[m["time"] for m in md], marker_color="#ec4899"), row=1, col=2)
    p4.add_trace(go.Bar(x=names, y=[max(0, m["soc"]) for m in md], marker_color="#84cc16"), row=1, col=3)
    style(p4, "Eco/Normal/Sport Comparison", showlegend=False)

    all_res = [calculate(c, speed, wind, load, soc_i, soc_min, dist, heating) for c in vehicles]
    p5 = make_subplots(specs=[[{"secondary_y": True}]])
    p5.add_trace(go.Bar(x=vehicle_options, y=[a["e100"] for a in all_res],
                        name="Energy Rate (kWh/100 km)", marker_color="#EA580C"), secondary_y=False)
    p5.add_trace(line(vehicle_options, [a["usable"] for a in all_res], "#84cc16",
                      mode="lines+markers", name="Usable Range (km)"), secondary_y=True)
    style(p5, "Cross-EV Benchmark at Target Speed")
    return p1, p2, p3, p4, p5

# --- 5. ADVICE ---
def recommend(car, limit, max_time, wind, load, soc_i, soc_min, dist, heating):
    feasible = []
    out = [f"=== Recommendation Analysis for {car['model']} ===",
           f"Trip: {dist} km | Speed Limit: {limit} km/h | Max Time: {max_time} h | Min SOC: {soc_min}%",
           "-" * 45]
    for name, speed in MODES.items():
        r = calculate(car, speed, wind, load, soc_i, soc_min, dist, heating)
        soc = f"{r['soc']:.2f}%" if r["soc"] >= 0 else "insufficient battery"
        failed = []
        if speed > limit:
            failed.append(f"Exceeds speed limit ({speed} > {limit} km/h)")
        if r["time"] > max_time:
            failed.append(f"Exceeds max time ({r['time']:.2f} > {max_time} h)")
        if r["soc"] < soc_min:
            failed.append(f"Violates min SOC ({soc} < {soc_min}%)")
        if not failed:
            feasible.append((r["energy"], name, speed))
        out += [f"Mode: {name} ({speed} km/h)",
                f" - Trip Energy: {r['energy']:.2f} kWh | Trip Duration: {r['time']:.2f} h | Final SOC: {soc}",
                f" - Status: INFEASIBLE (Failures: {', '.join(failed)})" if failed else " - Status: FEASIBLE",
                "-" * 45]
    out.append("\n### RECOMMENDATION ###")
    if feasible:
        _, name, speed = min(feasible)
        out.append(f"We recommend the '{name}' mode ({speed} km/h) to conserve energy.")
    else:
        out.append("No standard speed modes are feasible under the given constraints!")
    return "\n".join(out)

def spec_grid(items):
    colors = ["#3b82f6"] * 3 + ["#10b981"] * 2 + ["#f97316"] * 3
    titles = ["0-100 km/h", "Top speed", "Power", "Battery", "WLTP range",
              "Mass", "Drag coefficient", "Frontal area"]
    cards = "".join(
        f"<div class='spec-card' style='border-left:4px solid {c}'>"
        f"<div class='spec-card-title'>{t}</div><div class='spec-card-value'>{v}</div></div>"
        for c, t, v in zip(colors, titles, items))
    return f"<div class='spec-grid-container'>{cards}</div>"

CARS = {
    "porsche": {"photo": path("Porsche Taycan.jpg"), "specs": spec_grid(["4.8 s","230 km/h","300 kW (408 PS)","82.3 kWh net","Up to 609 km","2090 kg","0.22 Cd","2.33 m²"])},
    "rimac": {"photo": path("Rimac Nevera wallpaper.jpg"), "specs": spec_grid(["1.81 s","412 km/h","1408 kW (1914 hp)","120.0 kWh net","Up to 489 km","2300 kg","0.30 Cd","2.2 m²"])},
}


st.markdown("""<style>
.banner{display:flex;align-items:center;justify-content:space-between;gap:15px;padding:12px 20px;border-radius:18px;background:linear-gradient(120deg,#ea580c,#f97316 45%,#fb923c);box-shadow:0 10px 30px rgba(234,88,12,.35);color:#fff;text-align:center;animation:float 4s ease-in-out infinite}
.banner img{max-height:70px;border-radius:8px}
@keyframes float{50%{transform:translateY(-4px)}}
.st-key-student{background:#fff;border:2px solid #cbd5e1;border-left:6px solid #ea580c;border-radius:12px;padding:16px;box-shadow:0 8px 30px rgba(0,0,0,.35)}
.title{padding:22px;border-radius:18px;text-align:center;font-size:52px;font-weight:900;letter-spacing:2px;color:#fff7ed;background:linear-gradient(120deg,#7c3aed,#db2777 55%,#f97316);box-shadow:0 10px 30px rgba(124,58,237,.35);margin-bottom:18px}
.car-card{position:relative;height:320px;border-radius:22px;overflow:hidden;box-shadow:0 14px 40px rgba(0,0,0,.45);transition:transform .35s;margin-bottom:10px}
.car-card:hover{transform:translateY(-10px)}
.car-card div.p{position:absolute;inset:0;background-size:cover;background-position:center}
.car-card div.t{position:absolute;inset:0;display:flex;flex-direction:column;justify-content:flex-end;padding:20px 22px;background:linear-gradient(to top,rgba(0,0,0,.85),rgba(0,0,0,.15) 55%,transparent);color:#fff}
.st-key-porsche button{background:linear-gradient(120deg,#1d4ed8,#3b82f6);color:#fff;border:none;font-weight:800}
.st-key-rimac button{background:linear-gradient(120deg,#047857,#10b981);color:#fff;border:none;font-weight:800}
.hero{width:100vw;margin-left:calc(50% - 50vw);min-height:calc(100vh - 60px);background-size:cover;background-position:center;padding:24px;box-sizing:border-box}
.spec-grid-container{display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));gap:8px}
.spec-card{background:rgba(255,255,255,.85);border-radius:8px;padding:8px 10px;color:#0f172a}
.spec-card-title{font-size:9px;text-transform:uppercase;color:#64748b;font-weight:700}
.spec-card-value{font-size:13px;font-weight:800}
.metric{background:#f8fafc;border:1px solid #e2e8f0;border-radius:8px;padding:12px;margin-bottom:8px}
.metric small{display:block;font-size:10px;color:#64748b;font-weight:700}
.metric b{font-size:18px}
.st-key-run button{background:#ea580c;color:#fff;border:none;font-weight:bold}
#race{position:fixed;top:45%;left:-200px;z-index:99999;font-size:80px;pointer-events:none;animation:race 1.1s forwards}
@keyframes race{to{left:105vw}}
#bgv{position:fixed;inset:0;width:100vw;height:100vh;object-fit:cover;z-index:-1;pointer-events:none}
</style>""", unsafe_allow_html=True)

st.markdown(f"""<div class='banner'><img style='background:#fff;padding:4px' src='{b64(path("University_of_Engineering_and_Technology_Lahore_logo.svg.webp"))}'>
<div><div style='font-size:24px;font-weight:800'>VEHICLE SIMULATION & ANALYTICS HUB</div><div style='font-size:13px'>Performance Benchmark Suite • Porsche Taycan vs Rimac Nevera</div></div>
<img src='{b64(path("images (2).jpg"))}'></div>""", unsafe_allow_html=True)

with st.container(key="student"):
    a, b = st.columns(2)
    a.text_input("Student Name", "Muhammad Umar Farooq", disabled=True)
    b.text_input("Reg. No.", "2025-AU-48", disabled=True)

# Optional background videos, only if added to assets/
video = first_existing(path({"porsche": "porsche.mp4", "rimac": "rimac.mp4"}.get(st.session_state.get("car"), "pgr.mp4")), path("pgr.mp4"))
if video:
    with open(video, "rb") as f:
        data = base64.b64encode(f.read()).decode()
    st.markdown(f"<style>.stApp{{background:transparent}}</style><video id='bgv' autoplay muted loop playsinline src='data:video/mp4;base64,{data}'></video>", unsafe_allow_html=True)

DEFAULTS = {"ev": vehicle_options[0], "mode": "Normal", "dist": 250.0, "load": 150, "max_time": 3.5,
            "limit": 120, "soc_i": 80, "soc_min": 10, "wind": 0, "heating": False}
for k, v in DEFAULTS.items():
    st.session_state.setdefault(k, v)

def reset():
    st.session_state.update(DEFAULTS)
    st.session_state.pop("result", None)

def run():
    p = {k: st.session_state[k] for k in DEFAULTS}
    if p["soc_min"] >= p["soc_i"]:
        st.session_state["error"] = "Min SOC must be < Initial SOC."
    else:
        st.session_state["result"] = p

def metric(col, label, value):
    col.markdown(f"<div class='metric'><small>{label}</small><b>{value}</b></div>", unsafe_allow_html=True)

home, calc, graphs = st.tabs(["HOME", "CALCULATIONS", "GRAPHS"])

with home:
    key = st.session_state.get("car")
    if key is None:
        st.markdown("<div class='title'>Choose Your Car</div>", unsafe_allow_html=True)
        cards = [("porsche", "Porsche Taycan", "Everyday electric sports car", "#3b82f6"),
                 ("rimac", "Rimac Nevera", "Electric hypercar", "#10b981")]
        for col, (k, name, tag, color) in zip(st.columns(2), cards):
            col.markdown(f"<div class='car-card'><div class='p' style=\"background-image:url('{b64(CARS[k]['photo'])}')\"></div>"
                         f"<div class='t'><div style='width:54px;height:4px;background:{color}'></div>"
                         f"<div style='font-size:28px;font-weight:900'>{name}</div><div style='font-size:14px'>{tag}</div></div></div>",
                         unsafe_allow_html=True)
            col.button(f"Open {name}", key=k, width="stretch",
                       on_click=lambda k=k: st.session_state.update(car=k, race=True))
    else:
        if st.session_state.pop("race", False):
            st.markdown("<div id='race'>🏎️</div>", unsafe_allow_html=True)
        st.button("Back", on_click=lambda: st.session_state.update(car=None))
        st.markdown(f"<div class='hero' style=\"background-image:url('{b64(CARS[key]['photo'])}')\">{CARS[key]['specs']}</div>", unsafe_allow_html=True)

res = st.session_state.get("result")
if res:
    car, speed = get_car(res["ev"]), MODES[res["mode"]]
    args = (res["wind"], res["load"], res["soc_i"], res["soc_min"])

with calc:
    left, mid, right = st.columns([5, 4, 5])
    with left:
        st.subheader("Parameters")
        st.selectbox("Select EV Model", vehicle_options, key="ev")
        st.markdown(specs_text(st.session_state["ev"]))
        a, b, c = st.columns(3)
        a.number_input("Dist. (km)", min_value=1.0, key="dist")
        b.number_input("Payload (kg)", min_value=0, key="load")
        c.number_input("Max Time (h)", min_value=0.1, key="max_time")
        a, b = st.columns(2)
        a.slider("Init SOC (%)", 0, 100, key="soc_i")
        b.slider("Min SOC (%)", 0, 100, key="soc_min")
        a.slider("Wind (m/s)", -15, 15, key="wind")
        b.slider("Speed Limit (km/h)", 40, 130, key="limit")
        a.radio("Mode", list(MODES), key="mode", horizontal=True)
        b.checkbox("Heating Active", key="heating")
        a, b = st.columns(2)
        a.button("Run Simulator", key="run", on_click=run, width="stretch")
        b.button("Reset Parameters", on_click=reset, width="stretch")
        if "error" in st.session_state:
            st.error(st.session_state.pop("error"))

    values = ["-"] * 10
    if res:
        r = calculate(car, speed, *args, res["dist"], res["heating"])
        reasons = []
        if speed > res["limit"]:
            reasons.append("Exceeds speed limit")
        if r["time"] > res["max_time"]:
            reasons.append("Exceeds max allowed time")
        if r["soc"] < res["soc_min"]:
            reasons.append("Below min SOC limit")
        feas = (f"<span style='color:#dc2626'>NOT FEASIBLE</span><br><span style='font-size:11px'>{', '.join(reasons)}</span>"
                if reasons else "<span style='color:#16a34a'>FEASIBLE</span>")
        values = [f"{r['Fr']:.1f} N", f"{r['Fa']:.1f} N", f"{r['power']/1000:.1f} kW", f"{r['e100']:.1f} kWh",
                  f"{r['energy']:.1f} kWh", f"{r['total']:.1f} km", f"{r['usable']:.1f} km",
                  f"{r['soc']:.1f}%", f"{r['time']:.2f} h", feas]
    with mid:
        st.subheader("Metrics")
        labels = ["ROLLING FORCE", "DRAG FORCE", "AVG POWER", "VELOCITY EFFICIENCY", "AVERAGE ENERGY",
                  "AVERAGE RANGE", "USABLE RANGE", "FINAL SOC", "AVERAGE TIME", "FEASIBILITY STATUS"]
        cols = []
        for n in (2, 2, 2, 2, 2):
            cols += st.columns(n)
        for col, label, value in zip(cols, labels, values):
            metric(col, label, value)
    with right:
        st.subheader("Benchmark & Advice")
        table = (comparison_table(car, *args, res["dist"], res["heating"]) if res
                 else pd.DataFrame(columns=["Mode", "Speed", "Energy", "Time", "SOC"]))
        st.dataframe(table, hide_index=True, width="stretch")
        advice = recommend(car, res["limit"], res["max_time"], *args, res["dist"], res["heating"]) if res else ""
        st.text_area("Constraint Strategy Advice", advice, height=380, disabled=True)

with graphs:
    st.subheader("Performance Plots")
    figs = make_plots(car, speed, *args, res["dist"], res["heating"]) if res else [go.Figure() for _ in range(5)]
    for i in (0, 2):
        a, b = st.columns(2)
        a.plotly_chart(figs[i], width="stretch", key=f"p{i}")
        b.plotly_chart(figs[i+1], width="stretch", key=f"p{i+1}")
    st.plotly_chart(figs[4], width="stretch", key="p4")
