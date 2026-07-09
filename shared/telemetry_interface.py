"""Shared telemetry schema helpers for the simulator and dashboard bridge."""

from __future__ import annotations

import json
from typing import Any, Dict

from shared.project_config import ProjectConfigurationError, load_project_config, require_existing_path

CONFIG = load_project_config()
SCHEMA_PATH = require_existing_path(CONFIG.telemetry_schema, "telemetry schema")

try:
    with SCHEMA_PATH.open("r", encoding="utf-8") as schema_file:
        SCHEMA = json.load(schema_file)
except json.JSONDecodeError as error:
    raise ProjectConfigurationError(f"Invalid telemetry schema JSON at {SCHEMA_PATH}: {error}") from error
except OSError as error:
    raise ProjectConfigurationError(f"Unable to read telemetry schema at {SCHEMA_PATH}: {error}") from error

TELEMETRY_FIELDS: Dict[str, str] = {
    field["name"]: field["type"] for field in SCHEMA.get("telemetryFields", [])
}
VALID_MESSAGE_TYPES = set(SCHEMA.get("messageTypes", []))
VALID_ROLES = set(SCHEMA.get("roles", []))


def is_valid_field(value: Any, expected_type: str) -> bool:
    """Validate a single field value against the shared schema type."""

    if expected_type == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected_type == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if expected_type == "string":
        return isinstance(value, str)
    return False


def validate_telemetry_packet(packet: Any) -> bool:
    """Ensure a telemetry packet contains the expected schema fields."""

    if not isinstance(packet, dict):
        return False

    for field_name, field_type in TELEMETRY_FIELDS.items():
        if field_name not in packet or not is_valid_field(packet[field_name], field_type):
            return False

    return True


def validate_message_structure(message: Any) -> bool:
    """Validate the envelope for register and telemetry messages."""

    if not isinstance(message, dict):
        return False

    message_type = message.get("type")
    if message_type not in VALID_MESSAGE_TYPES:
        return False

    if message_type == "register":
        role = message.get("role")
        return isinstance(role, str) and role in VALID_ROLES

    if message_type == "telemetry":
        return validate_telemetry_packet(message.get("packet"))

    return True
