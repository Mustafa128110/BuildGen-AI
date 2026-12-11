import argparse
import os

import uvicorn

from .config import load_environment


def main() -> None:
    parser = argparse.ArgumentParser(description="Start the BuildGen API")
    parser.add_argument("--reload", action="store_true", help="Reload Python sources in development")
    args = parser.parse_args()
    load_environment()
    if args.reload:
        os.environ.setdefault("APP_ENV", "development")
    uvicorn.run(
        "buildgen_api.api:create_app",
        factory=True,
        host=os.getenv("BACKEND_HOST", "127.0.0.1"),
        port=int(os.getenv("BACKEND_PORT", "4000")),
        reload=args.reload,
        reload_dirs=["buildgen_api"] if args.reload else None,
        proxy_headers=False,
    )


if __name__ == "__main__":
    main()
