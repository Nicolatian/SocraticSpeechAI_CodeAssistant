import argparse
import json
import sqlite3
from pathlib import Path

from database import init_db


DB_PATH = Path(__file__).with_name("pear_logs.db")


def _format_event(row, verified, related):
    details = json.loads(row["details"] or "{}")
    analysis = details.get("analysis") or related.get("analysis") or {}
    model_outputs = analysis.get("model_outputs") or {}
    aelaectra = model_outputs.get("aelaectra") or {}
    mow = model_outputs.get("mow_disfluency") or {}
    disfluency_counts = analysis.get("disfluency_counts") or {}
    silero_vad = details.get("silero_vad") or related.get("silero_vad") or {}
    exercise_id = details.get("exercise_id")

    return {
        "Condition ID": (
            row["condition_id"]
            or details.get("condition_id")
            or related.get("condition_id")
        ),
        "Exercise ID": exercise_id,
        "User ID": row["user_id"],
        "Submitted code": (
            row["submitted_code"]
            or details.get("submitted_code", details.get("code"))
            or related.get("submitted_code")
        ),
        "Code Run number": details.get("run_number", related.get("run_number")),
        "Confidence": details.get("confidence", related.get("confidence")),
        "Belief-Text": details.get("belief_text", related.get("belief_text")),
        "Question": details.get(
            "question", details.get("transcription", related.get("question"))
        ),
        "Event ID": row["event_id"],
        "Event type": row["event_type"],
        "Event timestamp": row["created_at"],
        "Aelaectra classification": aelaectra.get(
            "classification",
            analysis.get("classification", details.get("classification")),
        ),
        "Aelaectra confidence": (
            aelaectra.get("confidence", analysis.get("confidence"))
        ),
        "Aelaectra scores": aelaectra.get("scores"),
        "Mow filled pauses": mow.get(
            "fillers", disfluency_counts.get("filled_pauses")
        ),
        "Mow repetitions": mow.get(
            "repetitions", disfluency_counts.get("repetitions")
        ),
        "Mow revisions": mow.get(
            "revisions", disfluency_counts.get("revisions")
        ),
        "Mow partial words": mow.get(
            "partial_words", disfluency_counts.get("partial_words")
        ),
        "SileroVad pause duration": silero_vad.get(
            "pauses_durations", silero_vad.get("pause_duration")
        ),
        "Weighted support score": analysis.get(
            "weighted_support_score",
            details.get(
                "weighted_support_score", related.get("weighted_support_score")
            ),
        ),
        "IF exercise_solution_verified event for this user and exercise": (
            (row["user_id"], exercise_id) in verified
        ),
    }


def main():
    parser = argparse.ArgumentParser(description="Print saved user logs.")
    parser.add_argument("--user-id")
    parser.add_argument("--event-type")
    args = parser.parse_args()

    init_db()
    with sqlite3.connect(DB_PATH) as connection:
        connection.row_factory = sqlite3.Row
        rows = connection.execute(
            """
            SELECT event_id, events.user_id, event_type, details, created_at,
                   condition_id, submitted_code
            FROM events
            WHERE (? IS NULL OR events.user_id = ?)
            ORDER BY event_id
            """,
            (args.user_id, args.user_id),
        ).fetchall()
        verified = {
            (row["user_id"], json.loads(row["details"]).get("exercise_id"))
            for row in connection.execute(
                "SELECT user_id, details FROM events "
                "WHERE event_type = 'exercise_solution_verified'"
            )
        }

    if not rows:
        print("No matching database logs.")
        return

    related_events = {}
    for row in rows:
        details = json.loads(row["details"] or "{}")
        exercise_id = details.get("exercise_id")
        key = (row["user_id"], exercise_id)
        related = related_events.setdefault(key, {})
        event_type = row["event_type"]

        if event_type == "question_submitted":
            related["question"] = details.get("question")
            related["submitted_code"] = details.get("submitted_code")
            related["condition_id"] = details.get("condition_id")
        elif event_type == "hviske_analysis":
            related["question"] = details.get("transcription")
            related["analysis"] = details.get("analysis")
            related["silero_vad"] = details.get("silero_vad")
            related["condition_id"] = details.get("condition_id")
        elif event_type == "run_code":
            related["submitted_code"] = row["submitted_code"] or details.get("code")
            related["run_number"] = details.get("run_number")
            related["confidence"] = details.get("confidence")
            related["belief_text"] = details.get("belief_text")
            related["condition_id"] = details.get("condition_id")
        elif event_type == "exercise_solution_verified":
            related["weighted_support_score"] = details.get(
                "weighted_support_score"
            )

        if args.event_type is None or event_type == args.event_type:
            print("LOGGING FOR DATABASE")
            for label, value in _format_event(row, verified, related).items():
                if value is not None:
                    print(f"{label}: {json.dumps(value, ensure_ascii=False)}")
            print()

        if event_type == "exercise_solution_verified":
            related_events.pop(key, None)


if __name__ == "__main__":
    main()
