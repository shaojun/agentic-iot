"""
HTTP client for communicating with the IoT Hub service.
"""

from typing import Any, Optional
import httpx

from .config import settings


async def get_products_with_apis() -> list[dict]:
    """Fetch all products and their active API definitions from IoT Hub."""
    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.get(f"{settings.IOT_HUB_BASE_URL}/external/products")
        resp.raise_for_status()
        return resp.json()


async def call_device_rpc(
    device_id: str,
    api_name: str,
    params: dict[str, Any],
    called_by: str = "feature_store",
    timeout_seconds: int = 30,
) -> dict[str, Any]:
    """Call a device RPC via IoT Hub external API."""
    async with httpx.AsyncClient(timeout=timeout_seconds + 5.0) as client:
        resp = await client.post(
            f"{settings.IOT_HUB_BASE_URL}/external/devices/{device_id}/rpc",
            json={
                "api_name": api_name,
                "params": params,
                "timeout_seconds": timeout_seconds,
            },
            params={"called_by": called_by},
        )
        resp.raise_for_status()
        return resp.json()
