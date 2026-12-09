import json
import unittest

from show_logs import _format_event


class ShowLogsTests(unittest.TestCase):
    def test_formats_analysis_fields_and_verified_status(self):
        row = {
            "event_id": 45,
            "user_id": "learner",
            "event_type": "hviske_analysis",
            "details": json.dumps({
                "exercise_id": "loops-1",
                "condition_id": "2",
                "analysis": {
                    "classification": "partial",
                    "confidence": 0.7,
                    "weighted_support_score": 0.6,
                    "disfluency_counts": {
                        "filled_pauses": 2,
                        "repetitions": 1,
                        "revisions": 0,
                        "partial_words": 1,
                    },
                    "model_outputs": {
                        "aelaectra": {
                            "classification": "partial",
                            "confidence": 0.7,
                            "scores": {"partial": 0.7},
                        },
                        "mow_disfluency": {
                            "fillers": 2,
                            "repetitions": 1,
                            "revisions": 0,
                            "partial_words": 1,
                        },
                    },
                },
                "silero_vad": {"pauses_durations": [0.5]},
            }),
            "created_at": "2026-12-09 10:10:53",
            "condition_id": "2",
            "submitted_code": None,
        }

        record = _format_event(row, {("learner", "loops-1")}, {})

        self.assertEqual(record["Aelaectra classification"], "partial")
        self.assertEqual(record["Aelaectra confidence"], 0.7)
        self.assertEqual(record["Aelaectra scores"], {"partial": 0.7})
        self.assertEqual(record["Mow filled pauses"], 2)
        self.assertEqual(record["SileroVad pause duration"], [0.5])
        self.assertTrue(
            record["IF exercise_solution_verified event for this user and exercise"]
        )
        self.assertNotIn("coding_exercise_category", record)
        self.assertNotIn("input_source", record)
        self.assertNotIn("previous_code", record)
        self.assertNotIn("table", record)

    def test_completion_report_uses_related_question_run_and_analysis(self):
        run = {
            "event_id": 44,
            "user_id": "learner",
            "event_type": "exercise_solution_verified",
            "details": json.dumps({
                "exercise_id": "loops-1",
                "condition_id": "2",
                "classification": "partial",
                "weighted_support_score": 0.6,
            }),
            "created_at": "2026-12-09 10:11:00",
            "condition_id": "2",
            "submitted_code": None,
        }
        related = {
            "question": "Why does this loop stop?",
            "submitted_code": "for n in range(3): print(n)",
            "run_number": 2,
            "confidence": 80,
            "belief_text": "It prints three values.",
            "analysis": {
                "weighted_support_score": 0.6,
                "model_outputs": {
                    "aelaectra": {
                        "classification": "partial",
                        "confidence": 0.7,
                        "scores": {"partial": 0.7},
                    },
                    "mow_disfluency": {"fillers": 2},
                },
            },
            "silero_vad": {"pauses_durations": [0.4]},
        }

        record = _format_event(run, {("learner", "loops-1")}, related)

        self.assertEqual(record["Submitted code"], related["submitted_code"])
        self.assertEqual(record["Code Run number"], 2)
        self.assertEqual(record["Confidence"], 80)
        self.assertEqual(record["Belief-Text"], "It prints three values.")
        self.assertEqual(record["Question"], related["question"])
        self.assertEqual(record["Aelaectra confidence"], 0.7)
        self.assertEqual(record["Aelaectra scores"], {"partial": 0.7})
        self.assertEqual(record["Mow filled pauses"], 2)
        self.assertEqual(record["SileroVad pause duration"], [0.4])


if __name__ == "__main__":
    unittest.main()
