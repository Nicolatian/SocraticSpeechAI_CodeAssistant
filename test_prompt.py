from io import BytesIO
import unittest
from unittest.mock import patch

from prompt_server import PromptRequestHandler
from prompt import build_messages, should_speak_praise_after_explanation


class VerificationContextTests(unittest.TestCase):
    def test_praise_depends_only_on_code_verification(self):
        self.assertTrue(
            should_speak_praise_after_explanation({"solution_correct": True})
        )
        self.assertFalse(
            should_speak_praise_after_explanation({"solution_correct": False})
        )
        self.assertFalse(should_speak_praise_after_explanation(None))

    def test_verified_correct_result_is_included_in_current_message(self):
        messages = build_messages(
            "Why does this work?",
            code="print('ready')",
            verification_result={
                "solution_correct": True,
                "output": "ready",
            },
        )

        current_message = messages[-1]["content"]
        self.assertIn("Opgaven er verificeret som løst.", current_message)
        self.assertIn("Faktisk output fra kørslen:\nready", current_message)

    def test_unverified_result_is_omitted(self):
        messages = build_messages("What should I change?", code="print('ready')")

        self.assertNotIn("Resultat af den uafhængige kontrol", messages[-1]["content"])

    def test_incorrect_result_is_distinguished_from_a_correct_result(self):
        messages = build_messages(
            "What should I change?",
            code="print('ready')",
            verification_result={
                "solution_correct": False,
                "output": "ready",
            },
        )

        self.assertIn("Opgaven er ikke verificeret som løst.", messages[-1]["content"])


class SpeakPraiseStreamTests(unittest.TestCase):
    def test_praise_response_skips_llm_generation(self):
        class FakeHandler(PromptRequestHandler):
            def __init__(self):
                self.wfile = BytesIO()

            def send_response(self, status):
                self.status = status

            def send_header(self, name, value):
                pass

            def end_headers(self):
                pass

        handler = FakeHandler()
        with patch("prompt_server.ask_stream") as ask_stream:
            handler._handle_streamed_ask(
                "The list starts at zero, so index two selects the third value.",
                "print(values[2])",
                [],
                "Print the third measurement.",
                "",
                None,
                None,
                {"classification": "correct"},
                "hviske_transcription",
                {
                    "solution_correct": True,
                    "output": "0.8",
                    "verification_criteria": [],
                },
                True,
            )

        ask_stream.assert_not_called()
        response = handler.wfile.getvalue().decode("utf-8")
        self.assertIn('"speakPraise": true', response)
        self.assertIn("Godt gået, din forklaring er korrekt.", response)


if __name__ == "__main__":
    unittest.main()
