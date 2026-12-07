import os
import shutil

MODEL_PATH = "/models/Ministral-3-14B-Instruct-2512-BF16.gguf"
MODEL_NAME = "mistralai/Ministral-3-14B-Instruct-2512"


def main():
    if not os.path.isfile(MODEL_PATH):
        raise FileNotFoundError(f"GGUF model file not found: {MODEL_PATH}")
    if not os.access(MODEL_PATH, os.R_OK):
        raise PermissionError(f"GGUF model file is not readable: {MODEL_PATH}")

    llama_server = shutil.which("llama-server")
    if llama_server is None:
        raise FileNotFoundError(
            "llama-server not found; rebuild the development container."
        )

    command = [
        llama_server,
        "--model",
        MODEL_PATH,
        "--alias",
        MODEL_NAME,
        "--host",
        "0.0.0.0",
        "--port",
        "8000",
        "--ctx-size",
        "8192",
        "--n-gpu-layers",
        "all",
        "--jinja",
    ]
    print(f"Starting llama.cpp with {MODEL_PATH}", flush=True)
    os.execv(llama_server, command)


if __name__ == "__main__":
    main()
