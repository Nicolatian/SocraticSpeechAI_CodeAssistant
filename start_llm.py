import os
import shutil

MODEL_PATH = "/models/Ministral-3-14B-Instruct-2512-BF16.gguf"
MODEL_NAME = "mistralai/Ministral-3-14B-Instruct-2512"


def main():
    if not os.path.isfile(MODEL_PATH):
        raise FileNotFoundError(f"GGUF model file not found: {MODEL_PATH}")
    if not os.access(MODEL_PATH, os.R_OK):
        raise PermissionError(f"GGUF model file is not readable: {MODEL_PATH}")

    vllm = shutil.which("vllm")
    if vllm is None:
        raise FileNotFoundError(
            "vLLM CLI not found; rebuild the development container."
        )

    command = [
        vllm,
        "serve",
        MODEL_PATH,
        "--tokenizer",
        MODEL_NAME,
        "--hf-config-path",
        MODEL_NAME,
        "--served-model-name",
        MODEL_NAME,
        "--host",
        "0.0.0.0",
        "--port",
        "8000",
    ]
    print(f"Starting vLLM with {MODEL_PATH}", flush=True)
    os.execv(vllm, command)


if __name__ == "__main__":
    main()
