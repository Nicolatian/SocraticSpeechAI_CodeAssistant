import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import database


class LegacyDatabaseMigrationTests(unittest.TestCase):
    def test_migrates_composite_ids_before_logging(self):
        with tempfile.TemporaryDirectory() as directory:
            db_path = Path(directory) / "pear_logs.db"
            with sqlite3.connect(db_path) as connection:
                connection.executescript("""
                    CREATE TABLE users (
                        user_id TEXT PRIMARY KEY,
                        first_login DATETIME DEFAULT CURRENT_TIMESTAMP,
                        last_login DATETIME DEFAULT CURRENT_TIMESTAMP,
                        run_count INTEGER NOT NULL DEFAULT 0
                    );
                    CREATE TABLE events (
                        event_id INTEGER NOT NULL,
                        user_id TEXT NOT NULL,
                        event_type TEXT NOT NULL,
                        details TEXT NOT NULL DEFAULT '{}',
                        created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                        PRIMARY KEY (user_id, event_id),
                        FOREIGN KEY (user_id) REFERENCES users(user_id)
                    );
                    CREATE TABLE conversations (
                        conversation_id INTEGER NOT NULL,
                        user_id TEXT NOT NULL,
                        exercise_id TEXT,
                        question TEXT NOT NULL,
                        answer TEXT NOT NULL,
                        created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                        PRIMARY KEY (user_id, conversation_id),
                        FOREIGN KEY (user_id) REFERENCES users(user_id)
                    );
                    INSERT INTO users (user_id) VALUES ('learner-a'), ('learner-b');
                    INSERT INTO events
                        (event_id, user_id, event_type, details, created_at)
                    VALUES
                        (1, 'learner-a', 'login', '{}', '2026-01-01 10:00:00'),
                        (1, 'learner-b', 'login', '{}', '2026-01-01 10:01:00');
                    INSERT INTO conversations
                        (conversation_id, user_id, exercise_id, question, answer)
                    VALUES
                        (1, 'learner-a', 'loops', 'Question A', 'Answer A'),
                        (1, 'learner-b', 'loops', 'Question B', 'Answer B');
                """)

            with patch.object(database, "DB_PATH", db_path):
                database.init_db()
                database.log_login("learner-a")
                self.assertTrue(database.log_conversation(
                    "learner-a", "Question C", "Answer C", "loops"
                ))
                conversations = database.get_conversations("learner-a")

            with sqlite3.connect(db_path) as connection:
                event_ids = [
                    row[0] for row in connection.execute(
                        "SELECT event_id FROM events ORDER BY event_id"
                    )
                ]
                event_count = connection.execute(
                    "SELECT COUNT(*) FROM events"
                ).fetchone()[0]
                conversation_count = connection.execute(
                    "SELECT COUNT(*) FROM conversations"
                ).fetchone()[0]
                foreign_key_errors = connection.execute(
                    "PRAGMA foreign_key_check"
                ).fetchall()

            self.assertEqual(event_ids, [1, 2, 3])
            self.assertEqual(event_count, 3)
            self.assertEqual(conversation_count, 3)
            self.assertEqual(
                [item["question"] for item in conversations],
                ["Question A", "Question C"],
            )
            self.assertEqual(foreign_key_errors, [])


if __name__ == "__main__":
    unittest.main()
