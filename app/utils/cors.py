"""CORS settings of the API: public, read-only, never with credentials."""

# The API only reads: browsers may send nothing else across origins.
CORS_METHODS = ["GET", "HEAD", "OPTIONS"]


def cors_options(allowed_origins: str) -> dict:
    """CORSMiddleware options for the comma-separated `allowed_origins` (CORS_ALLOWED_ORIGINS).

    No cookies or HTTP authentication are accepted from another origin: the API has no
    sessions, so a credentialed request could only carry another site's credentials.
    """
    return {
        "allow_origins": [o.strip() for o in allowed_origins.split(",") if o.strip()],
        "allow_credentials": False,
        "allow_methods": CORS_METHODS,
        "allow_headers": ["*"],
    }
