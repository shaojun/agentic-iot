"""
MQTT bridge for IoT Hub.

Manages the MQTT connection to the broker and:
- Forwards incoming RPC responses and device events to pending request waiters.
- Provides a helper to publish RPC calls to devices and wait for responses.
"""

import asyncio
import json
import logging
import uuid
from typing import Any, Optional

import paho.mqtt.client as mqtt_client

from .config import settings

logger = logging.getLogger(__name__)

# Map from request_id -> asyncio.Future holding the RPC response
_pending_rpc: dict[str, asyncio.Future] = {}

# Singleton MQTT client
_mqtt: Optional[mqtt_client.Client] = None
_loop: Optional[asyncio.AbstractEventLoop] = None


def _on_connect(client: mqtt_client.Client, userdata, flags, rc, properties=None):
    if rc == 0:
        logger.info("MQTT bridge connected to broker %s:%s", settings.MQTT_BROKER, settings.MQTT_PORT)
        # Subscribe to all RPC-up and event-up topics for all products/devices
        client.subscribe("thing/up/rpc/#")
        client.subscribe("thing/up/event/#")
    else:
        logger.error("MQTT bridge failed to connect, rc=%s", rc)


def _on_message(client: mqtt_client.Client, userdata, msg: mqtt_client.MQTTMessage):
    topic: str = msg.topic
    try:
        payload = json.loads(msg.payload.decode())
    except Exception:
        payload = {"raw": msg.payload.decode()}

    logger.debug("MQTT message on %s: %s", topic, payload)

    parts = topic.split("/")
    # thing/up/rpc/{rpc_api_name}/{product_id}/{device_id}
    if len(parts) >= 6 and parts[1] == "up" and parts[2] == "rpc":
        request_id: Optional[str] = payload.get("id") if isinstance(payload, dict) else None
        if request_id and request_id in _pending_rpc:
            future = _pending_rpc[request_id]
            if _loop and not future.done():
                _loop.call_soon_threadsafe(future.set_result, payload)

    # thing/up/event/{event_api_name}/{product_id}/{device_id}
    if len(parts) >= 6 and parts[1] == "up" and parts[2] == "event":
        # Event handling is currently logged; webhooks/WS can be added later
        logger.info("Device event on topic %s: %s", topic, payload)


def start_mqtt_bridge(loop: asyncio.AbstractEventLoop) -> None:
    """Initialise and connect the MQTT client (call once at startup)."""
    global _mqtt, _loop
    _loop = loop

    client_id = f"iot-hub-bridge-{uuid.uuid4().hex[:8]}"
    client = mqtt_client.Client(
        client_id=client_id,
        protocol=mqtt_client.MQTTv5,
    )
    client.on_connect = _on_connect
    client.on_message = _on_message

    try:
        client.connect(settings.MQTT_BROKER, settings.MQTT_PORT, keepalive=60)
        client.loop_start()
        _mqtt = client
        logger.info("MQTT bridge started (background loop).")
    except Exception as exc:
        logger.warning("MQTT bridge could not connect: %s – continuing without MQTT.", exc)


def stop_mqtt_bridge() -> None:
    global _mqtt
    if _mqtt:
        _mqtt.loop_stop()
        _mqtt.disconnect()
        _mqtt = None


async def send_rpc_call(
    product_id: str,
    device_id: str,
    api_name: str,
    params: dict[str, Any],
    timeout_seconds: int = 30,
) -> dict[str, Any]:
    """
    Publish a JSON-RPC 2.0 request to the device and await its response.

    Returns the full JSON-RPC response dict, or raises asyncio.TimeoutError.
    """
    if _mqtt is None:
        raise RuntimeError("MQTT bridge is not connected.")

    request_id = str(uuid.uuid4())
    rpc_request = {
        "jsonrpc": "2.0",
        "id": request_id,
        "method": api_name,
        "params": params,
    }

    topic_down = settings.TOPIC_RPC_DOWN.format(
        rpc_api_name=api_name,
        product_id=product_id,
        device_id=device_id,
    )

    loop = asyncio.get_event_loop()
    future: asyncio.Future = loop.create_future()
    _pending_rpc[request_id] = future

    try:
        _mqtt.publish(topic_down, json.dumps(rpc_request))
        result = await asyncio.wait_for(future, timeout=timeout_seconds)
        return result
    finally:
        _pending_rpc.pop(request_id, None)
