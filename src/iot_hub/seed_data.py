"""
Seed data for IoT Hub.

Creates the default `digital_frame_v1` product with its predefined RPC and event APIs,
and the superadmin user.
"""

import json

from sqlalchemy.orm import Session

from .auth import hash_password
from .config import settings
from .models import Product, ProductAPI, User


DIGITAL_FRAME_APIS: list[dict] = [
    {
        "name": "show_image",
        "api_type": "rpc",
        "description": "Display an image on the digital frame with optional background music.",
        "parameters_schema": {
            "type": "object",
            "properties": {
                "image_url": {
                    "type": "string",
                    "description": "HTTP URL of the image to display.",
                },
                "image_base64": {
                    "type": "string",
                    "description": "Base64-encoded image data (alternative to image_url).",
                },
                "music_url": {
                    "type": "string",
                    "description": "Optional HTTP URL of background music to play.",
                },
            },
            "anyOf": [{"required": ["image_url"]}, {"required": ["image_base64"]}],
        },
        "response_schema": {
            "type": "object",
            "properties": {
                "success": {"type": "boolean"},
                "message": {"type": "string"},
            },
        },
    },
    {
        "name": "play_video",
        "api_type": "rpc",
        "description": "Play a video on the digital frame.",
        "parameters_schema": {
            "type": "object",
            "properties": {
                "video_url": {
                    "type": "string",
                    "description": "HTTP URL of the video to play.",
                },
                "video_base64": {
                    "type": "string",
                    "description": "Base64-encoded video data (alternative to video_url).",
                },
            },
            "anyOf": [{"required": ["video_url"]}, {"required": ["video_base64"]}],
        },
        "response_schema": {
            "type": "object",
            "properties": {
                "success": {"type": "boolean"},
                "message": {"type": "string"},
            },
        },
    },
    {
        "name": "show_series_of_images",
        "api_type": "rpc",
        "description": "Display a slideshow of images with optional background music.",
        "parameters_schema": {
            "type": "object",
            "required": ["images"],
            "properties": {
                "images": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "url": {"type": "string", "description": "HTTP URL of the image."},
                            "base64": {"type": "string", "description": "Base64-encoded image."},
                        },
                    },
                    "description": "List of images (url or base64) to display in sequence.",
                },
                "interval_seconds": {
                    "type": "number",
                    "description": "Interval in seconds between each image. Default is 5.",
                    "default": 5,
                },
                "music_url": {
                    "type": "string",
                    "description": "Optional HTTP URL of background music to play during slideshow.",
                },
            },
        },
        "response_schema": {
            "type": "object",
            "properties": {
                "success": {"type": "boolean"},
                "message": {"type": "string"},
            },
        },
    },
    {
        "name": "set_brightness",
        "api_type": "rpc",
        "description": "Set the screen brightness level of the digital frame.",
        "parameters_schema": {
            "type": "object",
            "required": ["level"],
            "properties": {
                "level": {
                    "type": "integer",
                    "minimum": 0,
                    "maximum": 100,
                    "description": "Brightness level from 0 (off) to 100 (maximum).",
                },
            },
        },
        "response_schema": {
            "type": "object",
            "properties": {
                "success": {"type": "boolean"},
                "message": {"type": "string"},
                "current_level": {"type": "integer"},
            },
        },
    },
    {
        "name": "search_content",
        "api_type": "rpc",
        "description": "Search for content on the device based on a keyword.",
        "parameters_schema": {
            "type": "object",
            "required": ["keyword"],
            "properties": {
                "keyword": {
                    "type": "string",
                    "description": "The search keyword.",
                },
                "limit": {
                    "type": "integer",
                    "default": 10,
                    "description": "Maximum number of results to return.",
                },
            },
        },
        "response_schema": {
            "type": "object",
            "properties": {
                "success": {"type": "boolean"},
                "results": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "title": {"type": "string"},
                            "type": {"type": "string"},
                            "url": {"type": "string"},
                        },
                    },
                },
            },
        },
    },
    {
        "name": "on_status_change",
        "api_type": "event",
        "description": (
            "The device reports its status change actively/periodically. "
            "Payload contains name, value, datetime, description, and optional previous_value."
        ),
        "parameters_schema": {
            "type": "object",
            "required": ["name", "value", "datetime"],
            "properties": {
                "name": {"type": "string", "description": "Status field name."},
                "value": {"description": "Current status value."},
                "datetime": {
                    "type": "string",
                    "format": "date-time",
                    "description": "Timestamp when the status changed.",
                },
                "description": {"type": "string", "description": "Human-readable description."},
                "previous_value": {"description": "Previous status value (optional)."},
            },
        },
        "response_schema": {},
    },
]


def seed_superadmin(db: Session) -> None:
    existing = db.query(User).filter(User.username == settings.SUPERADMIN_USERNAME).first()
    if existing:
        return
    superadmin = User(
        username=settings.SUPERADMIN_USERNAME,
        hashed_password=hash_password(settings.SUPERADMIN_PASSWORD),
        is_superadmin=True,
        allowed_tags="[]",
        is_active=True,
    )
    db.add(superadmin)
    db.commit()


def seed_digital_frame_product(db: Session) -> None:
    existing = db.query(Product).filter(Product.name == "digital_frame_v1").first()
    if existing:
        return

    product = Product(
        name="digital_frame_v1",
        description="Digital Frame v1 – a smart picture frame with display, audio, and search capabilities.",
        tags=json.dumps(["release:v1", "category:display"]),
    )
    db.add(product)
    db.flush()  # get product.id

    for api_def in DIGITAL_FRAME_APIS:
        api = ProductAPI(
            product_id=product.id,
            name=api_def["name"],
            api_type=api_def["api_type"],
            description=api_def["description"],
            parameters_schema=json.dumps(api_def["parameters_schema"]),
            response_schema=json.dumps(api_def["response_schema"]),
            is_active=True,
        )
        db.add(api)

    db.commit()


def run_all(db: Session) -> None:
    seed_superadmin(db)
    seed_digital_frame_product(db)
