"""Persistent storage implementations."""

from .sqlite import SQLiteStore


def create_store(settings):
    if getattr(settings, "database_url", None):
        from .postgres import PostgresStore

        return PostgresStore(settings.database_url)
    return SQLiteStore(settings.database_path)
