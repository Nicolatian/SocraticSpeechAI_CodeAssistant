
import sqlite3
import json
import csv
from pathlib import Path
from urllib.parse import quote

from show_logs import _format_conversation

# Paths
BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "pear_logs.db"
EXPORT_DIR = BASE_DIR / "pear_exports"
PARTICIPANT_IDS = ("01", "02", "03", "04")
PARTICIPANT_IDS_SQL = ", ".join(f"'{user_id}'" for user_id in PARTICIPANT_IDS)
RECENT_DATES_SQL = "date(created_at) BETWEEN date('now', '-1 day') AND date('now')"
CONDITION_LABELS = {"1": "A", "2": "B", "3": "C"}

EXPORT_DIR.mkdir(exist_ok=True)

# Connect to database
connection = sqlite3.connect(DB_PATH)
connection.row_factory = sqlite3.Row

conversation_columns = {
    row["name"] for row in connection.execute("PRAGMA table_info(conversations)")
}

# Retrieve all database information
data = {
    "users": [
        dict(row) for row in connection.execute(f"""
            SELECT * FROM users
            WHERE user_id IN ({PARTICIPANT_IDS_SQL})
               OR lower(user_id) = 'pilot'
            ORDER BY user_id
        """)
    ],
    "events": [
        dict(row) for row in connection.execute(f"""
            SELECT * FROM events
            WHERE (
                user_id IN ({PARTICIPANT_IDS_SQL})
                AND {RECENT_DATES_SQL}
                AND condition_id IN ('1', '2', '3')
            ) OR lower(user_id) = 'pilot'
            ORDER BY event_id
        """)
    ],
    "conversations": [
        dict(row) for row in connection.execute(f"""
            SELECT * FROM conversations
            WHERE (
                user_id IN ({PARTICIPANT_IDS_SQL})
                AND {RECENT_DATES_SQL}
            ) OR lower(user_id) = 'pilot'
            ORDER BY user_id, conversation_id
        """)
    ]
}
conversation_events = [
    dict(row) for row in connection.execute(f"""
        SELECT event_id, user_id, event_type, details, created_at,
               condition_id, submitted_code
        FROM events
        WHERE user_id IN ({PARTICIPANT_IDS_SQL})
           OR lower(user_id) = 'pilot'
        ORDER BY event_id
    """)
]
if "exercise_id" not in conversation_columns:
    for conversation in data["conversations"]:
        conversation["exercise_id"] = None
for conversation in data["conversations"]:
    conversation["condition_id"] = _format_conversation(
        conversation, conversation_events
    )["Condition ID"]

# Add code-run and transcription-analysis fields to event exports.
for event in data["events"]:
    details = json.loads(event["details"] or "{}")
    is_code_run = event["event_type"] == "run_code"
    is_hviske_analysis = event["event_type"] == "hviske_analysis"
    analysis = details.get("analysis", {}) if is_hviske_analysis else {}
    model_outputs = analysis.get("model_outputs", {})
    aelaectra = model_outputs.get("aelaectra", {})
    mow_disfluency = model_outputs.get("mow_disfluency", {})
    event.update({
        "run_number": details.get("run_number") if is_code_run else None,
        "exercise_id": (
            details.get("exercise_id")
            if is_code_run or is_hviske_analysis
            else None
        ),
        "started_at": (
            details.get("started_at", event["created_at"]) if is_code_run else None
        ),
        "completed": details.get("completed") if is_code_run else None,
        "completed_at": details.get("completed_at") if is_code_run else None,
        "duration_seconds": details.get("duration_seconds") if is_code_run else None,
        "transcription": (
            details.get("transcription") if is_hviske_analysis else None
        ),
        "aelaectra_classification": (
            aelaectra.get("classification") if is_hviske_analysis else None
        ),
        "aelaectra_confidence": (
            aelaectra.get("confidence") if is_hviske_analysis else None
        ),
        "aelaectra_scores": (
            aelaectra.get("scores") if is_hviske_analysis else None
        ),
        "mow_filled_pauses": (
            mow_disfluency.get("fillers") if is_hviske_analysis else None
        ),
        "mow_repetitions": (
            mow_disfluency.get("repetitions") if is_hviske_analysis else None
        ),
        "mow_revisions": (
            mow_disfluency.get("revisions") if is_hviske_analysis else None
        ),
        "mow_partial_words": (
            mow_disfluency.get("partial_words") if is_hviske_analysis else None
        ),
        "weighted_support_score": (
            analysis.get("weighted_support_score") if is_hviske_analysis else None
        ),
    })
    event["condition_label"] = CONDITION_LABELS.get(event["condition_id"])

event_columns_first = (
    "event_id",
    "user_id",
    "condition_id",
    "condition_label",
    "event_type",
    "created_at",
)
data["events"] = [
    {
        **{key: event[key] for key in event_columns_first},
        **{
            key: value
            for key, value in event.items()
            if key not in event_columns_first
        },
    }
    for event in data["events"]
]

question_counts = {}
for conversation in data["conversations"]:
    user_id = conversation["user_id"]
    question_counts[user_id] = question_counts.get(user_id, 0) + 1

# Add question count to each user
for user in data["users"]:
    user["question_count"] = question_counts.get(user["user_id"], 0)
    
connection.close()

# ----------------------------------
# Export everything to one JSON file
# ----------------------------------

json_path = EXPORT_DIR / "pear_logs.json"

with open(json_path, "w", encoding="utf-8") as file:
    json.dump(data, file, indent=4, ensure_ascii=False)

print(f"JSON exported: {json_path}")


# ----------------------------------
# Export each table to a CSV file
# ----------------------------------

def csv_row(row):
    return {
        key: (
            json.dumps(value, ensure_ascii=False)
            if isinstance(value, (dict, list))
            else value
        )
        for key, value in row.items()
    }


for table_name, rows in data.items():

    csv_path = EXPORT_DIR / f"{table_name}.csv"

    if rows:
        fieldnames = list(rows[0].keys())

        with open(csv_path, "w", newline="", encoding="utf-8-sig") as file:
            writer = csv.DictWriter(file, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(csv_row(row) for row in rows)

    else:
        print(f"No data in {table_name}, CSV not created.")
        continue

    print(f"CSV exported: {csv_path}")

event_fieldnames = (
    list(data["events"][0])
    if data["events"]
    else list(event_columns_first)
)
for condition_id, condition_label in CONDITION_LABELS.items():
    rows = [
        event
        for event in data["events"]
        if event["condition_id"] == condition_id
    ]
    csv_path = EXPORT_DIR / f"events_condition_{condition_label}.csv"
    with open(csv_path, "w", newline="", encoding="utf-8-sig") as file:
        writer = csv.DictWriter(file, fieldnames=event_fieldnames)
        writer.writeheader()
        writer.writerows(csv_row(row) for row in rows)
    print(f"Condition {condition_label} events exported: {csv_path}")


# Export conversations separately by exercise ID as well as in the combined CSV.
conversations_by_exercise = {}
for conversation in data["conversations"]:
    exercise_id = conversation["exercise_id"]
    if exercise_id is not None:
        conversations_by_exercise.setdefault(exercise_id, []).append(conversation)

expected_conversation_exports = set()
for exercise_id, rows in sorted(conversations_by_exercise.items()):
    safe_exercise_id = quote(exercise_id, safe="")
    csv_path = EXPORT_DIR / f"conversations_{safe_exercise_id}.csv"
    expected_conversation_exports.add(csv_path)
    with open(csv_path, "w", newline="", encoding="utf-8-sig") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
    print(f"Exercise conversations exported: {csv_path}")

for csv_path in EXPORT_DIR.glob("conversations_*.csv"):
    if csv_path not in expected_conversation_exports:
        csv_path.unlink()


print("\nExport completed successfully!")
