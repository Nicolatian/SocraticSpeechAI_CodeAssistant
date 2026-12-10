from array import array
import atexit
import json
import math
import os
import re
import sqlite3
import subprocess
import sys
import tempfile
import threading
import wave
from io import BytesIO
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit
from database import (
    get_run_count,
    init_db,
    log_conversation,
    log_event,
    log_login,
    run_code,
)

from prompt import (
    ask,
    ask_stream,
    combine_student_analysis,
    should_speak_praise_after_explanation,
    verify_solution,
)

MAX_LOG_REQUEST_SIZE = 16_384

HOST = "127.0.0.1"
PORT = int(os.environ.get("PROMPT_API_PORT", "8001"))
MAX_REQUEST_SIZE = 65_536
MAX_CODE_CHARACTERS = 20_000
MAX_EXERCISE_CONTEXT_CHARACTERS = 12_000
MAX_VERIFICATION_OUTPUT_CHARACTERS = 20_000
SPEAK_PRAISE_TEXT = "Godt gået, din forklaring er korrekt."
MAX_EXERCISE_ID_CHARACTERS = 80
MAX_HISTORY_MESSAGES = 12
MAX_HISTORY_CHARACTERS = 8_000
MAX_AUDIO_RECORDING_SIZE = 32 * 1024 * 1024
SPEECH_FRAME_SAMPLES = 480
SPEECH_RMS_THRESHOLD = 0.012
MIN_SPEECH_FRAMES = 6
MIN_VAD_SPEECH_DURATION = 0.2
CONDITION_ID_ALIASES = {"A": "1", "B": "2", "C": "3"}
RECORDING_WAV = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "recording.wav"
)
WORKSPACE_ROOT = os.path.dirname(os.path.abspath(__file__))
HVISKE_WORKER = os.path.join(
    WORKSPACE_ROOT, "speech_analysis", "hviske_transcription_worker.py"
)
_AUDIO_RECORDING_LOCK = threading.Lock()
_HVISKE_WORKER_LOCK = threading.Lock()
_SILERO_VAD_LOCK = threading.Lock()
_STUDENT_ANALYSIS_LOCK = threading.Lock()
_hviske_worker_process = None
_silero_vad_detector = None
_aelaectra_classifier = None
_mow_disfluency_model = None


def _normalize_condition_id(condition_id):
    if isinstance(condition_id, str):
        return CONDITION_ID_ALIASES.get(condition_id, condition_id)
    return condition_id


def _load_student_models():
    global _aelaectra_classifier, _mow_disfluency_model

    with _STUDENT_ANALYSIS_LOCK:
        from speech_analysis.aelaectra import ConceptualClassifier
        from speech_analysis.mow_disfluency import MowDisfluency

        if _aelaectra_classifier is None:
            print("[STARTUP] Loading Ælæctra...", flush=True)
            _aelaectra_classifier = ConceptualClassifier()

        if _mow_disfluency_model is None:
            print("[STARTUP] Loading Mów...", flush=True)
            _mow_disfluency_model = MowDisfluency()

        print("[STARTUP] Student analysis models ready!", flush=True)


def _analyze_student_response(exercise_context, response):
    _load_student_models()

    conceptual_result = _aelaectra_classifier.predict(
        exercise_context.strip() or "Python programming",
        response,
    )

    disfluency_result = _mow_disfluency_model.analyse(response)

    return combine_student_analysis(
        conceptual_result,
        disfluency_result
    )


def _log_hviske_analysis(
    user_id,
    exercise_id,
    transcription,
    analysis,
    condition_id=None,
    silero_vad=None,
):
    return log_event(
        user_id,
        "hviske_analysis",
        {
            "transcription": transcription,
            "exercise_id": exercise_id,
            "condition_id": condition_id,
            "silero_vad": silero_vad,
            "analysis": analysis,
        },
    )


def _log_verified_completion(
    user_id,
    exercise_id,
    solution_result,
    student_analysis,
    condition_id=None,
):
    if not solution_result["solution_correct"]:
        return False

    return log_event(
        user_id,
        "exercise_solution_verified",
        {
            "exercise_id": exercise_id,
            "condition_id": condition_id,
            "solution_correct": solution_result["solution_correct"],
            "classification": (
                student_analysis.get("classification")
                if isinstance(student_analysis, dict)
                else None
            ),
            "analysis": student_analysis,
            "weighted_support_score": (
                student_analysis.get("weighted_support_score")
                if isinstance(student_analysis, dict)
                else None
            ),
        },
    )


def _has_sustained_speech(audio_frames):
    """Reject silence and brief noise spikes before sending audio to ASR."""
    samples = array("h")
    samples.frombytes(audio_frames)
    if sys.byteorder != "little":
        samples.byteswap()

    consecutive_voiced_frames = 0
    for start in range(
        0,
        len(samples) - SPEECH_FRAME_SAMPLES + 1,
        SPEECH_FRAME_SAMPLES,
    ):
        frame = samples[start : start + SPEECH_FRAME_SAMPLES]
        rms = math.sqrt(sum(sample * sample for sample in frame) / len(frame)) / 32768
        if rms >= SPEECH_RMS_THRESHOLD:
            consecutive_voiced_frames += 1
            if consecutive_voiced_frames >= MIN_SPEECH_FRAMES:
                return True
        else:
            consecutive_voiced_frames = 0
    return False


def _analyze_silero_vad(audio_path):
    """Run Silero VAD and return its measurements."""
    global _silero_vad_detector

    with _SILERO_VAD_LOCK:
        if _silero_vad_detector is None:
            from speech_analysis.silerovad import SileroVAD

            _silero_vad_detector = SileroVAD()
        analysis = _silero_vad_detector.analyse(audio_path)

    if not isinstance(analysis, dict):
        raise RuntimeError("Silero VAD returned invalid analysis data.")
    speech_segments = analysis.get("speech_segments")
    speech_duration = analysis.get("total_speech_duration")
    if (
        isinstance(speech_segments, bool)
        or not isinstance(speech_segments, int)
        or speech_segments < 0
        or isinstance(speech_duration, bool)
        or not isinstance(speech_duration, (int, float))
        or not math.isfinite(speech_duration)
        or speech_duration < 0
    ):
        raise RuntimeError("Silero VAD returned invalid speech measurements.")
    return analysis


def _has_speech_activity(audio_path):
    """Use Silero VAD to reject sound that does not contain enough speech."""
    analysis = _analyze_silero_vad(audio_path)
    return (
        analysis["speech_segments"] > 0
        and analysis["total_speech_duration"] >= MIN_VAD_SPEECH_DURATION
    )


def _discard_hviske_worker():
    global _hviske_worker_process
    process = _hviske_worker_process
    _hviske_worker_process = None
    if process is not None and process.poll() is None:
        try:
            process.terminate()
        except ProcessLookupError:
            pass
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            try:
                process.kill()
            except ProcessLookupError:
                pass
            process.wait()
    if process is not None:
        for pipe in (process.stdin, process.stdout):
            if pipe is not None:
                pipe.close()

def _start_hviske_worker():
    global _hviske_worker_process

    with _HVISKE_WORKER_LOCK:
        if not os.path.isfile(HVISKE_WORKER):
            raise RuntimeError(
                f"Hviske STT worker not found: {HVISKE_WORKER}"
            )

        if (
            _hviske_worker_process is not None
            and _hviske_worker_process.poll() is None
        ):
            return

        print("[STARTUP] Starting Hviske worker...", flush=True)

        process = subprocess.Popen(
            [sys.executable, HVISKE_WORKER],
            cwd=WORKSPACE_ROOT,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
            bufsize=1,
        )

        _hviske_worker_process = process

        # Wait until the worker confirms that the model is loaded.
        response_line = process.stdout.readline()

        if not response_line:
            exit_code = process.poll()
            _discard_hviske_worker()
            raise RuntimeError(
                f"Hviske worker failed during startup (exit {exit_code})."
            )

        try:
            response = json.loads(response_line)
        except json.JSONDecodeError as error:
            _discard_hviske_worker()
            raise RuntimeError(
                "Invalid readiness response from Hviske worker."
            ) from error

        if response.get("ready") is not True:
            _discard_hviske_worker()
            raise RuntimeError(
                "Hviske worker did not report readiness."
            )

        print("[STARTUP] Hviske V6 ready!", flush=True)

def _transcribe_recording(audio_path):
    global _hviske_worker_process
    with _HVISKE_WORKER_LOCK:
        if not os.path.isfile(HVISKE_WORKER):
            raise RuntimeError(f"Hviske STT worker not found: {HVISKE_WORKER}")

        if (
            _hviske_worker_process is None
            or _hviske_worker_process.poll() is not None
        ):
            try:
                _hviske_worker_process = subprocess.Popen(
                    [sys.executable, HVISKE_WORKER],
                    cwd=WORKSPACE_ROOT,
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    text=True,
                    bufsize=1,
                )
            except OSError as error:
                raise RuntimeError("Could not start the Hviske STT worker.") from error

        process = _hviske_worker_process
        try:
            process.stdin.write(json.dumps({"audio_path": audio_path}) + "\n")
            process.stdin.flush()
            response_line = process.stdout.readline()
        except (BrokenPipeError, OSError) as error:
            _discard_hviske_worker()
            raise RuntimeError("The Hviske STT worker stopped unexpectedly.") from error

        if not response_line:
            exit_code = process.poll()
            _discard_hviske_worker()
            raise RuntimeError(
                f"The Hviske STT worker stopped without a response (exit {exit_code})."
            )

        try:
            result = json.loads(response_line)
        except json.JSONDecodeError as error:
            _discard_hviske_worker()
            raise RuntimeError("The Hviske STT worker returned invalid data.") from error

        if not isinstance(result, dict):
            _discard_hviske_worker()
            raise RuntimeError("The Hviske STT worker returned an invalid response.")
        if isinstance(result.get("error"), str):
            raise RuntimeError(result["error"])
        if not isinstance(result.get("text"), str):
            _discard_hviske_worker()
            raise RuntimeError("The Hviske STT worker returned no transcription text.")
        return result["text"].strip()


atexit.register(_discard_hviske_worker)


class PromptRequestHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_request(self, code="-", size="-"):
        if self.path == "/api/audio-recording" and code == 422:
            return
        super().log_request(code, size)

    def _send_json(self, status, payload):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/favicon.ico":
            self.send_response(204)
            self.end_headers()
            return

        parsed_path = urlsplit(self.path)
        if parsed_path.path == "/api/run-count":
            self._handle_run_count(parsed_path.query)
            return

        if parsed_path.path in {"/", "/api/health"}:
            self._send_json(200, {
                "service": "Prompt API",
                "status": "ok",
                "message": "Open the Vite app to use the website.",
            })
            return

        self._send_json(404, {"error": "Not found."})

    def _read_log_payload(self, max_size=MAX_LOG_REQUEST_SIZE):
        """Read and validate a small JSON logging request."""
        try:
            content_length = int(
                self.headers.get("Content-Length", "0")
            )
        except ValueError:
            self._send_json(400, {"error": "Invalid request."})
            return None

        if content_length <= 0 or content_length > max_size:
            self._send_json(400, {"error": "Invalid request size."})
            return None

        try:
            payload = json.loads(self.rfile.read(content_length))
        except (json.JSONDecodeError, UnicodeDecodeError):
            self._send_json(400, {"error": "Invalid JSON."})
            return None

        if not isinstance(payload, dict):
            self._send_json(400, {"error": "Invalid JSON object."})
            return None

        return payload

    def _handle_run_count(self, query):
        user_ids = parse_qs(query).get("userId", [])
        if (
            len(user_ids) != 1
            or not user_ids[0].strip()
            or len(user_ids[0]) > 80
        ):
            self._send_json(400, {"error": "Invalid User ID."})
            return

        try:
            run_count = get_run_count(user_ids[0].strip())
        except sqlite3.Error:
            self.log_error("Could not retrieve participant run count.")
            self._send_json(500, {"error": "Could not retrieve run count."})
            return

        if run_count is None:
            self._send_json(404, {"error": "User not found."})
            return

        self._send_json(200, {"runCount": run_count})

    def _handle_run_code(self):
        payload = self._read_log_payload(MAX_REQUEST_SIZE)
        if payload is None:
            return

        user_id = payload.get("userId")
        submitted_code = payload.get("submittedCode", payload.get("code"))
        exercise_id = payload.get("exerciseId")
        condition_id = _normalize_condition_id(payload.get("conditionId"))
        confidence = payload.get("confidence")
        belief_text = payload.get("beliefText", "")
        compiled_code = payload.get("compiledCode")
        code_works = payload.get("codeWorks")
        
        if (
            not isinstance(user_id, str)
            or not user_id.strip()
            or len(user_id) > 80
            or not isinstance(submitted_code, str)
            or len(submitted_code) > MAX_CODE_CHARACTERS
            or isinstance(confidence, bool)
            or not isinstance(confidence, (int, float))
            or not math.isfinite(confidence)
            or not 0 <= confidence <= 100
            or not isinstance(belief_text, str)
            or (compiled_code is not None and not isinstance(compiled_code, str))
            or (code_works is not None and not isinstance(code_works, bool))
            or (
                condition_id is not None
                and (
                    not isinstance(condition_id, str)
                    or condition_id not in {"1", "2", "3"}
                )
            )
        ):
            self._send_json(400, {"error": "Invalid code run completion information."})
            return
        if exercise_id is not None and (
            not isinstance(exercise_id, str)
            or len(exercise_id) > MAX_EXERCISE_ID_CHARACTERS
            or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", exercise_id)
        ):
            self._send_json(400, {"error": "Invalid exercise ID."})
            return
        try:
            run_number = run_code(
                user_id.strip(),
                submitted_code,
                exercise_id,
                confidence,
                belief_text,
                condition_id,
                compiled_code,
                code_works,
            )
        except (sqlite3.Error, TypeError, ValueError):
            self.log_error("Could not save participant code run.")
            self._send_json(500, {"error": "Could not save code run."})
            return

        if run_number is None:
            self._send_json(404, {"error": "User not found."})
            return

        self._send_json(200, {"success": True, "runNumber": run_number})
    
    def _handle_verify_solution(self):
        payload = self._read_log_payload(MAX_REQUEST_SIZE)
        if payload is None:
            return

        exercise_prompt = payload.get("exercisePrompt")
        verification_criteria = payload.get("verificationCriteria")
        code = payload.get("code")
        output = payload.get("output")
        error = payload.get("error")
        student_analysis = payload.get("studentAnalysis")
        user_id = payload.get("userId")
        exercise_id = payload.get("exerciseId")
        condition_id = _normalize_condition_id(payload.get("conditionId"))

        if (
            not isinstance(exercise_prompt, str)
            or not exercise_prompt.strip()
            or not isinstance(verification_criteria, list)
            or not verification_criteria
            or not all(isinstance(item, str) for item in verification_criteria)
            or not isinstance(code, str)
            or not isinstance(output, str)
            or (error is not None and not isinstance(error, str))
        ):
            self._send_json(400, {"error": "Invalid solution verification request."})
            return

        try:
            solution_result = verify_solution(
                exercise_prompt,
                verification_criteria,
                code,
                output,
                error,
                student_analysis,
            )
        except ValueError as error:
            self._send_json(400, {"error": str(error)})
            return
        except RuntimeError as error:
            self.log_error("Could not verify student solution.")
            self._send_json(502, {"error": str(error)})
            return

        if solution_result["solution_correct"] and user_id is not None:
            if (
                not isinstance(user_id, str)
                or not user_id.strip()
                or len(user_id) > 80
                or not isinstance(exercise_id, str)
                or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", exercise_id)
                or (
                    condition_id is not None
                    and (
                        not isinstance(condition_id, str)
                        or condition_id not in {"1", "2", "3"}
                    )
                )
            ):
                self._send_json(400, {"error": "Invalid completion logging information."})
                return

            try:
                logged = _log_verified_completion(
                    user_id.strip(),
                    exercise_id,
                    solution_result,
                    student_analysis,
                    condition_id,
                )
            except (sqlite3.Error, TypeError, ValueError):
                self.log_error("Could not save verified exercise completion.")
                self._send_json(500, {"error": "Could not save exercise completion."})
                return

            if not logged:
                self._send_json(404, {"error": "User not found; completion was not logged."})
                return

        self._send_json(200, {
            "solutionCorrect": solution_result["solution_correct"],
            "speakPraise": solution_result["speak_praise"],
        })

    def _handle_log_login(self):
        payload = self._read_log_payload()
        if payload is None:
            return

        user_id = payload.get("userId")
        condition_id = _normalize_condition_id(payload.get("conditionId"))

        if not isinstance(user_id, str) or not user_id.strip() or len(user_id) > 80:
            self._send_json(400, {"error": "Invalid User ID."})
            return
        if condition_id is not None and (
            not isinstance(condition_id, str)
            or condition_id not in {"1", "2", "3"}
        ):
            self._send_json(400, {"error": "Invalid condition ID."})
            return

        try:
            log_login(user_id.strip(), condition_id)
        except sqlite3.Error:
            self.log_error("Could not save participant login.")
            self._send_json(500, {"error": "Could not save login."})
            return

        self._send_json(200, {
            "success": True,
            "userId": user_id.strip()
        })

    def _handle_log_event(self):
        payload = self._read_log_payload()
        if payload is None:
            return

        user_id = payload.get("userId")
        event_type = payload.get("eventType")
        details = payload.get("details", {})

        if (
            not isinstance(user_id, str)
            or not user_id.strip()
            or len(user_id) > 80
            or not isinstance(event_type, str)
            or not event_type.strip()
            or len(event_type) > 80
            or not isinstance(details, dict)
        ):
            self._send_json(400, {"error": "Invalid event information."})
            return

        try:
            saved = log_event(
                user_id.strip(),
                event_type.strip(),
                details
            )
        except (sqlite3.Error, TypeError, ValueError):
            self.log_error("Could not save participant event.")
            self._send_json(500, {"error": "Could not save event."})
            return

        if not saved:
            self._send_json(404, {"error": "User not found."})
            return

        self._send_json(200, {"success": True})

    def _handle_audio_recording(self):
        try:
            content_length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self._send_json(400, {"error": "Invalid Content-Length header."})
            return

        if content_length < 44 or content_length > MAX_AUDIO_RECORDING_SIZE:
            self._send_json(400, {"error": "Invalid audio recording size."})
            return
        if self.headers.get("Content-Type", "").split(";", 1)[0].strip() != "audio/wav":
            self._send_json(415, {"error": "Audio recordings must be WAV files."})
            return

        audio_data = self.rfile.read(content_length)
        try:
            with wave.open(BytesIO(audio_data), "rb") as audio_file:
                frame_count = audio_file.getnframes()
                valid_audio = (
                    audio_file.getnchannels() == 1
                    and audio_file.getsampwidth() == 2
                    and audio_file.getframerate() == 16_000
                    and frame_count > 0
                )
                audio_frames = audio_file.readframes(frame_count)
                valid_audio = valid_audio and len(audio_frames) == frame_count * 2
            if not valid_audio:
                raise ValueError("Unexpected WAV audio format.")
        except (wave.Error, EOFError, ValueError):
            self._send_json(
                400,
                {"error": "Audio must be a non-empty 16 kHz mono 16-bit WAV file."},
            )
            return

        if not _has_sustained_speech(audio_frames):
            self._send_json(
                422,
                {"error": "No sustained speech detected. Please speak clearly and try again."},
            )
            return

        with _AUDIO_RECORDING_LOCK:
            temporary_path = None
            try:
                try:
                    with tempfile.NamedTemporaryFile(
                        dir=os.path.dirname(RECORDING_WAV),
                        prefix=".recording-",
                        suffix=".wav",
                        delete=False,
                    ) as temporary_file:
                        temporary_path = temporary_file.name
                        temporary_file.write(audio_data)
                except OSError:
                    self.log_error("Could not save microphone recording.")
                    self._send_json(500, {"error": "Could not save the audio recording."})
                    return

                try:
                    silero_vad = _analyze_silero_vad(temporary_path)
                except (ImportError, OSError, RuntimeError, ValueError) as error:
                    self.log_error("Could not run Silero VAD: %s", error)
                    self._send_json(
                        502,
                        {"error": "Speech detection failed; the recording was not transcribed."},
                    )
                    return

                if (
                    silero_vad["speech_segments"] == 0
                    or silero_vad["total_speech_duration"]
                    < MIN_VAD_SPEECH_DURATION
                ):
                    self._send_json(
                        422,
                        {"error": "Silero VAD did not detect speech. Please speak clearly and try again."},
                    )
                    return

                try:
                    os.replace(temporary_path, RECORDING_WAV)
                    temporary_path = None
                except OSError:
                    self.log_error("Could not save microphone recording.")
                    self._send_json(500, {"error": "Could not save the audio recording."})
                    return
            finally:
                if temporary_path and os.path.exists(temporary_path):
                    try:
                        os.unlink(temporary_path)
                    except OSError:
                        self.log_error("Could not remove temporary microphone recording.")

            try:
                transcription = _transcribe_recording(RECORDING_WAV)
            except RuntimeError as error:
                self.log_error("Could not transcribe microphone recording: %s", error)
                self._send_json(502, {"error": "Could not transcribe the audio recording."})
                return

        self._send_json(
            201,
            {
                "fileName": "recording.wav",
                "transcription": transcription,
                "sileroVad": silero_vad,
            },
        )

    
    def do_POST(self):
        if self.path == "/api/audio-recording":
            self._handle_audio_recording()
            return

        if self.path == "/api/log-login":
            self._handle_log_login()
            return

        if self.path == "/api/run-code":
            self._handle_run_code()
            return

        if self.path == "/api/verify-solution":
            self._handle_verify_solution()
            return

        if self.path == "/api/log-event":
            self._handle_log_event()
            return

        if self.path not in {"/api/ask", "/api/ask/stream"}:
            self._send_json(404, {"error": "Not found."})
            return

        try:
            content_length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self._send_json(400, {"error": "Invalid Content-Length header."})
            return

        if content_length < 0:
            self._send_json(400, {"error": "Invalid Content-Length header."})
            return

        if content_length > MAX_REQUEST_SIZE:
            self._send_json(413, {"error": "Request is too large."})
            return

        try:
            payload = json.loads(self.rfile.read(content_length))
        except (json.JSONDecodeError, UnicodeDecodeError):
            self._send_json(400, {"error": "Request body must be valid JSON."})
            return

        question = payload.get("question") if isinstance(payload, dict) else None
        if not isinstance(question, str) or not question.strip():
            self._send_json(400, {"error": "Please provide a question."})
            return

        code = payload.get("code", "") if isinstance(payload, dict) else ""
        if not isinstance(code, str):
            self._send_json(400, {"error": "Code must be a string."})
            return
        if len(code) > MAX_CODE_CHARACTERS:
            self._send_json(
                413,
                {"error": f"Code must be {MAX_CODE_CHARACTERS:,} characters or fewer."},
            )
            return

        previous_code = payload.get("previousCode", "") if isinstance(payload, dict) else ""
        if not isinstance(previous_code, str):
            self._send_json(400, {"error": "Previous code must be a string."})
            return
        if len(previous_code) > MAX_CODE_CHARACTERS:
            self._send_json(
                413,
                {"error": f"Previous code must be {MAX_CODE_CHARACTERS:,} characters or fewer."},
            )
            return

        exercise_context = (
            payload.get("exerciseContext", "") if isinstance(payload, dict) else ""
        )
        if not isinstance(exercise_context, str):
            self._send_json(400, {"error": "Exercise context must be a string."})
            return
        if len(exercise_context) > MAX_EXERCISE_CONTEXT_CHARACTERS:
            self._send_json(
                413,
                {
                    "error": (
                        "Exercise context must be "
                        f"{MAX_EXERCISE_CONTEXT_CHARACTERS:,} characters or fewer."
                    )
                },
            )
            return

        verification_result = (
            payload.get("verificationResult") if isinstance(payload, dict) else None
        )
        if verification_result is not None:
            if (
                not isinstance(verification_result, dict)
                or type(verification_result.get("solution_correct")) is not bool
                or not isinstance(verification_result.get("output"), str)
                or not isinstance(
                    verification_result.get("verification_criteria"), list
                )
                or not all(
                    isinstance(item, str)
                    for item in verification_result["verification_criteria"]
                )
            ):
                self._send_json(400, {"error": "Invalid verification result."})
                return
            if len(verification_result["output"]) > MAX_VERIFICATION_OUTPUT_CHARACTERS:
                self._send_json(
                    413,
                    {
                        "error": (
                            "Verification output must be "
                            f"{MAX_VERIFICATION_OUTPUT_CHARACTERS:,} characters or fewer."
                        )
                    },
                )
                return
            criteria_characters = sum(
                len(item) for item in verification_result["verification_criteria"]
            )
            if criteria_characters > MAX_EXERCISE_CONTEXT_CHARACTERS:
                self._send_json(
                    413,
                    {"error": "Verification criteria are too large."},
                )
                return
        user_id = payload.get("userId") if isinstance(payload, dict) else None
        if user_id is not None and (
            not isinstance(user_id, str) or not user_id.strip() or len(user_id) > 80
        ):
            self._send_json(400, {"error": "Invalid User ID."})
            return
        user_id = user_id.strip() if isinstance(user_id, str) else None

        input_source = payload.get("inputSource", "typed")
        if (
            not isinstance(input_source, str)
            or input_source not in {"typed", "hviske_transcription"}
        ):
            self._send_json(400, {"error": "Invalid input source."})
            return
        if input_source == "hviske_transcription" and user_id is None:
            self._send_json(
                400,
                {"error": "A User ID is required to log speech analysis."},
            )
            return

        exercise_id = payload.get("exerciseId") if isinstance(payload, dict) else None
        condition_id = _normalize_condition_id(
            payload.get("conditionId") if isinstance(payload, dict) else None
        )
        silero_vad = payload.get("sileroVad") if isinstance(payload, dict) else None
        if condition_id is not None and (
            not isinstance(condition_id, str)
            or condition_id not in {"1", "2", "3"}
        ):
            self._send_json(400, {"error": "Invalid condition ID."})
            return
        if exercise_id is not None and (
            not isinstance(exercise_id, str)
            or len(exercise_id) > MAX_EXERCISE_ID_CHARACTERS
            or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", exercise_id)
        ):
            self._send_json(400, {"error": "Invalid exercise ID."})
            return
        if silero_vad is not None and not isinstance(silero_vad, dict):
            self._send_json(400, {"error": "Invalid Silero VAD details."})
            return

        history = payload.get("history", []) if isinstance(payload, dict) else []
        if not isinstance(history, list) or len(history) > MAX_HISTORY_MESSAGES:
            self._send_json(
                400,
                {"error": f"History must contain {MAX_HISTORY_MESSAGES} messages or fewer."},
            )
            return

        history_characters = 0
        for message in history:
            if (
                not isinstance(message, dict)
                or message.get("role") not in {"user", "assistant"}
                or not isinstance(message.get("content"), str)
            ):
                self._send_json(
                    400,
                    {"error": "History messages must have a user or assistant role and string content."},
                )
                return
            history_characters += len(message["content"])

        if history_characters > MAX_HISTORY_CHARACTERS:
            self._send_json(
                413,
                {"error": f"History must be {MAX_HISTORY_CHARACTERS:,} characters or fewer."},
            )
            return

        if user_id is not None:
            try:
                saved = log_event(
                    user_id,
                    "question_submitted",
                    {
                        "question": question.strip(),
                        "exercise_id": exercise_id,
                        "condition_id": condition_id,
                        "submitted_code": code,
                        "silero_vad": silero_vad,
                    },
                )
            except (sqlite3.Error, TypeError, ValueError):
                self.log_error("Could not save participant question.")
                self._send_json(500, {"error": "Could not save question."})
                return
            if not saved:
                self._send_json(404, {"error": "User not found; question was not saved."})
                return

        try:
            student_analysis = _analyze_student_response(
                exercise_context, question.strip()
            )
        except (
            ImportError,
            OSError,
            RuntimeError,
            ValueError,
        ) as error:
            self.log_error("Could not analyze student response: %s", error)
            self._send_json(502, {"error": "Could not analyze the student response."})
            return

        if input_source == "hviske_transcription":
            try:
                saved = _log_hviske_analysis(
                    user_id,
                    exercise_id,
                    question.strip(),
                    student_analysis,
                    condition_id,
                    silero_vad,
                )
            except (sqlite3.Error, TypeError, ValueError):
                self.log_error("Could not save classifier results for transcription.")
                self._send_json(
                    500,
                    {"error": "Could not save speech analysis."},
                )
                return
            if not saved:
                self._send_json(
                    404,
                    {"error": "User not found; speech analysis was not saved."},
                )
                return

        speak_praise = should_speak_praise_after_explanation(verification_result)

        if self.path == "/api/ask/stream":
            self._handle_streamed_ask(
                question.strip(), code, history, exercise_context, previous_code,
                user_id,
                exercise_id,
                student_analysis,
                input_source,
                verification_result,
                speak_praise,
            )
            return

        if speak_praise:
            answer = SPEAK_PRAISE_TEXT
        else:
            try:
                answer = ask(
                    question.strip(),
                    code,
                    history,
                    exercise_context,
                    previous_code,
                    student_analysis=student_analysis,
                    input_source=input_source,
                    verification_result=verification_result,
                )
            except RuntimeError as error:
                self._send_json(502, {"error": str(error)})
                return

        if user_id is not None:
            try:
                saved = log_conversation(
                    user_id,
                    question.strip(),
                    answer,
                    exercise_id,
                )
            except sqlite3.Error:
                self.log_error("Could not save Pear Programmer conversation.")
                self._send_json(500, {"error": "Could not save conversation."})
                return
            if not saved:
                self._send_json(404, {"error": "User not found; conversation was not saved."})
                return

        self._send_json(
            200,
            {
                "answer": answer,
                "codeCharacters": len(code),
                "speakPraise": speak_praise,
            },
        )

    def _handle_streamed_ask(
        self,
        question,
        code,
        history,
        exercise_context,
        previous_code,
        user_id,
        exercise_id,
        student_analysis,
        input_source,
        verification_result,
        speak_praise,
    ):
        if not speak_praise:
            try:
                tokens = ask_stream(
                    question,
                    code,
                    history,
                    exercise_context,
                    previous_code,
                    student_analysis=student_analysis,
                    input_source=input_source,
                    verification_result=verification_result,
                )
            except RuntimeError as error:
                self._send_json(502, {"error": str(error)})
                return

        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("X-Accel-Buffering", "no")
        self.send_header("Transfer-Encoding", "chunked")
        self.send_header("X-Code-Characters", str(len(code)))
        self.end_headers()

        def send_event(payload):
            body = f"data: {json.dumps(payload, ensure_ascii=False)}\n\n".encode("utf-8")
            self.wfile.write(f"{len(body):X}\r\n".encode("ascii") + body + b"\r\n")
            self.wfile.flush()

        try:
            send_event({"studentAnalysis": student_analysis})
            answer_parts = []
            if speak_praise:
                answer_parts.append(SPEAK_PRAISE_TEXT)
                send_event({
                    "speakPraise": True,
                    "answer": SPEAK_PRAISE_TEXT,
                })
            else:
                for token in tokens:
                    answer_parts.append(token)
                    send_event({"token": token})
            if user_id is not None:
                try:
                    saved = log_conversation(
                        user_id,
                        question,
                        "".join(answer_parts),
                        exercise_id,
                    )
                except sqlite3.Error:
                    self.log_error("Could not save Pear Programmer conversation.")
                    send_event({
                        "warning": "The answer was generated but could not be saved."
                    })
                else:
                    if not saved:
                        send_event({
                            "warning": "The answer was generated but the user was not found, so it was not saved."
                        })
            send_event({"done": True})
        except RuntimeError as error:
            try:
                send_event({"error": str(error)})
            except (BrokenPipeError, ConnectionResetError):
                return
        except (BrokenPipeError, ConnectionResetError):
            return
        finally:
            try:
                self.wfile.write(b"0\r\n\r\n")
                self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError):
                self.close_connection = True

def main():
    init_db()

    print("\n========== PEAR STARTUP ==========", flush=True)

    # Load Ælæctra and Mów.
    _load_student_models()

    # Start Hviske and wait for model readiness.
    _start_hviske_worker()

    print("==================================", flush=True)
    print("[STARTUP] All prompt models ready!", flush=True)

    server = ThreadingHTTPServer((HOST, PORT), PromptRequestHandler)

    print(
        f"Prompt API listening on http://{HOST}:{PORT}",
        flush=True
    )

    server.serve_forever()
if __name__ == "__main__":
    main()
