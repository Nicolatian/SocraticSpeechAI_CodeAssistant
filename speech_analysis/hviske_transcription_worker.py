#!/usr/bin/env python3

import contextlib
import json
import os
import sys
from pathlib import Path

MODEL_DIR = Path("/models/hviske-v6")


def load_asr():
    with contextlib.redirect_stdout(sys.stderr):
        import torch

        required_files = (
            "config.json",
            "model.safetensors",
            "configuration_whisper_qwen.py",
            "modeling_whisper_qwen.py",
            "processing_whisper_qwen.py",
        )
        missing_files = [
            name for name in required_files if not (MODEL_DIR / name).is_file()
        ]
        if missing_files:
            raise FileNotFoundError(
                f"Hviske v6 files missing from {MODEL_DIR}: {', '.join(missing_files)}"
            )

        model_dir = str(MODEL_DIR)
        sys.path.insert(0, model_dir)

        from processing_whisper_qwen import HviskeASR

        device = os.environ.get(
            "HVISKE_DEVICE", "cuda" if torch.cuda.is_available() else "cpu"
        )
        return HviskeASR.from_pretrained(model_dir, device=device)


def get_transcription_text(result):
    if isinstance(result, str):
        return result.strip()
    if isinstance(result, dict):
        text = result.get("text")
    else:
        text = getattr(result, "text", None)
    if not isinstance(text, str):
        raise TypeError(
            f"Unsupported transcription result type: {type(result).__name__}"
        )
    return text.strip()


def main():
    print("[HVISKE] Loading model...", file=sys.stderr, flush=True)

    asr = load_asr()

    print("[HVISKE] Model ready!", file=sys.stderr, flush=True)

    # Tell the prompt server that the model is loaded.
    print(json.dumps({"ready": True}), flush=True)

    for line in sys.stdin:
        try:
            request = json.loads(line)
            audio_path = request.get("audio_path")

            if not isinstance(audio_path, str) or not os.path.isfile(audio_path):
                raise ValueError("The audio recording is not available.")

            with contextlib.redirect_stdout(sys.stderr):
                result = asr.transcribe(
                    audio_path,
                    cased=True,
                    punctuated=True
                )

            response = {"text": get_transcription_text(result)}

        except Exception as error:
            response = {"error": str(error) or type(error).__name__}

        print(json.dumps(response, ensure_ascii=False), flush=True)
if __name__ == "__main__":
    main()
