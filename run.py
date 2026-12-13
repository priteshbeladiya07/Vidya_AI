import argparse
import os

from vidya.app import create_app


def main():
    parser = argparse.ArgumentParser(description="Run Vidya AI locally")
    parser.add_argument("--port", type=int)
    parser.add_argument("--dev", action="store_true")
    args = parser.parse_args()
    app = create_app()
    host = os.environ.get("VIDYA_HOST", "127.0.0.1")
    port = args.port or int(os.environ.get("VIDYA_PORT", "8765"))
    if args.dev:
        app.run(host=host, port=port)
    else:
        from waitress import serve

        print(f"Vidya AI is listening at http://{host}:{port}", flush=True)
        serve(app, host=host, port=port, threads=12, channel_timeout=250,
              max_request_body_size=app.config["MAX_CONTENT_LENGTH"])


if __name__ == "__main__":
    main()
