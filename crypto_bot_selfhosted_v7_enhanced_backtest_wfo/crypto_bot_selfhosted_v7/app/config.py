from __future__ import annotations
import os, json
from typing import Any, Dict

def deep_merge(user: Dict[str, Any], default: Dict[str, Any]) -> Dict[str, Any]:
    out = dict(default)
    for k, v in (user or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = deep_merge(v, out[k])
        else:
            out[k] = v
    return out

def load_config(path: str, default_cfg: Dict[str, Any]) -> Dict[str, Any]:
    if not os.path.exists(path):
        return json.loads(json.dumps(default_cfg))
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    return deep_merge(data, default_cfg)

def save_config(path: str, cfg: Dict[str, Any]) -> None:
    with open(path, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)

def apply_env_overrides(cfg: Dict[str, Any]) -> Dict[str, Any]:
    # Secrets hygiene: allow API keys via environment (.env / docker compose)
    for k_env, k_cfg in [("BOT_API_KEY", "api_key"), ("BOT_API_SECRET", "api_secret")]:
        v = os.getenv(k_env)
        if v:
            cfg[k_cfg] = v.strip()
    ex = os.getenv("BOT_EXCHANGE")
    if ex:
        cfg["exchange"] = ex.strip().lower()
    mode = os.getenv("BOT_MODE")
    if mode:
        cfg["mode"] = mode.strip().lower()
    return cfg
