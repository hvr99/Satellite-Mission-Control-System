"""Telemetry logging and text summary utilities."""

from __future__ import annotations

import asyncio
import json
import queue
import sys
import threading
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

import numpy as np
import pandas as pd
import websockets

from attitude_kinematics import quaternion_to_euler

WORKSPACE_ROOT = Path(__file__).resolve().parents[1]
if not (WORKSPACE_ROOT / "shared" / "project_config.py").exists():
    raise RuntimeError(
        f"Missing project root utilities at {WORKSPACE_ROOT}.\n"
        "Run the simulator from a fresh clone that includes shared/project_config.py, or use 'python scripts/start_integrated_system.py'."
    )

if str(WORKSPACE_ROOT) not in sys.path:
    sys.path.append(str(WORKSPACE_ROOT))

from shared.project_config import load_project_config
from shared.telemetry_interface import validate_telemetry_packet

DEFAULT_TELEMETRY_SERVER_URL = load_project_config().websocket_url


def _torque_history_as_time_major(torques: np.ndarray) -> np.ndarray:
    """Convert torque history to ``(N, 3)`` layout."""

    torques = np.asarray(torques, dtype=float)
    if torques.shape[1] == 3:
        return torques
    if torques.shape[0] == 3:
        return torques.T
    raise ValueError("Torque history must have shape (N, 3) or (3, N).")


def log_telemetry(
    t: np.ndarray,
    states: np.ndarray,
    torques: np.ndarray,
    filename: str = "telemetry.csv",
) -> pd.DataFrame:
    """Log simulation telemetry to a CSV file.

    Parameters
    ----------
    t : numpy.ndarray
        Time history in seconds.
    states : numpy.ndarray
        State history with shape ``(7, N)``.
    torques : numpy.ndarray
        Torque history with shape ``(N, 3)`` or ``(3, N)`` in N.m.
    filename : str, optional
        Output CSV filename.

    Returns
    -------
    pandas.DataFrame
        Telemetry dataframe saved to disk.
    """

    states = np.asarray(states, dtype=float)
    torque_history = _torque_history_as_time_major(torques)
    euler_deg = np.rad2deg(np.array([quaternion_to_euler(states[:4, index]) for index in range(states.shape[1])]))

    dataframe = pd.DataFrame(
        {
            "time": np.asarray(t, dtype=float),
            "roll_deg": euler_deg[:, 0],
            "pitch_deg": euler_deg[:, 1],
            "yaw_deg": euler_deg[:, 2],
            "q0": states[0, :],
            "q1": states[1, :],
            "q2": states[2, :],
            "q3": states[3, :],
            "wx": states[4, :],
            "wy": states[5, :],
            "wz": states[6, :],
            "Tx": torque_history[:, 0],
            "Ty": torque_history[:, 1],
            "Tz": torque_history[:, 2],
        }
    )

    dataframe.to_csv(filename, index=False, float_format="%.2f")
    return dataframe


def build_shared_telemetry_packets(
    t: np.ndarray,
    states: np.ndarray,
    initial_packet_id: int = 100,
) -> List[Dict[str, Any]]:
    """Convert simulator state history into the shared telemetry packet model."""

    states = np.asarray(states, dtype=float)
    elapsed_seconds = np.asarray(t, dtype=float)
    start_time = datetime.now().replace(microsecond=0)
    max_time = max(float(elapsed_seconds[-1]), 1.0)
    packets: List[Dict[str, Any]] = []

    for index, sim_time in enumerate(elapsed_seconds):
        packets.append(
            build_shared_telemetry_packet(
                sample_time=float(sim_time),
                state=states[:, index],
                sample_index=index,
                start_time=start_time,
                duration_seconds=max_time,
                initial_packet_id=initial_packet_id,
            )
        )

    return packets


def build_shared_telemetry_packet(
    sample_time: float,
    state: np.ndarray,
    sample_index: int,
    start_time: datetime,
    duration_seconds: float,
    initial_packet_id: int = 100,
) -> Dict[str, Any]:
    """Convert a single simulator sample into the shared telemetry packet model."""

    euler_deg = np.rad2deg(quaternion_to_euler(np.asarray(state, dtype=float)[:4]))
    max_time = max(float(duration_seconds), 1.0)
    progress = min(max(float(sample_time) / max_time, 0.0), 1.0)
    altitude = max(0.0, 450.0 * (1.0 - progress))

    packet = {
        "packetId": initial_packet_id + sample_index + 1,
        "timestamp": (start_time + timedelta(seconds=float(sample_time))).strftime("%H:%M:%S"),
        "altitude": float(altitude),
        "pressure": float(1013.25 - altitude * 0.11),
        "temperature": float(28.0 + 2.0 * np.sin(float(sample_time) / 35.0)),
        "descentRate": float(450.0 / max_time),
        "voltage": float(max(7.2, 8.2 - 0.6 * progress)),
        "latitude": float(17.3850 + 0.003 * progress),
        "longitude": float(78.4867 + 0.003 * np.sin(float(sample_time) / 90.0)),
        "gpsStatus": 1,
        "roll": float(euler_deg[0]),
        "pitch": float(euler_deg[1]),
        "yaw": float(euler_deg[2] % 360.0),
        "payloadSeparated": int(progress >= 0.55),
        "parachuteStatus": int(altitude < 80.0),
    }

    if not validate_telemetry_packet(packet):
        raise ValueError(f"Generated telemetry packet does not match shared schema at sample {sample_index}")

    return packet


class RealtimeTelemetryPublisher:
    """Publish telemetry samples as the simulator produces them."""

    def __init__(
        self,
        duration_seconds: float,
        server_url: str = DEFAULT_TELEMETRY_SERVER_URL,
        publish_interval: float = 0.0,
    ) -> None:
        self.duration_seconds = duration_seconds
        self.server_url = server_url
        self.publish_interval = publish_interval
        self.start_time = datetime.now().replace(microsecond=0)
        self._queue: queue.Queue[Optional[Dict[str, Any]]] = queue.Queue(maxsize=1)
        self._thread: Optional[threading.Thread] = None
        self._error: Optional[BaseException] = None
        self.sent_count = 0

    def __enter__(self) -> "RealtimeTelemetryPublisher":
        self._thread = threading.Thread(target=self._run, name="telemetry-publisher", daemon=True)
        self._thread.start()
        return self

    def __exit__(self, exc_type, exc_value, traceback) -> None:
        self.close()

    def publish_sample(self, sample_time: float, state: np.ndarray, sample_index: int) -> None:
        if self._error is not None:
            raise RuntimeError(f"Telemetry streaming failed: {self._error}") from self._error

        packet = build_shared_telemetry_packet(
            sample_time=sample_time,
            state=state,
            sample_index=sample_index,
            start_time=self.start_time,
            duration_seconds=self.duration_seconds,
        )
        while True:
            if self._error is not None:
                raise RuntimeError(f"Telemetry streaming failed: {self._error}") from self._error
            try:
                self._queue.put(packet, timeout=0.2)
                break
            except queue.Full:
                continue

    def close(self) -> None:
        while True:
            try:
                self._queue.put(None, timeout=0.2)
                break
            except queue.Full:
                if self._error is not None:
                    break
        if self._thread is not None:
            self._thread.join(timeout=10.0)
        if self._error is not None:
            raise RuntimeError(f"Telemetry streaming failed: {self._error}") from self._error

    def _run(self) -> None:
        try:
            asyncio.run(self._publish_loop())
        except BaseException as error:
            self._error = error

    async def _publish_loop(self) -> None:
        async with websockets.connect(self.server_url) as websocket:
            await websocket.send(json.dumps({"type": "register", "role": "simulator"}))
            response = json.loads(await websocket.recv())
            if response.get("type") == "error":
                raise RuntimeError(response.get("message", "simulator registration failed"))

            while True:
                packet = await asyncio.to_thread(self._queue.get)
                if packet is None:
                    break

                await websocket.send(json.dumps({"type": "telemetry", "packet": packet}))
                response = json.loads(await websocket.recv())
                if response.get("type") == "error":
                    raise RuntimeError(f"Telemetry server rejected packet: {response.get('message')}")

                self.sent_count += 1
                if self.publish_interval > 0.0:
                    await asyncio.sleep(self.publish_interval)


async def publish_telemetry_packets(
    packets: Iterable[Dict[str, Any]],
    server_url: str = DEFAULT_TELEMETRY_SERVER_URL,
    publish_interval: float = 0.0,
) -> int:
    """Publish shared telemetry packets to the WebSocket bridge."""

    sent_count = 0

    async with websockets.connect(server_url) as websocket:
        await websocket.send(json.dumps({"type": "register", "role": "simulator"}))
        await websocket.recv()

        for packet in packets:
            if not validate_telemetry_packet(packet):
                raise ValueError("Refusing to publish telemetry packet that does not match the shared schema")

            await websocket.send(json.dumps({"type": "telemetry", "packet": packet}))
            response = json.loads(await websocket.recv())
            if response.get("type") == "error":
                raise RuntimeError(f"Telemetry server rejected packet: {response.get('message')}")

            sent_count += 1
            if publish_interval > 0.0:
                await asyncio.sleep(publish_interval)

    return sent_count


def publish_telemetry(
    t: np.ndarray,
    states: np.ndarray,
    server_url: str = DEFAULT_TELEMETRY_SERVER_URL,
    publish_interval: float = 0.0,
) -> int:
    """Build and publish simulator telemetry using the shared telemetry model."""

    packets = build_shared_telemetry_packets(t, states)
    return asyncio.run(publish_telemetry_packets(packets, server_url, publish_interval))


def print_summary(t: np.ndarray, states: np.ndarray) -> None:
    """Print a concise terminal summary of the simulation results.

    Parameters
    ----------
    t : numpy.ndarray
        Time history in seconds.
    states : numpy.ndarray
        State history with shape ``(7, N)``.
    """

    states = np.asarray(states, dtype=float)
    initial_euler_deg = np.rad2deg(quaternion_to_euler(states[:4, 0]))
    final_euler_deg = np.rad2deg(quaternion_to_euler(states[:4, -1]))
    angular_speed = np.linalg.norm(states[4:, :], axis=0)
    duration = float(t[-1] - t[0])

    summary = (
        "\nSimulation Summary\n"
        "------------------\n"
        f"Initial attitude (deg) : roll={initial_euler_deg[0]:8.3f}, pitch={initial_euler_deg[1]:8.3f}, yaw={initial_euler_deg[2]:8.3f}\n"
        f"Final attitude (deg)   : roll={final_euler_deg[0]:8.3f}, pitch={final_euler_deg[1]:8.3f}, yaw={final_euler_deg[2]:8.3f}\n"
        f"Max angular velocity   : {np.max(angular_speed):8.5f} rad/s\n"
        f"Simulation duration    : {duration:8.2f} s\n"
    )
    print(summary)
