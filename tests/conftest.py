import os
import subprocess
from urllib.parse import urlsplit, urlunsplit

os.environ["SERVICE_API_KEY"] = "test-key"

from src.config import get_settings

# Read the existing database configuration.
settings = get_settings()
parts = urlsplit(settings.database_url)

# Use the GitHub Actions PostgreSQL service or local Docker container.
if os.getenv("GITHUB_ACTIONS") == "true":
    new_netloc = parts.netloc
else:
    db_ip = subprocess.check_output(
        [
            "docker",
            "inspect",
            "-f",
            "{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}",
            "water-rag-db-1",
        ],
        text=True,
    ).strip()

    if not db_ip:
        raise RuntimeError("Could not determine PostgreSQL container IP")

    # Preserve database credentials and port, but update the host.
    userinfo = parts.netloc.rpartition("@")[0]
    auth_prefix = f"{userinfo}@" if "@" in parts.netloc else ""
    port_suffix = f":{parts.port}" if parts.port else ""

    new_netloc = f"{auth_prefix}{db_ip}{port_suffix}"

# Build a separate URL for the test database.
test_database_url = urlunsplit(
    (
        parts.scheme,
        new_netloc,
        "/water_rag_test_db",
        parts.query,
        parts.fragment,
    )
)

# Make pytest use the test database.
os.environ["DATABASE_URL"] = test_database_url
os.environ["APP_ENV"] = "test"

# Reload settings with the test database URL.
get_settings.cache_clear()
