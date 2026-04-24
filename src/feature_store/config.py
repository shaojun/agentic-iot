import os


class Settings:
    DATABASE_URL: str = os.getenv("FEATURE_STORE_DATABASE_URL", "sqlite:///./feature_store.db")
    SECRET_KEY: str = os.getenv(
        "FEATURE_STORE_SECRET_KEY", "feature-store-secret-key-change-in-production"
    )
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = int(
        os.getenv("FEATURE_STORE_TOKEN_EXPIRE_MINUTES", "1440")
    )

    SUPERADMIN_USERNAME: str = os.getenv("FEATURE_STORE_SUPERADMIN_USERNAME", "admin")
    SUPERADMIN_PASSWORD: str = os.getenv("FEATURE_STORE_SUPERADMIN_PASSWORD", "admin")

    # IoT Hub base URL for fetching product/device API info
    IOT_HUB_BASE_URL: str = os.getenv("IOT_HUB_BASE_URL", "http://localhost:8000")

    # External auth service URL
    # The service must accept POST with JSON body:
    #   { "username": "...", "product_id": "...", "device_id": "..." }
    # and return:
    #   { "valid": true, "username": "...", "product_id": "...", "device_id": "..." }
    EXTERNAL_AUTH_URL: str = os.getenv("EXTERNAL_AUTH_URL", "")

    # Set to "true" / "1" / "yes" to skip external auth (debug mode)
    DISABLE_EXTERNAL_AUTH: bool = os.getenv("DISABLE_EXTERNAL_AUTH", "false").lower() in (
        "1",
        "true",
        "yes",
    )


settings = Settings()
