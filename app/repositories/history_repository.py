"""Historial/auditoría ligero en SQLite (stdlib sqlite3).

Guarda metadatos de cada optimización, nunca el CSV crudo:
id, timestamp UTC, request-id, tickers, risk_level, max_weight,
pesos resultado, duración y estado éxito/error.
"""

from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path


class HistoryRepository:
    def __init__(self, database_path: str) -> None:
        self._path = Path(database_path)
        self._lock = threading.Lock()
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self._path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        if str(self._path) != ":memory:":
            self._path.parent.mkdir(parents=True, exist_ok=True)
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS optimization_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT NOT NULL,
                    request_id TEXT NOT NULL,
                    tickers TEXT NOT NULL,
                    risk_level REAL,
                    max_weight REAL,
                    weights TEXT,
                    duration_ms REAL NOT NULL,
                    status TEXT NOT NULL,
                    error TEXT
                )
                """
            )

    def ping(self) -> bool:
        try:
            with self._lock, self._connect() as conn:
                conn.execute("SELECT 1").fetchone()
            return True
        except sqlite3.Error:
            return False

    def record(
        self,
        *,
        request_id: str,
        tickers: list[str],
        risk_level: float | None,
        max_weight: float | None,
        weights: dict | None,
        duration_ms: float,
        status: str,
        error: str | None = None,
    ) -> int:
        created_at = datetime.now(timezone.utc).isoformat()
        with self._lock, self._connect() as conn:
            cursor = conn.execute(
                """
                INSERT INTO optimization_history
                    (created_at, request_id, tickers, risk_level, max_weight,
                     weights, duration_ms, status, error)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    created_at,
                    request_id,
                    json.dumps(tickers),
                    risk_level,
                    max_weight,
                    json.dumps(weights) if weights is not None else None,
                    round(duration_ms, 2),
                    status,
                    error,
                ),
            )
            return int(cursor.lastrowid)

    def recent(self, limit: int) -> list[dict]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                """
                SELECT id, created_at, request_id, tickers, risk_level,
                       max_weight, weights, duration_ms, status, error
                FROM optimization_history
                ORDER BY id DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        items = []
        for row in rows:
            item = dict(row)
            item["tickers"] = json.loads(item["tickers"])
            item["weights"] = json.loads(item["weights"]) if item["weights"] else None
            items.append(item)
        return items
