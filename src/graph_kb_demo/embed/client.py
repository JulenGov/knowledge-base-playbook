# Provenance: adapted from patterns in nuthatch by Julen Gamboa.
# Source repository: https://github.com/evoclock/nuthatch

"""Databricks embedding endpoint client."""

from __future__ import annotations

import json
import os
import time
from collections.abc import Iterable
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


class DatabricksEmbedClient:
    __slots__ = ("_endpoint", "_host", "_max_retries", "_timeout", "_token")

    def __init__(
        self,
        *,
        host: str | None = None,
        token: str | None = None,
        endpoint: str | None = None,
        timeout_seconds: int = 60,
        max_retries: int = 3,
    ) -> None:
        self._host = (host or os.environ.get("DATABRICKS_HOST", "")).rstrip("/")
        self._token = token or os.environ.get("DATABRICKS_TOKEN", "")
        self._endpoint = endpoint or os.environ.get("DATABRICKS_EMBEDDING_ENDPOINT", "")
        self._timeout = timeout_seconds
        self._max_retries = max_retries
        if not self._host or not self._token or not self._endpoint:
            raise ValueError(
                "Missing Databricks config. Set DATABRICKS_HOST, DATABRICKS_TOKEN, and DATABRICKS_EMBEDDING_ENDPOINT."
            )

    def embed_texts(self, texts: Iterable[str]) -> list[list[float]]:
        batch = list(texts)
        if not batch:
            return []
        payload = json.dumps({"input": batch}).encode("utf-8")
        url = f"{self._host}/serving-endpoints/{self._endpoint}/invocations"
        headers = {
            "Authorization": f"Bearer {self._token}",
            "Content-Type": "application/json",
        }

        last_exc: Exception | None = None
        for attempt in range(self._max_retries):
            try:
                req = Request(url=url, data=payload, headers=headers, method="POST")
                with urlopen(req, timeout=self._timeout) as resp:
                    parsed = json.loads(resp.read().decode("utf-8"))
                data = parsed.get("data", [])
                if not isinstance(data, list):
                    raise TypeError("Unexpected embedding response shape: missing data list.")
                vectors: list[list[float]] = []
                for row in data:
                    vector = row.get("embedding") if isinstance(row, dict) else None
                    if not isinstance(vector, list):
                        raise TypeError("Unexpected embedding payload row: missing embedding list.")
                    vectors.append([float(x) for x in vector])
                if len(vectors) != len(batch):
                    raise RuntimeError("Embedding count mismatch between input texts and output vectors.")
                return vectors
            except (HTTPError, URLError, TimeoutError, RuntimeError, json.JSONDecodeError) as exc:
                last_exc = exc
                if attempt < self._max_retries - 1:
                    time.sleep(1.5 * (attempt + 1))
                continue
        raise RuntimeError(f"Databricks embedding request failed after retries: {last_exc}")
