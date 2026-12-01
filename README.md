# Shelter Wi-Fi Planner

CS441 final project. Compare greedy search and simulated annealing while choosing
normal AP power settings and restoring critical service after one AP fails.

## Run

Use Python 3.11 or newer. In this folder, run:

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run app.py
```

Open the local address printed by Streamlit. If the environment already exists,
skip its creation and installation.

## Demonstration cases

Keep the default seed 441 and 300 proposed changes for the main comparison.

- **Toy shelter:** 3 APs and 4 devices. Both planners use 8 Wh normally. Fail
  AP1 from the Greedy normal plan: both recovery methods serve 2/2 critical
  devices at 7 W.
- **Larger shelter:** 5 APs and 10 devices. Both planners use 7 Wh normally.
  Fail AP3 from the Greedy normal plan: greedy serves 5/5 critical devices at
  10 W, while annealing serves 5/5 at 8 W. Greedy keeps an earlier AP1 increase
  that is no longer needed after AP2 reaches medium.
- **Short-search example:** choose Toy shelter, seed 441, and a limit of 5 or
  10 changes. Run planning, keep Greedy, and fail AP1. Greedy uses 7 W while
  the shorter annealing search returns 9 W.

## Model

Every functioning AP stays on. Every device needs service normally. After one AP
fails, critical devices are required and other devices may lose service.
Recovery can raise surviving settings, but not lower them below their normal
watts. Devices do not move, and failures are tested separately.

The JSON files contain synthetic watts, usable Mbps capacity, and explicit
coverage lists. Map coordinates do not calculate radio coverage. Normal energy
uses a one-hour comparison; recovery compares surviving watts. This is a
simulation, without real Wi-Fi control or reconnection-time measurements.

## Files

```text
app.py                  Streamlit controls, comparisons, and result tables
planner/models.py       Shared inputs and results
planner/scenarios.py    JSON loading and input checks
planner/simulation.py   Device assignments and electrical power
planner/search.py       Greedy and annealing for planning and recovery
planner/visuals.py      Maps, comparison bars, and search progress
data/                   The two demonstration shelters
requirements.txt        UI and plotting dependencies
```

The search loops use Python's standard library. JSON reads the shelter files;
`os` locates them; dataclasses group related values; math/random support
annealing. No database, separate server, or optimization package is required.

## Research credit

The annealing implementation follows Kirkpatrick, Gelatt, and Vecchi (1983),
*Optimization by simulated annealing*, https://doi.org/10.1126/science.220.4598.671.
Chin (2011), *A green scheduler for enterprise WLANs*,
https://doi.org/10.1109/ATNAC.2011.6096630, provides related energy-aware WLAN
work. Our all-on power-setting and recovery rules are project-specific.
The separate project report contains the full literature review and references.
