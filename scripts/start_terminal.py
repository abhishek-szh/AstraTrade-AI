import argparse
import getpass
import os
import sys
import webbrowser
from pathlib import Path

import uvicorn

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
class TerminalServer(uvicorn.Server):
    async def startup(self, sockets=None):
        await super().startup(sockets=sockets)
        if self.started:
            url = f"http://127.0.0.1:{self.config.port}/"
            print(f"AstraTrade is running at {url}. Keep this window open.", flush=True)
            if sys.stdin.isatty():
                webbrowser.open(url)


def main():
    parser = argparse.ArgumentParser()
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--broker", action="store_true", help="Use official Upstox OAuth in the local dashboard")
    modes.add_argument("--analytics", action="store_true", help="Use a read-only Upstox Analytics Token")
    args = parser.parse_args()
    os.chdir(ROOT)
    if not (ROOT / "apps/web/dist/index.html").is_file():
        raise SystemExit("Build the frontend with npm.cmd --prefix apps/web ci and npm.cmd --prefix apps/web run build.")
    if args.broker or args.analytics:
        os.environ.pop("ASTRA_LOCAL_NO_PASSWORD", None)
        password = os.environ.get("ASTRA_PASSWORD") or getpass.getpass("Set an AstraTrade password (12+ characters): ")
        if len(password) < 12:
            raise SystemExit("Use at least 12 characters for AstraTrade.")
        os.environ["ASTRA_PASSWORD"] = password
        if args.broker:
            for key, label in (("UPSTOX_CLIENT_ID", "Upstox API key"), ("UPSTOX_CLIENT_SECRET", "Upstox API secret")):
                value = (os.environ.get(key) or getpass.getpass(label + ": ")).strip()
                if not value:
                    raise SystemExit(f"{label} is required.")
                os.environ[key] = value
        else:
            os.environ.pop("UPSTOX_CLIENT_ID", None)
            os.environ.pop("UPSTOX_CLIENT_SECRET", None)
            token = os.environ.get("UPSTOX_READ_TOKEN") or getpass.getpass("Upstox Analytics Token: ").strip()
            if not token or any(character.isspace() for character in token):
                raise SystemExit("Enter the Upstox Analytics Token from Developer Apps.")
            os.environ["UPSTOX_READ_TOKEN"] = token
    else:
        os.environ["ASTRA_LOCAL_NO_PASSWORD"] = "1"
    port = 8767 if args.broker or args.analytics else 8766
    os.environ["ASTRA_PUBLIC_ORIGIN"] = f"http://127.0.0.1:{port}"
    config = uvicorn.Config("services.api.app:app", host="127.0.0.1", port=port,
                            proxy_headers=False)
    TerminalServer(config).run()


if __name__ == "__main__":
    main()

