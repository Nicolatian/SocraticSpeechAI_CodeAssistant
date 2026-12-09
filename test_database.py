import json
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
                database.log_login("learner-a", "2")
                self.assertTrue(database.log_conversation(
                    "learner-a",
                    "Question C",
                    "Answer C",
                    "loops-1",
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
                event_condition = connection.execute(
                    "SELECT condition_id FROM events WHERE event_type = 'login' "
                    "AND user_id = 'learner-a' ORDER BY event_id DESC LIMIT 1"
                ).fetchone()[0]

            self.assertEqual(event_ids, [1, 2, 3])
            self.assertEqual(event_count, 3)
            self.assertEqual(conversation_count, 3)
            self.assertEqual(
                [item["question"] for item in conversations],
                ["Question A", "Question C"],
            )
            self.assertEqual(conversations[1]["exercise_id"], "loops-1")
            self.assertEqual(foreign_key_errors, [])
            self.assertEqual(event_condition, "2")

    def test_code_run_persists_condition_confidence_and_belief(self):
        with tempfile.TemporaryDirectory() as directory:
            db_path = Path(directory) / "pear_logs.db"
            with patch.object(database, "DB_PATH", db_path):
                database.init_db()
                database.log_login("learner", "3")
                run_number = database.run_code(
                    "learner",
                    "print('hello')",
                    "loops-1",
                    75,
                    "It will print hello.",
                    "3",
                )
                with sqlite3.connect(db_path) as connection:
                    condition_id, submitted_code, details = connection.execute(
                        "SELECT condition_id, submitted_code, details FROM events "
                        "WHERE event_type = 'run_code'"
                    ).fetchone()

        self.assertEqual(run_number, 1)
        saved = json.loads(details)
        self.assertEqual(saved["condition_id"], "3")
        self.assertEqual(saved["exercise_id"], "loops-1")
        self.assertEqual(saved["confidence"], 75)
        self.assertEqual(saved["belief_text"], "It will print hello.")
        self.assertEqual(condition_id, "3")
        self.assertEqual(submitted_code, "print('hello')")
        self.assertNotIn("coding_exercise_category", saved)


if __name__ == "__main__":
    unittest.main()
