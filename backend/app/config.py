from pydantic_settings import BaseSettings
from functools import lru_cache

class Settings(BaseSettings):
    master_url: str
    redis_url: str = "redis://redis:6379/0"
    encryption_key: str
    app_origin: str = "http://localhost:3000"
    additional_app_origins: str = ""
    cookie_secure: bool = True
    tenant_host: str = "postgres"
    tenant_port: int = 5432
    admin_url: str = ""
    master_password: str = ""
    bootstrap_email: str = ""
    bootstrap_password: str = ""
    platform_smtp_host: str = ""
    platform_smtp_port: int = 587
    platform_smtp_user: str = ""
    platform_smtp_password: str = ""
    platform_smtp_from: str = ""
    platform_smtp_tls: bool = True
    allow_insecure_smtp: bool = False
    announcement_audio_dir: str = "/var/lib/gm-smartbus/announcements"
    place_search_url: str = "https://photon.komoot.io/api/"
    road_router_url: str = ""

@lru_cache
def settings():
    return Settings()
