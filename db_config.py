import os
import sqlite3
from pathlib import Path
from dotenv import load_dotenv
import mysql.connector
from mysql.connector import Error as MySQLError

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


class SQLiteCursorWrapper:
    """Wraps sqlite3.Cursor to support MySQL-style %s placeholders and dictionary=True rows."""

    def __init__(self, cursor, dictionary=False):
        self._cursor = cursor
        self._dictionary = dictionary

    @staticmethod
    def _adapt_query(query):
        return query.replace("%s", "?")

    def execute(self, query, params=None):
        adapted = self._adapt_query(query)
        if params is None:
            return self._cursor.execute(adapted)
        return self._cursor.execute(adapted, params)

    def executemany(self, query, seq_of_params):
        return self._cursor.executemany(self._adapt_query(query), seq_of_params)

    def fetchone(self):
        row = self._cursor.fetchone()
        if row is None:
            return None
        return dict(row) if self._dictionary else tuple(row)

    def fetchall(self):
        rows = self._cursor.fetchall()
        if self._dictionary:
            return [dict(r) for r in rows]
        return [tuple(r) for r in rows]

    @property
    def lastrowid(self):
        return self._cursor.lastrowid

    @property
    def rowcount(self):
        return self._cursor.rowcount

    def close(self):
        self._cursor.close()


class SQLiteConnectionWrapper:
    """Wraps sqlite3.Connection to match the mysql-connector interface used by Flask routes."""

    backend = "sqlite"

    def __init__(self, db_path):
        self._conn = sqlite3.connect(str(db_path))
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA foreign_keys = ON;")

    def cursor(self, dictionary=False):
        return SQLiteCursorWrapper(self._conn.cursor(), dictionary=dictionary)

    def commit(self):
        self._conn.commit()

    def rollback(self):
        self._conn.rollback()

    def is_connected(self):
        return True

    def close(self):
        self._conn.close()


def _get_mysql_connection():
    """Attempts to connect to MySQL using environment variables."""
    connection = mysql.connector.connect(
        host=os.environ.get("MYSQL_HOST", "localhost"),
        port=int(os.environ.get("MYSQL_PORT", 3306)),
        user=os.environ.get("MYSQL_USER", "root"),
        password=os.environ.get("MYSQL_PASSWORD", "root"),
        database=os.environ.get("MYSQL_DATABASE", "ClubOpsDB"),
    )
    if connection.is_connected():
        connection.backend = "mysql"
        return connection
    return None


def _get_sqlite_connection():
    """Connects to the local SQLite database, auto-seeding on first launch if missing."""
    rel_path = os.environ.get("SQLITE_PATH", "database/clubops_demo.db")
    db_path = Path(rel_path)
    if not db_path.is_absolute():
        db_path = BASE_DIR / db_path

    needs_init = not db_path.exists() or db_path.stat().st_size == 0
    if needs_init:
        from init_db import init_sqlite
        init_sqlite(db_path)

    return SQLiteConnectionWrapper(db_path)


def get_connection():
    """
    Establishes and returns a database connection.
    Supports DB_BACKEND='mysql', 'sqlite', or 'auto' (MySQL first, SQLite fallback).
    """
    backend = os.environ.get("DB_BACKEND", "auto").strip().lower()

    if backend == "sqlite":
        return _get_sqlite_connection()

    if backend == "mysql":
        try:
            return _get_mysql_connection()
        except MySQLError as e:
            print(f"Error connecting to MySQL: {e}")
            return None

    # Auto mode: prefer MySQL when available, fall back to SQLite demo DB
    try:
        conn = _get_mysql_connection()
        if conn:
            return conn
    except MySQLError:
        pass

    return _get_sqlite_connection()
