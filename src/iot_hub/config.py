import os


class Settings:
    DATABASE_URL: str = os.getenv("IOT_HUB_DATABASE_URL", "sqlite:///./iot_hub.db")
    SECRET_KEY: str = os.getenv("IOT_HUB_SECRET_KEY", "iot-hub-secret-key-change-in-production")
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = int(os.getenv("IOT_HUB_TOKEN_EXPIRE_MINUTES", "1440"))

    MQTT_BROKER: str = os.getenv("MQTT_BROKER", "ai.vistipark.cn")
    MQTT_PORT: int = int(os.getenv("MQTT_PORT", "1883"))

    SUPERADMIN_USERNAME: str = os.getenv("IOT_HUB_SUPERADMIN_USERNAME", "admin")
    SUPERADMIN_PASSWORD: str = os.getenv("IOT_HUB_SUPERADMIN_PASSWORD", "admin")

    # MQTT topic templates
    TOPIC_RPC_DOWN: str = "thing/down/rpc/{rpc_api_name}/{product_id}/{device_id}"
    TOPIC_RPC_UP: str = "thing/up/rpc/{rpc_api_name}/{product_id}/{device_id}"
    TOPIC_EVENT_UP: str = "thing/up/event/{event_api_name}/{product_id}/{device_id}"


settings = Settings()
