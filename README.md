# LEA — Learning & Engineering Assistant

This repository contains the LEA UAV simulation (root `app.py`) and the LEA Engineering Assistant (`jarvis/app.py`).

## UAV platform

```bash
pip install -r requirements.txt
streamlit run app.py
```

## LEA assistant

```bash
pip install -r requirements.txt
streamlit run jarvis/app.py
```

Streamlit Cloud: select this repository, branch `jarvis-development`, and entrypoint `jarvis/app.py`.

The UAV platform is an experimental simulation, not certified flight-control software. LEA's learning system stores approved evidence and memories; it does not autonomously retrain model weights. Streamlit Cloud local storage may be ephemeral. The SolidWorks bridge requires a separately running Windows agent.

See `jarvis/README.md` for setup, deployment and security notes.
