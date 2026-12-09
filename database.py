
import sqlite3
import json
import math
from contextlib import closing
from pathlib import Path

# Database is created next to this Python file
DB_PATH = Path(__file__).with_name("pear_logs.db")


def _validate_condition_id(condition_id):
    if condition_id is not None and (
        not isinstance(condition_id, str)
        or condition_id not in {"1", "2", "3"}
    ):
        raise ValueError("Invalid condition ID.")


def _migrate_legacy_id_table(
    connection, table, id_column, columns, order_by, create_statement
):
    primary_key = [
        row[1]
        for row in connection.execute(f"PRAGMA table_info({table})")
        if row[5]
    ]
    if primary_key == [id_column]:
        return

    migrated_table = f"{table}_migrated"
    connection.execute(create_statement.replace("{table}", migrated_table))
    column_list = ", ".join(columns)
    connection.execute(f"""
        INSERT INTO {migrated_table} ({column_list})
        SELECT {column_list} FROM {table}
        ORDER BY {order_by}
    """)
    connection.execute(f"DROP TABLE {table}")
    connection.execute(f"ALTER TABLE {migrated_table} RENAME TO {table}")


def init_db():
    with closing(sqlite3.connect(DB_PATH)) as connection, connection:
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("""
            CREATE TABLE IF NOT EXISTS users (
                user_id TEXT PRIMARY KEY,
                first_login DATETIME DEFAULT CURRENT_TIMESTAMP,
                last_login DATETIME DEFAULT CURRENT_TIMESTAMP,
                run_count INTEGER NOT NULL DEFAULT 0
            )
        """)
        user_columns = {
            row[1] for row in connection.execute("PRAGMA table_info(users)")
        }
        if "run_count" not in user_columns:
            connection.execute(
                "ALTER TABLE users ADD COLUMN run_count INTEGER NOT NULL DEFAULT 0"
            )
        connection.execute("""
            CREATE TABLE IF NOT EXISTS events (
                event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id TEXT NOT NULL,
                event_type TEXT NOT NULL,
                details TEXT NOT NULL DEFAULT '{}',
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                condition_id TEXT,
                submitted_code TEXT,
                FOREIGN KEY (user_id) REFERENCES users(user_id)
            )
        """)
        event_columns = {
            row[1] for row in connection.execute("PRAGMA table_info(events)")
        }
        for column in ("condition_id", "submitted_code"):
            if column not in event_columns:
                connection.execute(f"ALTER TABLE events ADD COLUMN {column} TEXT")
        _migrate_legacy_id_table(
            connection,
            "events",
            "event_id",
            (
                "user_id",
                "event_type",
                "details",
                "created_at",
                "condition_id",
                "submitted_code",
            ),
            "created_at, user_id, event_id",
            """
                CREATE TABLE {table} (
                    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    details TEXT NOT NULL DEFAULT '{}',
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    condition_id TEXT,
                    submitted_code TEXT,
                    FOREIGN KEY (user_id) REFERENCES users(user_id)
                )
            """,
        )
        connection.execute("""
            CREATE TABLE IF NOT EXISTS conversations (
                conversation_id INTEGER NOT NULL,
                user_id TEXT NOT NULL,
                exercise_id TEXT,
                question TEXT NOT NULL,
                answer TEXT NOT NULL,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (user_id, conversation_id),
                FOREIGN KEY (user_id) REFERENCES users(user_id)
            )
        """)
        conversation_columns = {
            row[1] for row in connection.execute("PRAGMA table_info(conversations)")
        }
        if "exercise_id" not in conversation_columns:
            connection.execute("ALTER TABLE conversations ADD COLUMN exercise_id TEXT")
        conversation_primary_key = [
            row[1]
            for row in sorted(
                connection.execute("PRAGMA table_info(conversations)"),
                key=lambda row: row[5],
            )
            if row[5]
        ]
        if conversation_primary_key != ["user_id", "conversation_id"]:
            connection.execute("ALTER TABLE conversations RENAME TO conversations_old")
            connection.execute("""
                CREATE TABLE conversations (
                    conversation_id INTEGER NOT NULL,
                    user_id TEXT NOT NULL,
                    exercise_id TEXT,
                    question TEXT NOT NULL,
                    answer TEXT NOT NULL,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    PRIMARY KEY (user_id, conversation_id),
                    FOREIGN KEY (user_id) REFERENCES users(user_id)
                )
            """)
            connection.execute("""
                INSERT INTO conversations (
                    conversation_id, user_id, exercise_id, question, answer,
                    created_at
                )
                SELECT ROW_NUMBER() OVER (
                    PARTITION BY user_id ORDER BY created_at, conversation_id
                ), user_id, exercise_id, question, answer, created_at
                FROM conversations_old
            """)
            connection.execute("DROP TABLE conversations_old")


def log_login(user_id, condition_id=None):
    _validate_condition_id(condition_id)

    with closing(sqlite3.connect(DB_PATH)) as connection, connection:
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("""
            INSERT INTO users (user_id)
            VALUES (?)
            ON CONFLICT(user_id)
            DO UPDATE SET last_login = CURRENT_TIMESTAMP
        """, (user_id,))
        connection.execute("""
            INSERT INTO events (user_id, event_type, details, condition_id)
            VALUES (?, ?, ?, ?)
        """, (
            user_id,
            "login",
            json.dumps({"condition_id": condition_id}, ensure_ascii=False),
            condition_id,
        ))



def run_code(
    user_id,
    submitted_code,
    exercise_id,
    confidence,
    belief_text,
    condition_id=None,
    compiled_code=None,
    code_works=None,
):
    if (
        isinstance(confidence, bool)
        or not isinstance(confidence, (int, float))
        or not math.isfinite(confidence)
        or not 0 <= confidence <= 100
        or not isinstance(belief_text, str)
        or not isinstance(submitted_code, str)
        or (compiled_code is not None and not isinstance(compiled_code, str))
        or (code_works is not None and not isinstance(code_works, bool))
    ):
        raise ValueError("Invalid code run completion information.")
    _validate_condition_id(condition_id)

    with closing(sqlite3.connect(DB_PATH)) as connection, connection:
        connection.execute("PRAGMA foreign_keys = ON")
        updated_user = connection.execute("""
            UPDATE users
            SET run_count = run_count + 1
            WHERE user_id = ?
        """, (user_id,))
        if updated_user.rowcount == 0:
            return None

        run_number = connection.execute(
            "SELECT run_count FROM users WHERE user_id = ?", (user_id,)
        ).fetchone()[0]

        connection.execute("""
            INSERT INTO events (
                user_id, event_type, details, condition_id, submitted_code
            )
            VALUES (?, ?, ?, ?, ?)
        """, (
            user_id,
            "run_code",
            json.dumps({
                "exercise_id": exercise_id,
                "condition_id": condition_id,
                "run_number": run_number,
                "confidence": round(confidence, 1),
                "belief_text": belief_text,
                **(
                    {"compiled_code": compiled_code, "code_works": code_works}
                    if compiled_code is not None and code_works is not None
                    else {}
                ),
            }),
            condition_id,
            submitted_code,
        ))

        return run_number



def get_run_count(user_id):
    """Return a user's total code-run count, or None if the user does not exist."""
    with sqlite3.connect(DB_PATH) as connection:
        row = connection.execute(
            "SELECT run_count FROM users WHERE user_id = ?", (user_id,)
        ).fetchone()
        return row[0] if row is not None else None

def log_event(user_id, event_type, details=None):
    details = details or {}
    condition_id = details.get("condition_id")
    submitted_code = details.get("submitted_code")
    _validate_condition_id(condition_id)
    if submitted_code is not None and not isinstance(submitted_code, str):
        raise ValueError("Submitted code must be a string.")

    with closing(sqlite3.connect(DB_PATH)) as connection, connection:
        connection.execute("PRAGMA foreign_keys = ON")
        user = connection.execute(
            "SELECT user_id FROM users WHERE user_id = ?", (user_id,)
        ).fetchone()
        if user is None:
            return False
        connection.execute("""
            INSERT INTO events (
                user_id, event_type, details, condition_id, submitted_code
            )
            VALUES (?, ?, ?, ?, ?)
        """, (
            user_id,
            event_type,
            json.dumps(details, ensure_ascii=False),
            condition_id,
            submitted_code,
        ))
        return True


def log_conversation(
    user_id,
    question,
    answer,
    exercise_id=None,
):
    """Save a completed user question and Pear Programmer answer."""

    with closing(sqlite3.connect(DB_PATH)) as connection, connection:
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("BEGIN IMMEDIATE")
        cursor = connection.execute("""
            INSERT INTO conversations (
                conversation_id, user_id, exercise_id, question, answer
            )
            SELECT COALESCE((
                SELECT MAX(conversation_id) FROM conversations
                WHERE user_id = users.user_id
            ), 0) + 1, user_id, ?, ?, ?
            FROM users WHERE user_id = ?
        """, (exercise_id, question, answer, user_id))
        return cursor.rowcount > 0


def get_conversations(user_id, limit=100):
    """Return a user's most recent saved conversations, oldest first."""
    if not isinstance(limit, int) or isinstance(limit, bool) or limit < 1:
        raise ValueError("limit must be a positive integer")

    with sqlite3.connect(DB_PATH) as connection:
        connection.row_factory = sqlite3.Row
        rows = connection.execute("""
            SELECT
                conversation_id,
                user_id,
                exercise_id,
                question,
                answer,
                created_at
            FROM (
                SELECT
                    conversation_id,
                    user_id,
                    exercise_id,
                    question,
                    answer,
                    created_at
                FROM conversations
                WHERE user_id = ?
                ORDER BY conversation_id DESC
                LIMIT ?
            )
            ORDER BY conversation_id ASC
        """, (user_id, limit)).fetchall()
        return [dict(row) for row in rows]


# Create database and tables when the module is initialized
init_db()
