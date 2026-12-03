from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
import sqlite3

from dotenv import load_dotenv

load_dotenv()

DB_PATH = os.getenv("DB_PATH", "botdatabase.db")


@dataclass(frozen=True)
class PunishmentConfig:
    mute_threshold: int = 3
    mute_minutes: int = 30
    kick_threshold: int = 6
    ban_threshold: int = 8


@dataclass(frozen=True)
class WarningRecord:
    warning_id: int
    reason: str
    warned_by: int
    timestamp: str


class Database:
    def __init__(self, path: str = DB_PATH) -> None:
        db_file = Path(path)
        if db_file.parent and str(db_file.parent) != ".":
            db_file.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(db_file)
        self._init_schema()

    def _init_schema(self) -> None:
        with self._conn:
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS admins (
                    guild_id INTEGER,
                    user_id INTEGER,
                    UNIQUE(guild_id, user_id)
                )
                """
            )
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS members (
                    guild_id INTEGER,
                    user_id INTEGER,
                    UNIQUE(guild_id, user_id)
                )
                """
            )
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS warnings (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    guild_id INTEGER,
                    user_id INTEGER,
                    reason VARCHAR(50),
                    warned_by INTEGER,
                    timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS guild_punishments (
                    guild_id INTEGER PRIMARY KEY,
                    mute_threshold INTEGER DEFAULT 3,
                    mute_minutes INTEGER DEFAULT 30,
                    kick_threshold INTEGER DEFAULT 6,
                    ban_threshold INTEGER DEFAULT 8
                )
                """
            )
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS guild_settings (
                    guild_id INTEGER PRIMARY KEY,
                    welcome_channel_id INTEGER
                )
                """
            )

    def is_admin(self, guild_id: int, user_id: int) -> bool:
        row = self._conn.execute(
            "SELECT 1 FROM admins WHERE guild_id = ? AND user_id = ?",
            (guild_id, user_id),
        ).fetchone()
        return row is not None

    def add_admin(self, guild_id: int, user_id: int) -> None:
        with self._conn:
            self._conn.execute(
                "INSERT OR IGNORE INTO admins (guild_id, user_id) VALUES (?, ?)",
                (guild_id, user_id),
            )

    def remove_admin(self, guild_id: int, user_id: int) -> None:
        with self._conn:
            self._conn.execute(
                "DELETE FROM admins WHERE guild_id = ? AND user_id = ?",
                (guild_id, user_id),
            )

    def add_member(self, guild_id: int, user_id: int) -> None:
        with self._conn:
            self._conn.execute(
                "INSERT OR IGNORE INTO members (guild_id, user_id) VALUES (?, ?)",
                (guild_id, user_id),
            )

    def remove_member(self, guild_id: int, user_id: int) -> None:
        with self._conn:
            self._conn.execute(
                "DELETE FROM members WHERE guild_id = ? AND user_id = ?",
                (guild_id, user_id),
            )

    def add_warning(self, guild_id: int, user_id: int, reason: str, warned_by: int) -> int:
        with self._conn:
            self._conn.execute(
                "INSERT INTO warnings (guild_id, user_id, reason, warned_by) VALUES (?, ?, ?, ?)",
                (guild_id, user_id, reason, warned_by),
            )
        return self.get_warning_count(guild_id, user_id)

    def get_warnings(self, guild_id: int, user_id: int) -> list[WarningRecord]:
        rows = self._conn.execute(
            """
            SELECT id, reason, warned_by, timestamp
            FROM warnings
            WHERE guild_id = ? AND user_id = ?
            ORDER BY timestamp DESC
            """,
            (guild_id, user_id),
        ).fetchall()
        return [WarningRecord(*row) for row in rows]

    def get_warning_count(self, guild_id: int, user_id: int) -> int:
        row = self._conn.execute(
            "SELECT COUNT(*) FROM warnings WHERE guild_id = ? AND user_id = ?",
            (guild_id, user_id),
        ).fetchone()
        return int(row[0]) if row else 0

    def delete_warning(self, guild_id: int, user_id: int, warning_id: int) -> bool:
        with self._conn:
            cursor = self._conn.execute(
                "DELETE FROM warnings WHERE id = ? AND guild_id = ? AND user_id = ?",
                (warning_id, guild_id, user_id),
            )
        return cursor.rowcount > 0

    def clear_warnings(self, guild_id: int, user_id: int) -> int:
        with self._conn:
            cursor = self._conn.execute(
                "DELETE FROM warnings WHERE guild_id = ? AND user_id = ?",
                (guild_id, user_id),
            )
        return cursor.rowcount

    def get_punishment_config(self, guild_id: int) -> PunishmentConfig:
        row = self._conn.execute(
            """
            SELECT mute_threshold, mute_minutes, kick_threshold, ban_threshold
            FROM guild_punishments
            WHERE guild_id = ?
            """,
            (guild_id,),
        ).fetchone()
        return PunishmentConfig(*row) if row else PunishmentConfig()

    def set_punishment_config(self, guild_id: int, config: PunishmentConfig) -> None:
        with self._conn:
            self._conn.execute(
                """
                INSERT OR REPLACE INTO guild_punishments
                (guild_id, mute_threshold, mute_minutes, kick_threshold, ban_threshold)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    guild_id,
                    config.mute_threshold,
                    config.mute_minutes,
                    config.kick_threshold,
                    config.ban_threshold,
                ),
            )

    def get_welcome_channel_id(self, guild_id: int) -> int | None:
        row = self._conn.execute(
            "SELECT welcome_channel_id FROM guild_settings WHERE guild_id = ?",
            (guild_id,),
        ).fetchone()
        return row[0] if row else None

    def set_welcome_channel_id(self, guild_id: int, channel_id: int) -> None:
        with self._conn:
            self._conn.execute(
                "INSERT OR REPLACE INTO guild_settings (guild_id, welcome_channel_id) VALUES (?, ?)",
                (guild_id, channel_id),
            )

    def close(self) -> None:
        self._conn.close()


db = Database()