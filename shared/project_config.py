"""Shared project configuration and path helpers."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict


class ProjectConfigurationError(RuntimeError):
    """Raised when required project configuration is missing or invalid."""


@dataclass(frozen=True)
class NetworkConfig:
    host: str
    websocket_port: int
    dashboard_port: int


@dataclass(frozen=True)
class TelemetryConfig:
    realtime_interval_seconds: float


@dataclass(frozen=True)
class ProjectConfig:
    root: Path
    simulator_dir: Path
    dashboard_dir: Path
    telemetry_schema: Path
    network: NetworkConfig
    telemetry: TelemetryConfig

    @property
    def websocket_url(self) -> str:
        return f"ws://{self.network.host}:{self.network.websocket_port}"

    @property
    def dashboard_url(self) -> str:
        dashboard_name = self.dashboard_dir.name.replace(" ", "%20")
        return f"http://{self.network.host}:{self.network.dashboard_port}/{dashboard_name}/index.html"


def project_root() -> Path:
    return Path(__file__).resolve().parents[1]


def _parse_scalar(value: str) -> Any:
    value = value.strip()
    if value == "":
        return ""
    try:
        if "." in value:
            return float(value)
        return int(value)
    except ValueError:
        return value


def _load_simple_yaml(path: Path) -> Dict[str, Any]:
    if not path.exists():
        raise ProjectConfigurationError(
            f"Missing configuration file: {path}\n"
            "Create config.yaml in the project root or restore it from the repository."
        )

    data: Dict[str, Any] = {}
    current_section: Dict[str, Any] | None = None

    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError as error:
        raise ProjectConfigurationError(f"Unable to read configuration file {path}: {error}") from error

    for line_number, raw_line in enumerate(lines, start=1):
        line = raw_line.split("#", 1)[0].rstrip()
        if not line:
            continue

        if not line.startswith(" "):
            if not line.endswith(":"):
                raise ProjectConfigurationError(f"Invalid config.yaml line {line_number}: expected a section ending with ':'.")
            section_name = line[:-1].strip().lstrip("\ufeff")
            current_section = {}
            data[section_name] = current_section
            continue

        if current_section is None or ":" not in line:
            raise ProjectConfigurationError(f"Invalid config.yaml line {line_number}: expected 'key: value'.")

        key, value = line.strip().split(":", 1)
        current_section[key.strip()] = _parse_scalar(value)

    return data


def _required_section(raw_config: Dict[str, Any], section: str) -> Dict[str, Any]:
    value = raw_config.get(section)
    if not isinstance(value, dict):
        raise ProjectConfigurationError(f"config.yaml is missing the '{section}' section.")
    return value


def _required_value(section: Dict[str, Any], key: str, section_name: str) -> Any:
    if key not in section:
        raise ProjectConfigurationError(f"config.yaml is missing '{section_name}.{key}'.")
    return section[key]


def load_project_config() -> ProjectConfig:
    root = project_root()
    config_path = root / "config" / "config.yaml"
    raw_config = _load_simple_yaml(config_path)

    paths = _required_section(raw_config, "paths")
    network = _required_section(raw_config, "network")
    telemetry = _required_section(raw_config, "telemetry")

    simulator_dir = root / str(_required_value(paths, "simulator_dir", "paths"))
    dashboard_dir = root / str(_required_value(paths, "dashboard_dir", "paths"))
    telemetry_schema = root / str(_required_value(paths, "telemetry_schema", "paths"))

    return ProjectConfig(
        root=root,
        simulator_dir=simulator_dir,
        dashboard_dir=dashboard_dir,
        telemetry_schema=telemetry_schema,
        network=NetworkConfig(
            host=str(_required_value(network, "host", "network")),
            websocket_port=int(_required_value(network, "websocket_port", "network")),
            dashboard_port=int(_required_value(network, "dashboard_port", "network")),
        ),
        telemetry=TelemetryConfig(
            realtime_interval_seconds=float(_required_value(telemetry, "realtime_interval_seconds", "telemetry")),
        ),
    )


def require_existing_path(path: Path, description: str) -> Path:
    if not path.exists():
        raise ProjectConfigurationError(
            f"Missing {description}: {path}\n"
            "Run 'python setup_check.py' from the project root for setup guidance."
        )
    return path
