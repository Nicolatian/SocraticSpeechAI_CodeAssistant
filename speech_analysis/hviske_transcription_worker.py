#!/usr/bin/env python3

import contextlib
import json
import os
import sys


def load_asr():
    with contextlib.redirect_stdout(sys.stderr):
        from huggingface_hub import snapshot_download
        import torch

        model_dir = snapshot_download(repo_id="syvai/hviske-v6")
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
    asr = load_asr()
    for line in sys.stdin:
        try:
            request = json.loads(line)
            audio_path = request.get("audio_path")
            if not isinstance(audio_path, str) or not os.path.isfile(audio_path):
                raise ValueError("The audio recording is not available.")
            with contextlib.redirect_stdout(sys.stderr):
                result = asr.transcribe(audio_path, cased=True, punctuated=True)
            response = {"text": get_transcription_text(result)}
        except Exception as error:
            response = {"error": str(error) or type(error).__name__}
        print(json.dumps(response, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
