# Well Simulator

A decision tool for oil wells lifted by electrical submersible pumps (ESPs). It
finds the pump speed and tubing pressure that produce the most oil, or the most
money, without breaking any operating limit. An engineer can then explore the
options on an interactive map and approve or reject the recommendation.

All wells and readings are synthetic. Nothing is connected to real equipment.

## Run it

Requires Python 3.12 or newer. From this folder, in PowerShell:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
streamlit run app.py
```

Node.js is not needed to run the app, because the built React files are included.

## How it works

1. **Data:** `SyntheticWellSource` creates 20 repeatable wells.
2. **Physics:** for a given pump speed and tubing pressure, the model finds the
   intake pressure at which the reservoir supplies exactly what the pump lifts.
3. **Optimization:** every combination of settings is calculated. Those that
   break a limit are discarded, and the best of the rest is recommended. When
   maximizing oil, near-ties go to the setting that uses the least motor power.
4. **Interface:** Streamlit draws the page. The contour map is a React component
   because it needs smooth dragging, which built-in Streamlit widgets lack.

While the user drags, the map estimates results in the browser from the grid
Python already sent. When they let go, Python calculates the exact result. The
physics therefore exists only in Python, and dragging never waits on the server.

## Project layout

| Path | Purpose |
| --- | --- |
| `app.py` | Page layout and user input |
| `well_simulator/models.py` | Data structures shared by all modules |
| `well_simulator/physics.py` | Reservoir, pump, gas, and tubing calculations |
| `well_simulator/optimizer.py` | Operating limits and recommendations |
| `well_simulator/data_sources.py` | Data source interface and synthetic wells |
| `well_simulator/operating_map/` | Contour map: Python wrapper and React source |
| `tests/` | Python tests |

## Use real data

Write a class with the two methods in `WellDataSource`
(`well_simulator/data_sources.py`), then assign it to `DATA_SOURCE` in `app.py`.
Nothing else needs to change.

## Develop

```powershell
pip install -r requirements-dev.txt
pytest
ruff check .
ruff format .
```

To change the map, edit the files in `frontend/src` and rebuild:

```powershell
cd well_simulator\operating_map\frontend
npm install
npm test
npm run build
```

Restart Streamlit afterward to load the new build.

## Model limitations

The model shows realistic trends but is not suitable for real operating decisions.

- It describes steady operation only, not startup, shutdown, or gas slugging.
- The pump is assumed to sit at the producing depth, so intake pressure equals
  the pressure at the bottom of the well.
- Gas does not lighten the fluid column in the tubing, so the lift required is
  overstated.
- Dissolved gas varies linearly with pressure, and temperatures are constant.
- The pump curve, efficiency, gas, and friction coefficients are illustrative,
  not taken from a manufacturer.
- The gas limits are fixed thresholds chosen for this demonstration.

## Next steps

- Connect a public data source.
- Add a machine learning model that corrects the physics model's errors, and
  measure whether it beats physics alone.
- Save decisions to a database instead of the browser session.
# oil-well-simulator
