from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql://heimdall:heimdall@localhost:5432/heimdall"
    # First-run admin account, seeded only when the users table is empty. Change the
    # password from the dashboard after first login (or set these via env / .env).
    admin_user: str = "admin"
    # No default: setup.sh writes a random one to backend/.env. Empty = no admin is seeded.
    admin_password: str = ""
    # Path to the canonical schema, applied idempotently on startup.
    schema_path: str = "schema.sql"


settings = Settings()
