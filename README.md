# Satellite Telemetry Dashboard

Integrated satellite mission control workspace with a Python attitude simulator, a WebSocket telemetry bridge, and a browser-based real-time telemetry dashboard.

## Features

- Satellite attitude simulation with quaternion dynamics and PD control.
- Real-time telemetry packet publishing from the simulator.
- WebSocket bridge for simulator-to-dashboard telemetry streaming.
- Browser dashboard with telemetry cards, charts, map, camera controls, serial controls, and CSV export.
- Shared telemetry schema validation across Python services and the dashboard.
- Setup validation script for paths, dependencies, configuration, and ports.

## Prerequisites

- Python 3.10 or newer
- Chrome or Edge for Web Serial dashboard features
- Network access for dashboard CDN assets and map tiles

## Installation

```bash
python -m venv .venv
.venv\\Scripts\\activate
pip install -r requirements.txt
```

## Setup Verification

```bash
python setup_check.py
```

The check verifies required folders, configuration, telemetry schema, Python dependencies, and local ports.

## Launch

Start the integrated simulator, dashboard server, and WebSocket bridge:

```bash
python scripts/start_integrated_system.py
```

Then open:

```text
http://127.0.0.1:8000/dashboard/index.html
```

The WebSocket bridge runs at:

```text
ws://127.0.0.1:8765
```

## Project Structure

```text
dashboard/   Browser telemetry dashboard
simulator/   Satellite attitude simulator and telemetry publisher
shared/      Shared configuration and telemetry schema helpers
websocket/   Telemetry WebSocket bridge
scripts/     Launch scripts
config/      Runtime configuration and telemetry schema
tests/       Test location for future automated coverage
```

## Configuration

Runtime paths and ports are defined in `config/config.yaml`. The shared telemetry message contract is defined in `config/telemetry_interface.json`.

## Troubleshooting

- If `setup_check.py` reports missing dependencies, run `pip install -r requirements.txt`.
- If a port is unavailable, stop the process using it or update `config/config.yaml`.
- Camera and Web Serial APIs require localhost or HTTPS and a supported browser.
- If dashboard charts or maps do not load, confirm the browser can reach the CDN and map tile providers.

## Contributing

Keep generated simulator outputs out of version control. Run `python setup_check.py` before committing changes.
