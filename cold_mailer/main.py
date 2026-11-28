"""Safe standalone entrypoint; never imports the inherited root launcher."""

import argparse

import uvicorn

from cold_mailer.server import create_app


def main():
    parser = argparse.ArgumentParser(description="Correspond · private recruitment drafts, never automatic sends")
    parser.add_argument("--host", choices=("127.0.0.1", "localhost"), default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8021)
    arguments = parser.parse_args()
    if not 1 <= arguments.port <= 65535:
        parser.error("port must be between 1 and 65535")
    uvicorn.run(create_app(), host=arguments.host, port=arguments.port, log_level="info")


if __name__ == "__main__":
    main()
