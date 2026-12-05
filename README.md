# TollTool — Interactive Transport Network & Congestion Pricing Tool

**TollTool** is a web-based transport modeling, Wardrop User Equilibrium (UE), and congestion-pricing scenario analysis application inspired by PTV Visum. Built with **Flask**, **NumPy/SciPy**, and **MapLibre GL JS**, it enables interactive editing of link parameters and road tolls, fixed- and elastic-demand traffic assignment, and side-by-side scenario comparison — all strictly within the user's browser session (zero server disk writes).

---

## Screenshots

### 3D Scenario Comparison — Bridge Toll Flow Diversion (`Δ Vol`)
*Adding a 5 SEK toll in both directions on Drottningbron (`Link #114`) under elastic morning peak demand (`TotBil_FM`, `θ = 0.05`, `VoT = 120 SEK/h`). Green links show flow reductions (−38.9% on the tolled bridge); red links show rerouting across parallel bridges; Quick View displays live link deltas and attributes.*

![3D Scenario Flow Comparison](docs/images/scenario_diff_3d.jpg)

### Wardrop User Equilibrium & Elastic Demand Solver
*Live streaming Frank–Wolfe (Armijo backtracking) inner convergence chart paired with outer Logit elastic-demand convergence and iteration log.*

![Wardrop User Equilibrium Solver](docs/images/ue_elastic_solver.jpg)

---

## Key Features

- **Interactive Map & Optional 3D View** — Directed offset links (right-hand traffic), live V/C ratio, speed, volume, delay, toll, and difference (`Δ Vol`, `Δ tCur`) color modes, scaled flow bars, dashed toll markers with `SEK` labels, zone polygons, OD desire lines, and a toggleable **3D Tilt** mode with extruded buildings (OpenFreeMap).
- **Congestion Pricing & Bulk Link Editor** — Select single links or multi-select corridors (`Ctrl+Click`, `Shift+Drag` box select, `+ Opposite Dirs`) to apply fixed portal tolls $p_a$ (SEK), distance-based kilometer charges (SEK/km), or BPR/capacity edits in the **Links** dialog.
- **Fixed & Elastic Wardrop User Equilibrium** — Frank–Wolfe with Armijo backtracking line search, intersection turn delays and prohibitions (`turns.csv`), optional Stage-1 truck pre-assignment with PCU scaling, hourly (`TotBil_FM`, `TotBil_EM`, `TotBil_LT`) and Daily Composite (`1.85·FM + 2.95·EM + 8.40·LT`) assignments, and real-time convergence streaming.
- **Scenario Comparison (`Save Base` & `Compare`)** — Snapshot any baseline assignment as **Base (A)**, apply tolls or network changes, re-run UE as **Current (B)**, and inspect Network-Wide KPIs (demand, VKT, total travel time, congested links, max V/C, car toll revenue), Focus Subset ("City Center") KPIs, link-by-link tables, OD difference matrices (`Δ T_ij`, `Δ tGen`), and CSV exports.
- **Multi-User Safe (Browser-Session State)** — Every browser tab keeps its own overrides, tolls, skim matrices, UE results, and saved Base scenario in memory without modifying the server's baseline data files.

---

## Mathematical Formulation

### 1. Generalized Link Travel Time & Wardrop User Equilibrium

Each directed road link $a \in A$ uses a BPR volume-delay function combined with a monetary toll $p_a \ge 0$ (SEK) converted to minutes via a global Value of Time $\mathrm{VoT}$ (SEK/h, default `120 SEK/h`):

```math
t_a^{\mathrm{phys}}(v_a) = t_a^0 \left[ 1 + \alpha_a \left( \frac{v_a}{c \cdot \mathrm{cap}_a} \right)^{\beta_a} \right] \qquad [\mathrm{min}]
```

```math
t_a^{\mathrm{gen}}(v_a) = t_a^{\mathrm{phys}}(v_a) + \frac{60}{\mathrm{VoT}} \cdot p_a \qquad [\mathrm{min}]
```

where $t_a^0$ is free-flow travel time, $\mathrm{cap}_a$ is hourly link capacity, $c$ is the capacity scaling factor, $(\alpha_a, \beta_a)$ are the link BPR parameters, and $v_a = v_a^{\mathrm{car}} + v_a^{\mathrm{bg}}$ is total link load (car flow plus optional fixed background truck PCU flow).

For a given OD car demand matrix $T$, the inner solver minimizes the Beckmann User Equilibrium objective over feasible path flows (including intersection turn delays $t_k^{\mathrm{turn}}$ and zone connector access/egress times $t_r^{\mathrm{conn}}$):

```math
\min_{v} \quad Z(v) = \sum_{a \in A} \int_{0}^{v_a} t_a^{\mathrm{gen}}(u)\,du + \sum_{k} t_k^{\mathrm{turn}} v_k^{\mathrm{turn}} + \sum_{r} t_r^{\mathrm{conn}} v_r^{\mathrm{conn}}
```

using **Frank–Wolfe** with Dijkstra all-or-nothing subproblems, exact Beckmann Lower Bound (LB) relative-gap stopping criterion $\mathrm{RelErr} = (\mathrm{UB} - \mathrm{LB}) / |\mathrm{LB}|$, and **Armijo backtracking line search** ($\sigma = 0.1$, $\beta = 0.5$).

---

### 2. Elastic Car Demand — Binary Logit Model (Equation 1)

When **Elastic demand** is enabled, interzonal car demand $T_{ij}$ between origin zone $i$ and destination zone $j$ responds to changes in generalized car travel time via a binary Logit mode-choice model comparing car against the best non-car alternative mode:

```math
T_{ij} = \frac{T_{ij}^{\max}}{1 + \exp\left(\theta \cdot \left(c_{ij}^{\mathrm{car}} - c_{ij}^{\mathrm{alt}}\right)\right)}
```

where:
- $T_{ij}^{\max}$ is the total potential travel demand (car + alternative mode) for OD pair $(i, j)$ — **not** loaded from a separate CSV file, but computed dynamically per OD pair from the selected base matrix via the pivot calibration in Step 3 (Equation 2),
- $\theta > 0$ is the Logit cost-sensitivity parameter (default $\theta = 0.05$ min⁻¹),
- $c_{ij}^{\mathrm{car}}$ is the equilibrium shortest-path **generalized car travel time** skim (`tGen`, in minutes) from the inner UE assignment (sum of congested BPR link times, toll equivalents $\frac{60}{\mathrm{VoT}} p_a$, turn delays, and zone connectors),
- $c_{ij}^{\mathrm{alt}}$ is the fixed **alternative-mode travel time** (in minutes), taken as the faster of bicycle (`TT_Cykel`) and public transport (`IVT + OWT + TWT + WKT + ACT + EGT`) from the model's skim matrices:

```math
c_{ij}^{\mathrm{alt}} = \min\left(c_{ij}^{\mathrm{bike}},\quad c_{ij}^{\mathrm{PuT}}\right)
```

---

### 3. Pivot-Calibrated Potential Demand (Equation 2)

To ensure that the elastic model is **exact at the untolled base scenario for any chosen value of $\theta$** (avoiding artificial demand jumps when $\theta$ is varied), TollTool uses a **pivot-point calibration** of $T_{ij}^{\max}$.

First, the untolled baseline User Equilibrium (with $p_a = 0$ on all links and base OD demand $T_{ij}^{0}$) is solved once and cached in memory to obtain the baseline car travel-time skim $c_{ij}^{\mathrm{car},0}$. At the active sensitivity parameter $\theta$, the implied baseline car mode share $P_{ij}^{0}(\theta)$ and pivot-calibrated potential demand $T_{ij}^{\max}(\theta)$ are computed as:

```math
P_{ij}^{0}(\theta) = \frac{1}{1 + \exp\left(\theta \cdot \left(c_{ij}^{\mathrm{car},0} - c_{ij}^{\mathrm{alt}}\right)\right)}, \qquad T_{ij}^{\max}(\theta) = \frac{T_{ij}^{0}}{P_{ij}^{0}(\theta)}
```

Substituting Equation (2) into Equation (1) gives the equivalent **pivot-point Logit update**:

```math
T_{ij} = T_{ij}^{0} \cdot \frac{1 + \exp\left(\theta \cdot \left(c_{ij}^{\mathrm{car},0} - c_{ij}^{\mathrm{alt}}\right)\right)}{1 + \exp\left(\theta \cdot \left(c_{ij}^{\mathrm{car}} - c_{ij}^{\mathrm{alt}}\right)\right)}
```

Key properties and implementation details:
- **No external potential-demand matrix required:** $T_{ij}^{\max}(\theta)$ is computed in RAM for every active interzonal OD pair ($i \ne j$ with $T_{ij}^{0} > 0$), while zero-demand and intrazonal cells ($T_{ij}^{0} = 0$ or $i = j$) are kept at $T_{ij}^{\max} = 0$ (with $\theta(c^{\mathrm{car},0} - c^{\mathrm{alt}})$ clipped to $[-50, 50]$ and $P_{ij}^{0} \ge 10^{-6}$ for numerical safety). For example, on `301. TotBil_FM` at $\theta = 0.05$, base car demand of 13,584.2 trips (60.43% implied car share) corresponds to $\sum_{i,j} T_{ij}^{\max} \approx 22,479$ potential trips.
- **Zero-toll consistency:** When all tolls are zero ($p_a = 0$) and network parameters are unchanged, $c_{ij}^{\mathrm{car}} = c_{ij}^{\mathrm{car},0}$, so $T_{ij} = T_{ij}^{0}$ identically (0.00% demand drift) for **any** $\theta > 0$ and the outer loop converges in 1 iteration.
- **Transparent sensitivity:** Increasing $\theta$ makes car demand strictly more elastic to toll or congestion increases $\Delta c_{ij}^{\mathrm{car}} = c_{ij}^{\mathrm{car}} - c_{ij}^{\mathrm{car},0}$, with demand shifting more strongly on OD pairs where the alternative mode is competitive ($c_{ij}^{\mathrm{alt}} \approx c_{ij}^{\mathrm{car},0}$).

---

### 4. Outer Fixed-Point Iteration (MSA Damping)

Combined demand-assignment equilibrium is solved via an outer fixed-point loop ($m = 1, 2, \dots, M_{\max}$):

1. Start from $T^{(1)} = T^{0}$.
2. Solve the inner Frank–Wolfe Wardrop UE for $T^{(m)}$ to obtain equilibrium generalized link times $t^{\mathrm{gen},(m)}$ and shortest-path OD skims $c^{\mathrm{car},(m)}$.
3. Evaluate target demand $\hat{T}^{(m)}$ using Equation (1) with the pivot-calibrated $T^{\max}(\theta)$ from Equation (2).
4. Stop when both the relative $L_1$ demand gap and maximum OD cell change satisfy the stopping criteria below; otherwise apply the damped Method of Successive Averages (MSA) update and repeat.

**Stopping criteria:**

```math
\frac{\|\hat{T}^{(m)} - T^{(m)}\|_1}{\|T^{(m)}\|_1} \le 10^{-3} \qquad \mathrm{and} \qquad \max_{i,j} \left|\hat{T}_{ij}^{(m)} - T_{ij}^{(m)}\right| \le 0.1
```

**Damped MSA demand update:**

```math
T^{(m+1)} = (1 - \lambda_m) T^{(m)} + \lambda_m \hat{T}^{(m)}, \qquad \lambda_1 = 1, \quad \lambda_m = \frac{1}{1 + 0.5(m - 1)} \quad (m \ge 2)
```

---

## Quick Start (Local Development)

### Prerequisites
- Python 3.10+ (tested on Python 3.10 on Ubuntu and Python 3.12 on Windows)

### Installation & Run

```bash
pip install -r requirements.txt
python app.py output2026
```

Open **http://127.0.0.1:5050** in your browser.

### Note on Model Data
Because the network files and origin–destination demand/skim matrices cannot be distributed publicly, the entire `output/` and `output2026/` directories are excluded via `.gitignore`. To run the application locally, place your extracted model CSVs, `zone_polygons.geojson`, and `matrices/` folder inside `output2026/` (or extract them from a PTV Visum `.ver` file using `extract_ver24.py`).

### Production Deployment
For Ubuntu + Gunicorn + Nginx deployment instructions (including live SSE/NDJSON streaming configuration), see [README_WEBAPP.md](README_WEBAPP.md).

---

## Repository Structure

```text
├── app.py                        # Flask REST API, streaming UE endpoints & static file serving
├── ue_solver.py                  # Wardrop UE (Frank–Wolfe + Armijo), OD skims & elastic Logit solver
├── templates/index.html          # Desktop-style web UI layout and modal dialogs
├── static/app.js                 # MapLibre GL JS viewer, Links/Matrices/UE/Compare workflows
├── static/style.css              # Responsive layout & engineering theme
├── docs/images/                  # Screenshots for documentation
├── requirements.txt              # Python dependencies (flask, pyproj, numpy, scipy, gunicorn)
├── README.md                     # Project overview & mathematical documentation
└── README_WEBAPP.md              # Ubuntu / Gunicorn / Nginx deployment guide
```
*(Local data folders `output/`, `output2026/`, and `.env` are gitignored.)*

---

## Author & Contact

**Clas Rydergren** — Linköping University  
- Email: [clas.rydergren@liu.se](mailto:clas.rydergren@liu.se)  
- Homepage / CV: [https://www.itn.liu.se/~clary35/](https://www.itn.liu.se/~clary35/)
