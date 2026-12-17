"""Minimal Tushare Pro HTTP client: throttled, retried, raw-snapshot cached.

Deliberately does not depend on the ``tushare`` SDK: a few dozen lines over
``requests`` keep the dependency surface tiny and make the cache layout
explicit (one JSON file per request, content-addressed, never overwritten).
"""
from __future__ import annotations

import hashlib
import json
import os
import time

import pandas as pd
import requests

API_URL = "https://api.tushare.pro"


class TushareError(RuntimeError):
    pass


def resolve_token(token: str | None = None, token_file: str | None = None) -> str:
    """Token lookup order: argument -> $TUSHARE_TOKEN -> token_file ->
    $TUSHARE_TOKEN_FILE -> ~/.ashare_pit_token."""
    if token and token.strip():
        return token.strip()
    env = os.environ.get("TUSHARE_TOKEN", "").strip()
    if env:
        return env
    for cand in (token_file, os.environ.get("TUSHARE_TOKEN_FILE", "").strip(),
                 os.path.expanduser("~/.ashare_pit_token")):
        if cand and os.path.isfile(cand):
            with open(cand, encoding="utf-8") as fh:
                tok = fh.read().strip()
            if tok:
                return tok
    raise TushareError(
        "No Tushare token. Pass --token-file, or set TUSHARE_TOKEN / "
        "TUSHARE_TOKEN_FILE, or write the token to ~/.ashare_pit_token"
    )


class TushareClient:
    def __init__(self, token: str | None = None, token_file: str | None = None,
                 cache_dir: str | None = None, use_cache: bool = True,
                 min_interval: float = 0.32, retries: int = 4, timeout: int = 30):
        self.token = resolve_token(token, token_file)
        self.cache_dir = (cache_dir
                          or os.environ.get("ASHARE_PIT_CACHE")
                          or os.path.expanduser("~/.ashare_pit/cache"))
        self.use_cache = use_cache
        self.min_interval = min_interval
        self.retries = retries
        self.timeout = timeout
        self._last_call = 0.0

    # -- cache ---------------------------------------------------------
    def _cache_path(self, api_name: str, params: dict, fields: str | None) -> str:
        key = json.dumps([api_name, params, fields], sort_keys=True, ensure_ascii=False)
        digest = hashlib.sha1(key.encode("utf-8")).hexdigest()
        return os.path.join(self.cache_dir, api_name, digest + ".json")

    # -- transport -----------------------------------------------------
    def _throttle(self) -> None:
        gap = time.time() - self._last_call
        if gap < self.min_interval:
            time.sleep(self.min_interval - gap)
        self._last_call = time.time()

    def _post(self, api_name: str, params: dict, fields: str | None) -> dict:
        body = {"api_name": api_name, "token": self.token, "params": params, "fields": fields or ""}
        last: Exception | None = None
        for attempt in range(self.retries):
            try:
                self._throttle()
                resp = requests.post(API_URL, json=body, timeout=self.timeout)
                resp.raise_for_status()
                payload = resp.json()
                if payload.get("code") != 0:
                    raise TushareError(f"{api_name}: {payload.get('msg')}")
                return payload["data"]
            except TushareError:
                raise
            except Exception as exc:  # network flakes: retry with backoff
                last = exc
                time.sleep(1.5 * (attempt + 1))
        raise TushareError(f"{api_name}: {last}")

    # -- public --------------------------------------------------------
    def query(self, api_name: str, fields: str | None = None, **params) -> pd.DataFrame:
        """Run one Tushare Pro query and return a DataFrame with numeric coercion."""
        params = {k: v for k, v in params.items() if v is not None}
        path = self._cache_path(api_name, params, fields)
        data = None
        if self.use_cache and os.path.isfile(path):
            with open(path, encoding="utf-8") as fh:
                data = json.load(fh)
        if data is None:
            data = self._post(api_name, params, fields)
            if self.use_cache:
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path, "w", encoding="utf-8") as fh:
                    json.dump(data, fh, ensure_ascii=False)
        df = pd.DataFrame(data["items"], columns=data["fields"])
        for col in df.columns:
            if df[col].dtype == object:
                try:
                    df[col] = pd.to_numeric(df[col])
                except (ValueError, TypeError):
                    pass
        return df
