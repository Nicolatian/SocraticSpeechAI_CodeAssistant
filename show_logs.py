import argparse
import json
import sqlite3
from pathlib import Path

from database import init_db


DB_PATH = Path(__file__).with_name("pear_logs.db")


def _event_details(event):
    if isinstance(event["details"], dict):
        return event["details"]
    details = json.loads(event["details"] or "{}")
    return details if isinstance(details, dict) else {}


def _format_conversation(conversation, events):
    user_id = conversation["user_id"]
    exercise_id = conversation["exercise_id"]
    question = conversation["question"]
    relevant = [
        event
        for event in events
        if event["user_id"] == user_id
        and _event_details(event).get("exercise_id") == exercise_id
        and event["created_at"] <= conversation["created_at"]
    ]

    question_events = [
        event for event in relevant
        if _event_details(event).get(
            "question", _event_details(event).get("transcription")
        ) == question
    ]
    question_event = next(
        (event for event in reversed(question_events)
         if event["event_type"] == "question_submitted"),
        question_events[-1] if question_events else None,
    )
    run_events = [
        event for event in relevant
        if event["event_type"] == "run_code"
        and (question_event is None or event["event_id"] < question_event["event_id"])
    ]
    run_event = run_events[-1] if run_events else None
    analysis_event = next(
        (event for event in reversed(question_events)
         if event["event_type"] == "hviske_analysis"),
        None,
    )
    verification_event = next(
        (event for event in reversed(relevant)
         if event["event_type"] in {
             "verification_prompt", "exercise_solution_verified"
         }),
        None,
    )

    question_details = _event_details(question_event) if question_event else {}
    run_details = _event_details(run_event) if run_event else {}
    analysis_details = _event_details(analysis_event) if analysis_event else {}
    verification_details = (
        _event_details(verification_event) if verification_event else {}
    )
    analysis = analysis_details.get("analysis") or {}
    outputs = analysis.get("model_outputs") or {}
    aelaectra = outputs.get("aelaectra") or {}
    mow = outputs.get("mow_disfluency") or {}
    disfluency = analysis.get("disfluency_counts") or {}
    silero_vad = (
        question_details.get("silero_vad")
        or analysis_details.get("silero_vad")
        or {}
    )
    verified = any(
        event["event_type"] == "exercise_solution_verified"
        for event in relevant
    )

    return {
        "Condition ID": (
            (question_event["condition_id"] if question_event else None)
            or question_details.get("condition_id")
            or run_details.get("condition_id")
        ),
        "Exercise ID": exercise_id,
        "User ID": user_id,
        "Conversation ID": conversation["conversation_id"],
        "Code Run Number": run_details.get("run_number"),
        "Confidence": run_details.get("confidence"),
        "Belief Text": run_details.get("belief_text"),
        "Current Compile Output": run_details.get("compiled_code"),
        "VERIFICATION_PROMPT": verification_details.get(
            "solution_correct",
            verification_details.get(
                "verification_prompt",
                verification_event is not None
                and verification_event["event_type"] == "exercise_solution_verified",
            ),
        ),
        "Current Editor": next(
            (
                value
                for value in (
                    question_event["submitted_code"] if question_event else None,
                    question_details.get("submitted_code"),
                    run_details.get("submitted_code"),
                    run_event["submitted_code"] if run_event else None,
                )
                if value is not None
            ),
            None,
        ),
        "Question": question,
        "Answer": conversation["answer"],
        "Event ID": question_event["event_id"] if question_event else None,
        "Event Type": question_event["event_type"] if question_event else None,
        "Event Timestamp": (
            question_event["created_at"] if question_event else conversation["created_at"]
        ),
        "Ælectra Classification": aelaectra.get(
            "classification", analysis.get("classification")
        ),
        "Ælectra Confidence": aelaectra.get("confidence", analysis.get("confidence")),
        "Ælectra Scores": aelaectra.get("scores"),
        "MOW Filled Pauses": mow.get(
            "fillers", disfluency.get("filled_pauses")
        ),
        "MOW Repetitions": mow.get(
            "repetitions", disfluency.get("repetitions")
        ),
        "MOW Revisions": mow.get("revisions", disfluency.get("revisions")),
        "MOW Partial Words": mow.get(
            "partial_words", disfluency.get("partial_words")
        ),
        "Silero VAD Pause Duration": silero_vad.get(
            "pauses_durations", silero_vad.get("pause_duration")
        ),
        "exercise_solution_verified": verified,
        "Code works": run_details.get("code_works"),
        "Weighted support score": analysis.get("weighted_support_score"),
    }


def _print_log(record):
    print("LOGGING FOR DATABASE")
    for label, value in record.items():
        print(f"{label}: {json.dumps(value, ensure_ascii=False)}")
    print()


def main():
    parser = argparse.ArgumentParser(description="Print saved user logs.")
    parser.add_argument("--user-id")
    args = parser.parse_args()

    init_db()
    with sqlite3.connect(DB_PATH) as connection:
        connection.row_factory = sqlite3.Row
        event_rows = connection.execute(
            """
            SELECT event_id, user_id, event_type, details, created_at,
                   condition_id, submitted_code
            FROM events
            WHERE (? IS NULL OR user_id = ?)
            ORDER BY event_id
            """,
            (args.user_id, args.user_id),
        ).fetchall()
        conversations = connection.execute(
            """
            SELECT conversation_id, user_id, exercise_id, question, answer,
                   created_at
            FROM conversations
            WHERE (? IS NULL OR user_id = ?)
            ORDER BY created_at, user_id, conversation_id
            """,
            (args.user_id, args.user_id),
        ).fetchall()

    events = [dict(event) for event in event_rows]
    for event in events:
        event["details"] = _event_details(event)

    if not conversations:
        print("No matching database logs.")
        return

    for conversation in conversations:
        _print_log(_format_conversation(conversation, events))


if __name__ == "__main__":
    main()
