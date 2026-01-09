from __future__ import annotations
import argparse, os, threading, time
import uvicorn

from .config import load_config, apply_env_overrides
from .utils import UILogger, CompositeLogger, setup_file_logger
from .records import TradeRecorder
from .engine import TradingEngine
from .api import create_app

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="config.json", help="Path to config.json")
    ap.add_argument("--api", action="store_true", help="Start local API")
    ap.add_argument("--i-understand-live-risks", action="store_true")
    args = ap.parse_args()

    base_dir = os.path.dirname(os.path.abspath(args.config))
    cfg = load_config(args.config, {})
    cfg = apply_env_overrides(cfg)

    if cfg.get("mode") == "live" and not args.i_understand_live_risks:
        raise SystemExit("Refusing to start LIVE without --i-understand-live-risks")

    ui = UILogger()
    log = CompositeLogger(ui, setup_file_logger(os.path.join(base_dir, cfg["paths"]["log_file"])))
    rec = TradeRecorder()

    eng = TradingEngine(cfg, log, rec, base_dir=base_dir)
    t = threading.Thread(target=eng.loop, daemon=True)
    t.start()

    api_cfg = cfg.get("api", {}) or {}
    if args.api or api_cfg.get("enabled", False):
        host = api_cfg.get("host", "127.0.0.1")
        port = int(api_cfg.get("port", 8000))
        app = create_app(eng)
        server = uvicorn.Server(uvicorn.Config(app, host=host, port=port, log_level="warning"))
        threading.Thread(target=server.run, daemon=True).start()
        log.info(f"API started on http://{host}:{port}")

    try:
        while t.is_alive():
            time.sleep(0.5)
    except KeyboardInterrupt:
        pass
    eng.stop()

if __name__ == "__main__":
    main()
