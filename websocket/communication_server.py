"""WebSocket communication bridge for simulator and dashboard telemetry."""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any, Dict, Optional, Set

import websockets
from websockets.asyncio.server import ServerConnection
from websockets.exceptions import ConnectionClosedError, ConnectionClosedOK

from shared.project_config import load_project_config
from shared.telemetry_interface import validate_message_structure, validate_telemetry_packet

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)

dashboard_clients: Set[ServerConnection] = set()
simulator_connection: Optional[ServerConnection] = None
last_valid_packet: Optional[Dict[str, Any]] = None


async def send_json(websocket: ServerConnection, payload: Dict[str, Any]) -> bool:
    try:
        await websocket.send(json.dumps(payload))
        return True
    except (ConnectionClosedOK, ConnectionClosedError):
        return False
    except Exception:
        logger.exception("Failed to send payload to client")
        return False


async def broadcast_to_dashboards(payload: Dict[str, Any]) -> None:
    disconnected: Set[ServerConnection] = set()

    for client in list(dashboard_clients):
        if not await send_json(client, payload):
            disconnected.add(client)

    for client in disconnected:
        dashboard_clients.discard(client)
        logger.info("Removed disconnected dashboard client: %s", client.remote_address)


async def register_client(websocket: ServerConnection) -> str:
    raw_message = await asyncio.wait_for(websocket.recv(), timeout=10.0)
    message = json.loads(raw_message)

    if not validate_message_structure(message) or message["type"] != "register":
        raise ValueError("Registration requires a valid register message")

    role = message["role"]
    logger.info("Client registered role=%s addr=%s", role, websocket.remote_address)
    return role


async def handle_client(websocket: ServerConnection) -> None:
    global simulator_connection, last_valid_packet

    role: Optional[str] = None

    try:
        role = await register_client(websocket)

        if role == "dashboard":
            dashboard_clients.add(websocket)
            await send_json(websocket, {"type": "ack", "message": "dashboard registered"})
            if last_valid_packet is not None:
                await send_json(websocket, {"type": "telemetry", "packet": last_valid_packet})

        if role == "simulator":
            if simulator_connection is not None:
                await send_json(simulator_connection, {"type": "error", "message": "replaced by a new simulator connection"})
                await simulator_connection.close()

            simulator_connection = websocket
            await send_json(websocket, {"type": "ack", "message": "simulator registered"})

        async for raw_message in websocket:
            try:
                message = json.loads(raw_message)
            except json.JSONDecodeError:
                await send_json(websocket, {"type": "error", "message": "invalid JSON"})
                continue

            if not validate_message_structure(message):
                await send_json(websocket, {"type": "error", "message": "invalid message structure"})
                continue

            if message["type"] == "telemetry":
                if role != "simulator":
                    await send_json(websocket, {"type": "error", "message": "only simulator clients may send telemetry"})
                    continue

                packet = message.get("packet")
                if not validate_telemetry_packet(packet):
                    await send_json(websocket, {"type": "error", "message": "invalid telemetry packet"})
                    continue

                last_valid_packet = packet
                await broadcast_to_dashboards({"type": "telemetry", "packet": packet})
                await send_json(websocket, {"type": "ack", "message": "telemetry accepted"})
            else:
                await send_json(websocket, {"type": "ack", "message": f"message type {message['type']} acknowledged"})

    except asyncio.TimeoutError:
        await send_json(websocket, {"type": "error", "message": "registration timeout"})
        logger.warning("Client registration timed out: %s", websocket.remote_address)
    except (ConnectionClosedOK, ConnectionClosedError):
        pass
    except Exception as error:
        logger.exception("Unexpected error from client %s", websocket.remote_address)
        await send_json(websocket, {"type": "error", "message": str(error)})
    finally:
        if role == "dashboard":
            dashboard_clients.discard(websocket)
            logger.info("Dashboard disconnected: %s", websocket.remote_address)

        if role == "simulator" and simulator_connection is websocket:
            simulator_connection = None
            logger.info("Simulator disconnected: %s", websocket.remote_address)


async def main() -> None:
    config = load_project_config()
    server = await websockets.serve(handle_client, config.network.host, config.network.websocket_port)
    logger.info("Telemetry WebSocket bridge running at %s", config.websocket_url)
    await server.wait_closed()


if __name__ == "__main__":
    asyncio.run(main())
