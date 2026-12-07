#!/usr/bin/env python3

import os
import sys

MODEL_DIR = "/models/hviske-v6"

import torch

print("Loading Hviske v6...")

if not os.path.isfile(os.path.join(MODEL_DIR, "model.safetensors")):
    raise FileNotFoundError(f"Hviske v6 model not found in {MODEL_DIR}")

model_dir = MODEL_DIR
sys.path.insert(0, model_dir)

from processing_whisper_qwen import HviskeASR

device = os.environ.get("HVISKE_DEVICE", "cuda" if torch.cuda.is_available() else "cpu")
asr = HviskeASR.from_pretrained(model_dir, device=device)

print("Model loaded successfully!")

if device.startswith("cuda"):
    print("GPU:", torch.cuda.get_device_name(0))
else:
    print("Device:", device)

audio_path = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "recording.wav"
)

print("Starting transcription...")

transcription = asr.transcribe(
    audio_path,
    cased=True,
    punctuated=True
)

print("Output type:", type(transcription))
print("Raw transcription:", repr(transcription))