"""Thin PostgreSQL access layer built on the `psql` client.

Using psql keeps the project free of Python database drivers: anything that can run
`psql` can build the warehouse. Results come back through COPY ... TO STDOUT as CSV.
"""

from __future__ import annotations

import logging
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

import pandas as pd

log = logging.getLogger(__name__)


class DBError(RuntimeError):
    pass


class DB:
    def __init__(self, host: str, port: int, user: str, dbname: str):
        self.host = os.environ.get("PGHOST", host)
        self.port = int(os.environ.get("PGPORT", port))
        self.user = os.environ.get("PGUSER", user)
        self.dbname = os.environ.get("PGDATABASE", dbname)
        if shutil.which("psql") is None:
            raise DBError("psql not found on PATH. Install the PostgreSQL client tools.")

    @classmethod
    def from_config(cls, cfg: dict) -> "DB":
        d = cfg["database"]
        return cls(d["host"], d["port"], d["user"], d["dbname"])

    def _cmd(self, dbname: str | None = None) -> list[str]:
        return ["psql", "-X", "-q", "-v", "ON_ERROR_STOP=1", "-h", self.host, "-p", str(self.port),
                "-U", self.user, "-d", dbname or self.dbname]

    def _run(self, args: list[str], stdin: str | None = None, dbname: str | None = None) -> str:
        proc = subprocess.run(self._cmd(dbname) + args, input=stdin, capture_output=True, text=True)
        if proc.returncode != 0:
            raise DBError(proc.stderr.strip() or proc.stdout.strip())
        return proc.stdout

    # ---------------- statements ----------------
    def execute(self, sql: str, variables: dict | None = None) -> None:
        """Run one or more SQL statements. `variables` become psql :vars (use :'name' for text)."""
        args = []
        for k, v in (variables or {}).items():
            args += ["-v", f"{k}={v}"]
        self._run(args, stdin=sql)

    def run_file(self, path: str | Path, variables: dict | None = None) -> None:
        log.info("Running %s", Path(path).name)
        self.execute(Path(path).read_text(), variables)

    def scalar(self, sql: str):
        out = self._run(["-At", "-c", sql]).strip()
        return out if out != "" else None

    def query_df(self, sql: str, dtype: dict | None = None, chunksize: int | None = None,
                 categorical: list[str] | None = None) -> pd.DataFrame:
        """Run a query and return a DataFrame. Rows stream through a temporary CSV file, so a
        large result is never held in memory twice (as text and as a frame)."""
        sql = sql.strip().rstrip(";")
        with tempfile.NamedTemporaryFile(mode="w+", suffix=".csv", delete=False) as tmp:
            path = tmp.name
        try:
            with open(path, "w") as fh:
                proc = subprocess.run(
                    self._cmd() + ["-c", f"COPY ({sql}) TO STDOUT WITH (FORMAT csv, HEADER true)"],
                    stdout=fh, stderr=subprocess.PIPE, text=True)
            if proc.returncode != 0:
                raise DBError(proc.stderr.strip())
            if os.path.getsize(path) == 0:
                return pd.DataFrame()
            if not chunksize:
                return pd.read_csv(path, dtype=dtype, low_memory=False)
            # read in chunks and shrink each one before keeping it, to bound peak memory
            parts = []
            for chunk in pd.read_csv(path, dtype=dtype, chunksize=chunksize, low_memory=False):
                for c in categorical or []:
                    chunk[c] = chunk[c].astype("category")
                parts.append(chunk)
            df = pd.concat(parts, ignore_index=True)
            for c in categorical or []:   # concat of differing categories falls back to object
                df[c] = df[c].astype("category")
            return df
        finally:
            os.unlink(path)

    def copy_in(self, table: str, csv_path: str | Path, columns: list[str] | None = None) -> None:
        cols = f"({', '.join(columns)})" if columns else ""
        path = str(Path(csv_path).resolve()).replace("'", "''")
        self._run(["-c", f"\\copy {table}{cols} FROM '{path}' WITH (FORMAT csv, HEADER true)"])

    # ---------------- database lifecycle ----------------
    def ensure_database(self) -> None:
        exists = self._run(["-At", "-c", f"SELECT 1 FROM pg_database WHERE datname = '{self.dbname}'"],
                           dbname="postgres").strip()
        if not exists:
            log.info("Creating database %s", self.dbname)
            self._run(["-c", f'CREATE DATABASE "{self.dbname}"'], dbname="postgres")
