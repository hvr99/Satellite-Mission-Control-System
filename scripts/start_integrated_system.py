"""Start the integrated simulator, dashboard server, and telemetry bridge."""

from __future__ import annotations

import os
import asyncio
import json
import subprocess
import sys
import time
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
if str(REPOSITORY_ROOT) not in sys.path:
    sys.path.insert(0, str(REPOSITORY_ROOT))

import websockets

from shared.project_config import ProjectConfigurationError, load_project_config, require_existing_path


def start_process(command: list[str], cwd: Path, env: dict[str, str] | None = None) -> subprocess.Popen:
    return subprocess.Popen(command, cwd=cwd, env=env)


def is_port_open(host: str, port: int) -> bool:
    import socket

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.settimeout(1.0)
        return probe.connect_ex((host, port)) == 0


def wait_for_port(host: str, port: int, timeout_seconds: float) -> bool:
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        if is_port_open(host, port):
            return True
        time.sleep(0.2)
    return False


async def check_websocket_registration(websocket_url: str) -> tuple[bool, str]:
    try:
        async with websockets.connect(websocket_url) as websocket:
            await websocket.send(json.dumps({"type": "register", "role": "dashboard"}))
            response = json.loads(await asyncio.wait_for(websocket.recv(), timeout=5.0))
            if response.get("type") != "ack":
                return False, f"unexpected registration response: {response}"
            return True, "ok"
    except Exception as error:
        return False, str(error)


def main() -> int:
    try:
        config = load_project_config()
        require_existing_path(config.simulator_dir, "simulator folder")
        require_existing_path(config.dashboard_dir, "dashboard folder")
        require_existing_path(config.root / "websocket" / "communication_server.py", "WebSocket server")
        require_existing_path(config.simulator_dir / "main.py", "simulator entry point")
    except ProjectConfigurationError as error:
        print(error)
        return 1

    simulator_env = os.environ.copy()
    simulator_env["PYTHONPATH"] = os.pathsep.join(
        [
            str(config.root),
            str(config.simulator_dir),
            simulator_env.get("PYTHONPATH", ""),
        ]
    )

    processes = [
        start_process([sys.executable, "-m", "websocket.communication_server"], config.root),
        start_process([sys.executable, "-m", "http.server", str(config.network.dashboard_port)], config.root),
    ]

    try:
        if not wait_for_port(config.network.host, config.network.websocket_port, 10.0):
            print(f"WebSocket server failed to accept connections on {config.websocket_url}.")
            return 1

        websocket_ok, websocket_reason = asyncio.run(check_websocket_registration(config.websocket_url))
        if not websocket_ok:
            print(f"WebSocket server failed registration health check: {websocket_reason}")
            return 1

        if not wait_for_port(config.network.host, config.network.dashboard_port, 10.0):
            print(f"Dashboard server failed to accept connections on port {config.network.dashboard_port}.")
            return 1

        processes.append(start_process([sys.executable, "main.py"], config.simulator_dir, simulator_env))
        time.sleep(2.0)

        for name, process in [
            ("WebSocket server", processes[0]),
            ("dashboard server", processes[1]),
            ("simulator", processes[2]),
        ]:
            if process.poll() is not None:
                print(f"{name} failed to start. Exit code: {process.returncode}")
                return process.returncode or 1

        if not wait_for_port(config.network.host, config.network.websocket_port, 2.0):
            print(f"WebSocket server is not healthy at {config.websocket_url}.")
            return 1

        print(f"Dashboard: {config.dashboard_url}")
        print(f"WebSocket: {config.websocket_url}")
        print("Press Ctrl+C to stop the integrated system.")

        while any(process.poll() is None for process in processes):
            time.sleep(1.0)

        return max((process.returncode or 0) for process in processes)
    except KeyboardInterrupt:
        return 0
    finally:
        for process in processes:
            if process.poll() is None:
                process.terminate()

        for process in processes:
            try:
                process.wait(timeout=5.0)
            except subprocess.TimeoutExpired:
                process.kill()


if __name__ == "__main__":
    raise SystemExit(main())
