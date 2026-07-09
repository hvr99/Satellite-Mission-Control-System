"""Validate local setup for the integrated satellite telemetry workspace."""

from __future__ import annotations

import importlib.util
import json
import socket
import sys
import tempfile
from pathlib import Path
from typing import List

from shared.project_config import ProjectConfigurationError, load_project_config


def check_path_exists(path: Path, description: str, errors: List[str]) -> None:
    if not path.exists():
        errors.append(f"Missing {description}: {path}")


def check_writable_directory(path: Path, description: str, errors: List[str]) -> None:
    if not path.exists():
        errors.append(f"Cannot check writability; missing {description}: {path}")
        return

    try:
        with tempfile.NamedTemporaryFile(dir=path, prefix=".setup-check-", delete=True):
            pass
    except OSError as error:
        errors.append(f"{description} is not writable: {path} ({error})")


def check_dependency(module_name: str, errors: List[str]) -> None:
    if importlib.util.find_spec(module_name) is None:
        errors.append(f"Missing Python dependency '{module_name}'. Install requirements from the root requirements.txt file.")


def check_port_available(host: str, port: int, label: str, errors: List[str]) -> None:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            probe.bind((host, port))
    except OSError as error:
        errors.append(f"{label} port {host}:{port} is not available ({error}). Stop the process using it or update config.yaml.")


def check_schema(schema_path: Path, errors: List[str]) -> None:
    if not schema_path.exists():
        errors.append(f"Missing telemetry schema: {schema_path}")
        return

    try:
        schema = json.loads(schema_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        errors.append(f"Invalid telemetry schema JSON: {schema_path} ({error})")
        return
    except OSError as error:
        errors.append(f"Unable to read telemetry schema: {schema_path} ({error})")
        return

    for key in ("messageTypes", "roles", "telemetryFields"):
        if key not in schema:
            errors.append(f"Telemetry schema is missing '{key}': {schema_path}")


def main() -> int:
    errors: List[str] = []

    try:
        config = load_project_config()
    except ProjectConfigurationError as error:
        print(f"Setup check failed:\n- {error}")
        return 1

    check_path_exists(config.simulator_dir, "simulator folder", errors)
    check_path_exists(config.dashboard_dir, "dashboard folder", errors)
    check_path_exists(config.root / "websocket" / "communication_server.py", "WebSocket server", errors)
    check_path_exists(config.root / "scripts" / "start_integrated_system.py", "integrated launcher", errors)
    check_path_exists(config.simulator_dir / "main.py", "simulator entry point", errors)
    check_path_exists(config.dashboard_dir / "index.html", "dashboard HTML", errors)
    check_path_exists(config.dashboard_dir / "script.js", "dashboard JavaScript", errors)
    check_schema(config.telemetry_schema, errors)

    check_writable_directory(config.simulator_dir, "simulator folder", errors)
    check_writable_directory(config.root, "project root", errors)

    for dependency in ("numpy", "scipy", "matplotlib", "pandas", "websockets"):
        check_dependency(dependency, errors)

    if not (1 <= config.network.websocket_port <= 65535):
        errors.append(f"Invalid websocket port in config.yaml: {config.network.websocket_port}")

    if not (1 <= config.network.dashboard_port <= 65535):
        errors.append(f"Invalid dashboard port in config.yaml: {config.network.dashboard_port}")

    check_port_available(config.network.host, config.network.websocket_port, "WebSocket", errors)
    check_port_available(config.network.host, config.network.dashboard_port, "dashboard", errors)

    if errors:
        print("Setup check failed:")
        for error in errors:
            print(f"- {error}")
        return 1

    print("Setup check passed. The integrated workspace is ready to run.")
    print(f"WebSocket URL: {config.websocket_url}")
    print(f"Dashboard URL: {config.dashboard_url}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except ProjectConfigurationError as error:
        print(f"Setup check failed:\n- {error}")
        raise SystemExit(1)
    except KeyboardInterrupt:
        print("Setup check interrupted.")
        raise SystemExit(1)
