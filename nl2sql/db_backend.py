from __future__ import annotations

import os
import queue
import threading
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any, Iterator

from .dynamic_schema import ColumnSchema, SchemaCatalog, TableSchema


@dataclass(frozen=True)
class DatabaseConfig:
    host: str = "localhost"
    port: int = 3306
    user: str = "root"
    password: str = ""
    database: str = "test"
    pool_size: int = 5
    connect_timeout: int = 5
    read_timeout: int = 15

    @classmethod
    def from_env(cls) -> "DatabaseConfig":
        return cls(
            host=_first_env("DB_HOST", "DBHOST", default="localhost"),
            port=int(_first_env("DB_PORT", default="3306")),
            user=_first_env("DB_USER", default="root"),
            password=_first_env("DB_PASSWORD", "DBPASSWORD", default=""),
            database=_first_env("DB_NAME", "DBNAME", default="test"),
            pool_size=max(1, int(_first_env("DB_POOL_SIZE", default="5"))),
            connect_timeout=max(1, int(_first_env("DB_CONNECT_TIMEOUT", default="5"))),
            read_timeout=max(1, int(_first_env("DB_READ_TIMEOUT", default="15"))),
        )


class MySQLConnectionPool:
    def __init__(self, config: DatabaseConfig):
        self.config = config
        self._pool: queue.LifoQueue = queue.LifoQueue(maxsize=config.pool_size)
        self._created = 0
        self._lock = threading.Lock()

    def _create_connection(self):
        try:
            import pymysql
        except ImportError as exc:
            raise RuntimeError("MySQL 支持需要安装 pymysql>=1.1") from exc
        return pymysql.connect(
            host=self.config.host,
            port=self.config.port,
            user=self.config.user,
            password=self.config.password,
            database=self.config.database,
            charset="utf8mb4",
            autocommit=True,
            connect_timeout=self.config.connect_timeout,
            read_timeout=self.config.read_timeout,
            write_timeout=self.config.read_timeout,
            cursorclass=pymysql.cursors.DictCursor,
        )

    def acquire(self):
        try:
            connection = self._pool.get_nowait()
            try:
                connection.ping(reconnect=True)
                return connection
            except Exception:
                connection.close()
                with self._lock:
                    self._created = max(0, self._created - 1)
        except queue.Empty:
            pass

        with self._lock:
            if self._created < self.config.pool_size:
                connection = self._create_connection()
                self._created += 1
                return connection
        connection = self._pool.get(timeout=self.config.connect_timeout)
        connection.ping(reconnect=True)
        return connection

    def release(self, connection, broken: bool = False) -> None:
        if broken:
            try:
                connection.close()
            finally:
                with self._lock:
                    self._created = max(0, self._created - 1)
            return
        try:
            self._pool.put_nowait(connection)
        except queue.Full:
            connection.close()
            with self._lock:
                self._created = max(0, self._created - 1)

    @contextmanager
    def connection(self) -> Iterator[Any]:
        connection = self.acquire()
        broken = False
        try:
            yield connection
        except Exception:
            broken = True
            raise
        finally:
            self.release(connection, broken=broken)

    def execute(self, sql: str, max_rows: int = 1000) -> list[dict[str, Any]]:
        with self.connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(sql)
                return list(cursor.fetchmany(max_rows))

    def explain(self, sql: str) -> list[dict[str, Any]]:
        with self.connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(f"EXPLAIN {sql}")
                return list(cursor.fetchall())

    def introspect_schema(self) -> SchemaCatalog:
        sql = """
        SELECT TABLE_NAME, COLUMN_NAME, DATA_TYPE
        FROM information_schema.COLUMNS
        WHERE TABLE_SCHEMA = %s
        ORDER BY TABLE_NAME, ORDINAL_POSITION
        """
        with self.connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(sql, (self.config.database,))
                rows = list(cursor.fetchall())
        grouped: dict[str, list[ColumnSchema]] = {}
        for row in rows:
            grouped.setdefault(row["TABLE_NAME"], []).append(
                ColumnSchema(row["COLUMN_NAME"], str(row["DATA_TYPE"]).upper())
            )
        if not grouped:
            raise RuntimeError(f"MySQL 数据库 {self.config.database} 中没有可用数据表")
        return SchemaCatalog(
            TableSchema(name, tuple(columns)) for name, columns in grouped.items()
        )

    def close(self) -> None:
        while True:
            try:
                connection = self._pool.get_nowait()
            except queue.Empty:
                break
            try:
                connection.close()
            finally:
                with self._lock:
                    self._created = max(0, self._created - 1)


def _first_env(*names: str, default: str) -> str:
    for name in names:
        value = os.environ.get(name)
        if value is not None and value != "":
            return value
    return default

