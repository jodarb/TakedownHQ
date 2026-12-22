from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=(".env", "../.env"), extra="ignore")

    project_name: str = "TakedownHQ"
    api_v1_prefix: str = "/api/v1"

    postgres_user: str = "app"
    postgres_password: str = "app"
    postgres_db: str = "app"
    postgres_host: str = "localhost"
    postgres_port: int = 5432

    redis_url: str = "redis://localhost:6379/0"

    cors_origins: list[str] = ["http://localhost:5173"]

    # Resolvers públicos para la herramienta DNS (no se usa el resolver de la red local).
    dns_resolvers: list[str] = ["1.1.1.1", "8.8.8.8"]

    # Capturas web: lanzador de contenedores efímeros (capture/launcher) y carpeta de imágenes.
    capture_launcher_url: str = "http://capture-launcher:8080"
    captures_dir: str = "/data/captures"

    # Salida por el VPS: red interna sin Internet (fail-closed) en la que van los contenedores de
    # captura y proxy HTTP del cliente WireGuard (gluetun) que levanta el lanzador. Deben coincidir
    # con docker-compose y con capture/launcher.
    vps_network: str = "takedownhq-egress"
    vps_proxy_url: str = "http://takedownhq-vps:8888"

    # Evidencias subidas por el analista (volumen propio). El tamaño máximo por fichero está en la
    # configuración general (Configuración → General, `AppSettings.evidence_max_mb`).
    evidence_dir: str = "/data/evidence"

    # Clave Fernet para cifrar los secretos guardados en la BD (config del VPS). Varias separadas
    # por comas para rotarlas: cifra con la primera. Ver app/core/secrets.py.
    secrets_encryption_key: str | None = None

    # Claves de los servicios de terceros que consultan algunas herramientas. Todas opcionales: sin
    # su clave, esa fuente queda desactivada (con un aviso en la ejecución) y el resto funciona.
    # «Reputación» (tools/reputation.py):
    google_safe_browsing_key: str | None = None
    virustotal_api_key: str | None = None
    # abuse.ch (URLhaus): la API pide una Auth-Key gratuita (https://auth.abuse.ch/).
    urlhaus_auth_key: str | None = None
    # urlscan.io: la búsqueda funciona sin clave, con un límite más bajo.
    urlscan_api_key: str | None = None
    # «Wayback Machine» (tools/wayback.py): «Save Page Now» funciona sin clave; con las claves S3 de
    # archive.org (https://archive.org/account/s3.php) usa la API autenticada, con más margen.
    archive_org_access_key: str | None = None
    archive_org_secret_key: str | None = None

    # Usuario master que se crea en el despliegue (`python -m app.cli ensure-master`) si no hay
    # ninguno. Sin contraseña, `admin` / `admin` (como IntelChecker): no obliga a cambiarla, pero la
    # UI y el log avisan mientras se use. Con MASTER_PASSWORD, hay que cambiarla al entrar.
    master_username: str = "admin"
    master_password: str | None = None

    # Sesiones: caducan tras N horas sin actividad y, como mucho, a los N días del login.
    session_idle_hours: int = 8
    session_max_days: int = 7
    session_cookie_name: str = "tdhq_session"
    # Cookie solo por HTTPS. Los navegadores la aceptan también en http://localhost; ponerlo a
    # false solo si se entra por HTTP a otra dirección (p. ej. la IP del servidor en una LAN).
    session_cookie_secure: bool = True
    # Bloqueo tras N logins fallidos seguidos, durante M minutos.
    login_max_failures: int = 5
    login_lock_minutes: int = 15

    @property
    def database_url(self) -> str:
        return (
            f"postgresql+asyncpg://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
