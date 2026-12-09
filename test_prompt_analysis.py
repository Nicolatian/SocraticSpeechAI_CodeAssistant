import csv
from io import BytesIO
import unittest
import json
import sqlite3
import subprocess
import sys
import tempfile
from array import array
from pathlib import Path
from unittest.mock import Mock, patch

from prompt import (
    PEDAGOGICAL_PROMPT,
    SYSTEM_PROMPT,
    build_messages,
    combine_student_analysis,
    verify_solution,
)
import prompt_server

ROOT = Path(__file__).resolve().parent


class StudentAnalysisTests(unittest.TestCase):
    def test_solution_verification_enables_praise_for_partial_or_correct_analysis(self):
        for classification in ("partial", "correct"):
            response = BytesIO(json.dumps({
                "choices": [{"message": {"content": "TRUE"}}],
            }).encode("utf-8"))
            with self.subTest(classification=classification), patch(
                "prompt._open",
                return_value=response,
            ):
                result = verify_solution(
                    "Make the program print the result.",
                    ["The program prints the correct result."],
                    "print(2)",
                    "2",
                    student_analysis={
                        "classification": classification,
                    },
                )

            self.assertEqual(
                result,
                {"solution_correct": True, "speak_praise": True},
            )

    def test_solution_verification_does_not_enable_praise_for_other_labels(self):
        response = BytesIO(json.dumps({
            "choices": [{"message": {"content": "TRUE"}}],
        }).encode("utf-8"))
        with patch("prompt._open", return_value=response):
            result = verify_solution(
                "Make the program print the result.",
                ["The program prints the correct result."],
                "print(2)",
                "2",
                student_analysis={
                    "classification": "unclear",
                    "weighted_support_score": 0.65,
                },
            )

        self.assertEqual(
            result,
            {"solution_correct": True, "speak_praise": False},
        )

    def test_solution_verification_does_not_enable_praise_until_code_is_correct(self):
        response = BytesIO(json.dumps({
            "choices": [{"message": {"content": "FALSE"}}],
        }).encode("utf-8"))
        with patch("prompt._open", return_value=response):
            result = verify_solution(
                "Make the program print the result.",
                ["The program prints the correct result."],
                "print(1)",
                "1",
                student_analysis={
                    "classification": "correct",
                    "weighted_support_score": 0.01,
                },
            )

        self.assertEqual(
            result,
            {"solution_correct": False, "speak_praise": False},
        )

    def test_correct_completion_is_logged_even_without_praise(self):
        student_analysis = {
            "classification": "partial",
            "weighted_support_score": 0.18,
        }
        successful_result = {
            "solution_correct": True,
            "speak_praise": True,
        }
        with patch.object(prompt_server, "log_event", return_value=True) as log_event:
            logged = prompt_server._log_verified_completion(
                "user-1",
                "array-indexing",
                successful_result,
                student_analysis,
            )

        self.assertTrue(logged)
        log_event.assert_called_once_with(
            "user-1",
            "exercise_solution_verified",
            {
                "exercise_id": "array-indexing",
                "condition_id": None,
                "solution_correct": True,
                "classification": "partial",
                "analysis": student_analysis,
                "weighted_support_score": 0.18,
            },
        )

        with patch.object(prompt_server, "log_event") as log_event:
            logged = prompt_server._log_verified_completion(
                "user-1",
                "array-indexing",
                {"solution_correct": True, "speak_praise": False},
                {"classification": "unclear"},
            )

        self.assertTrue(logged)
        log_event.assert_called_once_with(
            "user-1",
            "exercise_solution_verified",
            {
                "exercise_id": "array-indexing",
                "condition_id": None,
                "solution_correct": True,
                "classification": "unclear",
                "analysis": {"classification": "unclear"},
                "weighted_support_score": None,
            },
        )

    def test_system_prompt_explicitly_forbids_inline_code_formatting(self):
        self.assertIn("Brug aldrig backticks eller inline-kode.", SYSTEM_PROMPT)

    def test_voice_input_prompt_warns_against_guessing_at_bad_transcripts(self):
        messages = build_messages(
            "18:05 P3 med Nynne",
            input_source="hviske_transcription",
        )

        self.assertIn("automatisk transskriberet fra tale", messages[-1]["content"])
        self.assertIn("bed eleven gentage", messages[-1]["content"])
        typed_messages = build_messages("18:05 P3 med Nynne")
        self.assertNotIn("automatisk transskriberet", typed_messages[-1]["content"])

    def test_speech_gate_rejects_silence_and_short_noise_spikes(self):
        silence = array("h", [0] * (480 * 10)).tobytes()
        transient = array("h", [8000] * 480 + [0] * (480 * 9)).tobytes()
        intermittent_noise = array(
            "h",
            ([8000] * 480 + [0] * 480) * 6,
        ).tobytes()
        sustained = array("h", [8000] * (480 * 6)).tobytes()

        self.assertFalse(prompt_server._has_sustained_speech(silence))
        self.assertFalse(prompt_server._has_sustained_speech(transient))
        self.assertFalse(prompt_server._has_sustained_speech(intermittent_noise))
        self.assertTrue(prompt_server._has_sustained_speech(sustained))

    def test_silero_vad_requires_detected_speech_and_minimum_duration(self):
        class FakeVAD:
            def __init__(self):
                self.analysis = {}

            def analyse(self, _audio_path):
                return self.analysis

        detector = FakeVAD()
        with patch.object(prompt_server, "_silero_vad_detector", detector):
            detector.analysis = {
                "speech_segments": 0,
                "pauses_count": 0,
                "pauses_durations": [],
                "total_speech_duration": 0,
            }
            self.assertFalse(prompt_server._has_speech_activity("unused.wav"))

            detector.analysis = {
                "speech_segments": 1,
                "pauses_count": 0,
                "pauses_durations": [],
                "total_speech_duration": 0.1,
            }
            self.assertFalse(prompt_server._has_speech_activity("unused.wav"))

            detector.analysis = {
                "speech_segments": 1,
                "pauses_count": 1,
                "pauses_durations": [0.65],
                "total_speech_duration": 0.2,
            }
            self.assertTrue(prompt_server._has_speech_activity("unused.wav"))

    def test_silero_vad_analysis_preserves_pause_durations(self):
        class FakeVAD:
            def analyse(self, _audio_path):
                return {
                    "speech_segments": 2,
                    "pauses_count": 1,
                    "pauses_durations": [0.65],
                    "total_speech_duration": 1.25,
                }

        with patch.object(prompt_server, "_silero_vad_detector", FakeVAD()):
            analysis = prompt_server._analyze_silero_vad("unused.wav")

        self.assertEqual(analysis["pauses_durations"], [0.65])
        self.assertEqual(analysis["total_speech_duration"], 1.25)

    def test_pedagogical_prompt_is_in_danish_and_used_by_system_prompt(self):
        self.assertIn("FORUDSIG", PEDAGOGICAL_PROMPT)
        self.assertIn("UNDERSØG", PEDAGOGICAL_PROMPT)
        self.assertIn("RET OG TEST", PEDAGOGICAL_PROMPT)
        self.assertIn("højst ét meningsfuldt spørgsmål ad gangen", PEDAGOGICAL_PROMPT)
        self.assertIn(PEDAGOGICAL_PROMPT.strip(), SYSTEM_PROMPT)

    def test_classifier_module_import_does_not_require_datasets(self):
        script = """
import builtins

original_import = builtins.__import__
def import_without_datasets(name, *args, **kwargs):
    root_name = name.split(".", 1)[0]
    if root_name == "datasets":
        raise ImportError(f"{root_name} is unavailable")
    return original_import(name, *args, **kwargs)

builtins.__import__ = import_without_datasets
from speech_analysis.aelaectra import ConceptualClassifier
"""
        subprocess.run(
            [sys.executable, "-c", script],
            check=True,
            capture_output=True,
            text=True,
            cwd=ROOT,
        )

    def test_combines_confident_classification_and_normalized_disfluency(self):
        conceptual = {
            "classification": "partial",
            "confidence": 0.8,
            "scores": {"correct": 0.1, "partial": 0.8},
        }
        disfluency = {
            "fluent": 20,
            "fillers": 2,
            "repetitions": 1,
            "revisions": 1,
            "partial_words": 1,
        }
        analysis = combine_student_analysis(
            conceptual,
            disfluency,
        )

        self.assertEqual(analysis["weights"], {
            "aelaectra": 0.8,
            "mow_disfluency": 0.2,
        })
        self.assertEqual(analysis["disfluency_counts"]["filled_pauses"], 2)
        self.assertEqual(analysis["disfluency_rate"], 0.2)
        self.assertEqual(analysis["weighted_support_score"], 0.152)
        self.assertEqual(analysis["model_outputs"]["aelaectra"], conceptual)
        self.assertEqual(analysis["model_outputs"]["mow_disfluency"], disfluency)

    def test_prompt_includes_analysis_for_the_model(self):
        messages = build_messages(
            "Why does this loop stop?",
            student_analysis={
                "classification": "misconception",
                "confidence": 0.9,
                "disfluency_counts": {"filled_pauses": 2},
                "weighted_support_score": 0.82,
            },
        )

        self.assertIn("80%", messages[0]["content"])
        self.assertIn("misconception", messages[-1]["content"])
        self.assertIn("weighted_support_score", messages[-1]["content"])

    def test_confidence_changes_the_conceptual_weight(self):
        analysis = combine_student_analysis(
            {"classification": "misconception", "confidence": 0.8},
            {
                "fluent": 20,
                "fillers": 0,
                "repetitions": 0,
                "revisions": 0,
                "partial_words": 0,
            },
        )

        self.assertEqual(analysis["conceptual_support"], 0.94)
        self.assertEqual(analysis["weighted_support_score"], 0.752)

    def test_conceptual_support_uses_label_confidence_ranges(self):
        cases = [
            ("correct", 0.0, 0.1),
            ("correct", 1.0, 0.0),
            ("partial", 0.0, 0.3),
            ("partial", 1.0, 0.1),
            ("misconception", 0.0, 0.7),
            ("misconception", 1.0, 1.0),
            ("unclear", 0.0, 0.5),
            ("unclear", 1.0, 0.7),
            ("irrelevant", 0.0, 0.8),
            ("irrelevant", 1.0, 1.0),
        ]

        for classification, confidence, expected in cases:
            with self.subTest(classification=classification, confidence=confidence):
                analysis = combine_student_analysis(
                    {"classification": classification, "confidence": confidence},
                    {
                        "fluent": 1,
                        "fillers": 0,
                        "repetitions": 0,
                        "revisions": 0,
                        "partial_words": 0,
                    },
                )
                self.assertEqual(analysis["conceptual_support"], expected)

    def test_server_uses_both_models_for_the_current_response(self):
        class FakeAelaectra:
            def predict(self, exercise, response):
                self.exercise = exercise
                self.response = response
                return {"classification": "correct", "confidence": 0.9}

        class FakeMow:
            def analyse(self, response):
                self.response = response
                return {
                    "fluent": 8,
                    "fillers": 1,
                    "repetitions": 0,
                    "revisions": 0,
                    "partial_words": 0,
                }

        aelaectra = FakeAelaectra()
        mow = FakeMow()
        with (
            patch.object(prompt_server, "_aelaectra_classifier", aelaectra),
            patch.object(prompt_server, "_mow_disfluency_model", mow),
        ):
            analysis = prompt_server._analyze_student_response(
                "Explain the loop", "Um, it repeats."
            )

        self.assertEqual(aelaectra.exercise, "Explain the loop")
        self.assertEqual(aelaectra.response, "Um, it repeats.")
        self.assertEqual(mow.response, "Um, it repeats.")
        self.assertEqual(analysis["disfluency_counts"]["filled_pauses"], 1)

    def test_saves_current_hviske_transcription_with_model_outputs(self):
        analysis = {"model_outputs": {"aelaectra": {}, "mow_disfluency": {}}}
        with patch.object(prompt_server, "log_event", return_value=True) as log_event:
            saved = prompt_server._log_hviske_analysis(
                "user-1",
                "loops",
                "Um, it repeats.",
                analysis,
            )

        self.assertTrue(saved)
        log_event.assert_called_once_with(
            "user-1",
            "hviske_analysis",
            {
                "transcription": "Um, it repeats.",
                "exercise_id": "loops",
                "condition_id": None,
                "silero_vad": None,
                "analysis": analysis,
            },
        )

    def test_saves_hviske_context_and_vad_measurements(self):
        with patch.object(prompt_server, "log_event", return_value=True) as log_event:
            prompt_server._log_hviske_analysis(
                "learner",
                "loops-2",
                "Um, it repeats.",
                {"weighted_support_score": 0.4},
                "3",
                {
                    "pauses_count": 1,
                    "pauses_durations": [0.65],
                    "speech_segments": 2,
                    "total_speech_duration": 1.25,
                },
            )

        details = log_event.call_args.args[2]
        self.assertEqual(details["condition_id"], "3")
        self.assertEqual(details["exercise_id"], "loops-2")
        self.assertEqual(details["silero_vad"]["pauses_durations"], [0.65])

    def test_hviske_worker_uses_the_container_python(self):
        process = Mock()
        process.poll.return_value = None
        process.stdout.readline.return_value = '{"text":"Test transcript"}\n'
        with (
            patch.object(prompt_server, "_hviske_worker_process", None),
            patch.object(prompt_server.sys, "executable", "/usr/bin/python"),
            patch.object(prompt_server.subprocess, "Popen", return_value=process) as popen,
        ):
            result = prompt_server._transcribe_recording("/tmp/recording.wav")

        self.assertEqual(result, "Test transcript")
        popen.assert_called_once()
        self.assertEqual(
            popen.call_args.args[0],
            ["/usr/bin/python", prompt_server.HVISKE_WORKER],
        )

    def test_export_includes_transcription_and_classifier_outputs(self):
        analysis = {
            "weighted_support_score": 0.42,
            "model_outputs": {
                "aelaectra": {
                    "classification": "partial",
                    "confidence": 0.8,
                    "scores": {"correct": 0.1, "partial": 0.8},
                },
                "mow_disfluency": {
                    "fluent": 8,
                    "fillers": 1,
                    "repetitions": 2,
                    "revisions": 3,
                    "partial_words": 4,
                },
            },
        }

        with tempfile.TemporaryDirectory() as directory:
            export_script = Path(directory) / "export_logs.py"
            export_script.write_text(
                (ROOT / "export_logs.py").read_text(encoding="utf-8"),
                encoding="utf-8",
            )
            connection = sqlite3.connect(Path(directory) / "pear_logs.db")
            connection.executescript("""
                CREATE TABLE users (user_id TEXT PRIMARY KEY);
                CREATE TABLE events (
                    event_id INTEGER PRIMARY KEY,
                    user_id TEXT,
                    event_type TEXT,
                    details TEXT,
                    created_at TEXT
                );
                CREATE TABLE conversations (
                    conversation_id INTEGER PRIMARY KEY,
                    user_id TEXT,
                    exercise_id TEXT,
                    question TEXT,
                    answer TEXT,
                    created_at TEXT
                );
            """)
            connection.execute(
                "INSERT INTO users (user_id) VALUES (?)",
                ("user-1",),
            )
            connection.execute(
                """
                INSERT INTO events (user_id, event_type, details, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (
                    "user-1",
                    "hviske_analysis",
                    json.dumps({
                        "transcription": "Um, it repeats.",
                        "exercise_id": "loops",
                        "analysis": analysis,
                    }),
                    "2026-11-30 09:00:00",
                ),
            )
            connection.commit()
            connection.close()

            subprocess.run(
                [sys.executable, str(export_script)],
                check=True,
                capture_output=True,
                text=True,
            )
            export_directory = Path(directory) / "pear_exports"
            exported_json = json.loads(
                (export_directory / "pear_logs.json").read_text(encoding="utf-8")
            )
            exported_event = exported_json["events"][0]
            with (export_directory / "events.csv").open(
                encoding="utf-8-sig", newline=""
            ) as file:
                csv_event = next(csv.DictReader(file))

        self.assertEqual(exported_event["transcription"], "Um, it repeats.")
        self.assertEqual(exported_event["exercise_id"], "loops")
        self.assertEqual(exported_event["aelaectra_classification"], "partial")
        self.assertEqual(exported_event["aelaectra_scores"]["partial"], 0.8)
        self.assertEqual(exported_event["mow_repetitions"], 2)
        self.assertEqual(exported_event["weighted_support_score"], 0.42)
        self.assertEqual(csv_event["mow_partial_words"], "4")
        self.assertEqual(
            json.loads(csv_event["aelaectra_scores"])["correct"],
            0.1,
        )

    def test_rejects_invalid_disfluency_count(self):
        with self.assertRaises(ValueError):
            combine_student_analysis(
                {"classification": "correct", "confidence": 0.9},
                {
                    "fluent": 5,
                    "fillers": -1,
                    "repetitions": 0,
                    "revisions": 0,
                    "partial_words": 0,
                },
            )


if __name__ == "__main__":
    unittest.main()
