# React + Vite

This template provides a minimal setup to get React working in Vite with HMR and some Oxlint rules.

## Running the website

The dev container provides Node.js 22 and npm. After changing the Dockerfile,
run **Dev Containers: Rebuild Container** from the VS Code Command Palette.
Then, from the `app` directory, install the project dependencies and start Vite:

```bash
npm ci
npm run dev
```

Open the URL printed by Vite to use the website.

The dev container uses NVIDIA's `nvcr.io/nvidia/vllm:26.11-py3` image with
CUDA 13.5 and builds llama.cpp with CUDA support from commit
`d4adfb478e8f217a971686ed37a8cedd7c9cc7dd`. The prompt API uses this
environment for Hviske inference with its native PyTorch and Transformers
4.57.1, using weights mounted from `/models`; the CUDA 13 cuFFT runtime is
installed for audio feature extraction. After changing the base image,
container dependencies, or llama.cpp revision in
[../.devcontainer/Dockerfile](../.devcontainer/Dockerfile), rebuild the dev
container before starting the services.

## Running the local LLM prompt page

The optional speech server uses Chatterbox Røst v3 from `/models`. Keep its
dependencies in the separate `venv-tts` environment so they do not replace the
NVIDIA container's CUDA/PyTorch stack. Create the environment and install
the CUDA 12.8 PyTorch packages:

```bash
python3 -m venv /workspace/venv-tts
/workspace/venv-tts/bin/python -m pip install --upgrade pip
/workspace/venv-tts/bin/python -m pip install \
  --index-url https://download.pytorch.org/whl/cu128 \
  "torch==2.9.1+cu128"
/workspace/venv-tts/bin/python -m pip install \
  --force-reinstall --no-deps \
  --index-url https://download.pytorch.org/whl/cu128 \
  "torchaudio==2.9.1" "torchvision==0.24.1"
/workspace/venv-tts/bin/python -m pip install --no-deps \
  "chatterbox-tts==0.1.7" "conformer==0.3.2" "s3tokenizer==0.3.0"
/workspace/venv-tts/bin/python -m pip install \
  -r /workspace/requirements-tts.txt
```

Chatterbox's PyPI metadata pins PyTorch 2.6 on Python 3.12, so install it with
`--no-deps` after setting up the Spark-compatible PyTorch 2.9 stack above.
`conformer` and `s3tokenizer` also declare PyTorch as a dependency, so install
them with `--no-deps` to avoid replacing that stack; their other runtime
dependencies are listed in `requirements-tts.txt`.
Verify that CUDA is available in the TTS environment:

```bash
env -u LD_LIBRARY_PATH /workspace/venv-tts/bin/python -c \
  'import torch; print(torch.__version__, torch.cuda.is_available())'
```

The TTS server uses CUDA when available and falls back to CPU when the TTS
environment has a CPU-only PyTorch build. CPU speech generation may be slower.

The prompt API uses the development container's Python environment for student
response analysis. TTS runs in the separate Python environment so its CUDA
libraries stay isolated from the model server's stack.

Chat answers stream into the page as Ministral generates them. Once an answer
is complete, the frontend sends it to the local TTS server. The server
overwrites `output.wav` in the workspace root. The app automatically plays the
latest response when the browser permits autoplay; if playback is blocked, a
warning is shown. If speech generation fails, the text response is kept in the
chat and the speech error is shown.
After code changes, restart `prompt_server.py`; restart `start_llm.py` only if
its code changed. Vite reloads frontend changes automatically.

From the `app` directory, run `npm run start:all` to start the local model
server, prompt API, TTS server, and React app together. Press **Ctrl+C** to
stop them. The launcher starts the prompt API, model server, React app, and
optional TTS server together; it waits up to 120 seconds for TTS readiness.
If the optional `venv-tts` environment is missing, the launcher skips TTS and
continues without speech.
If a core service exits, the launcher reports it and leaves the other services
running.

## Shared model storage

The Spark container mounts the shared model volume at `/models`. Model loaders
use these shared paths instead of downloading weights into the workspace:

| Model | Shared path | Upstream source |
| --- | --- | --- |
| Ministral | `/models/Ministral-3-14B-Instruct-2512-BF16.gguf` | Existing GGUF |
| Ælæctra | `/models/aelaectra_model` | Fine-tuned workspace model |
| Mów | `/models/mow-disfluency` | [sam-castro/mow-disfluency-classifier](https://huggingface.co/sam-castro/mow-disfluency-classifier/tree/e1f59b45e03988dd55b8ff307c602f0d4567bf8c) |
| Silero VAD | `/models/silero-vad/silero_vad.onnx` | `silero-vad==6.3` package model |
| Hviske v6 | `/models/hviske-v6` | [syvai/hviske-v6](https://huggingface.co/syvai/hviske-v6/tree/323b5ffdf54ef22196340a0b37cb11e668fefc5a) |
| Chatterbox Røst v3 | `/models/chatterbox-roest-v3` | [CoRal-project/roest-v3-chatterbox-500m](https://huggingface.co/CoRal-project/roest-v3-chatterbox-500m/tree/7ce205cea6b3b36d9f60f18abb88ff21fa04ea0d) |

Keep the `/models` mount configured in
[../.devcontainer/devcontainer.json](../.devcontainer/devcontainer.json) and
ensure its host source points to the Spark shared model directory. Hviske v6
is licensed CC BY-NC 4.0; check each upstream model's license before
redistributing or using it commercially.

The model server uses llama.cpp to serve
`/models/Ministral-3-14B-Instruct-2512-BF16.gguf`. It uses the tokenizer and
chat template embedded in the GGUF and serves the OpenAI-compatible API on port
8000. The launcher sets an 8,192-token context and offloads all model layers
to the GPU. Chat responses use temperature 0.2 and top-p 0.95. Open
`/MainPage`, edit the code, type a question, and select **Send**. The current
editor contents are sent with the question, and the LLM response appears in
the chat history.
Use **Unmute** to start microphone capture. Each spoken segment is saved as
`recording.wav` in the workspace root after three seconds of silence and
transcribed by the prompt API's container Python environment using the model
from `/models/hviske-v6`; the first clip loads the Hviske model. A non-empty
transcript is sent to the LLM as the learner's question, while an empty
transcript is ignored. Selecting **Mute** saves and processes any speech in
progress before stopping the microphone. Silence without detected speech does
not create a recording. Each new segment replaces the previous `recording.wav`.
Code longer than 20,000 characters is rejected with an error. The page
confirms how many editor characters the API received. If it reports that the
API did not confirm the code, restart `prompt_server.py` so it loads the
latest version. When the editor is unchanged, the API avoids including a
duplicate copy of the previous code in the model prompt.

The Vite development server proxies `/api` requests to the local prompt API on
port 8001; the API calls `ask()` from the root `prompt.py` script.
The prompt API is not the website: opening `http://127.0.0.1:8001/` directly
returns service status. Open the URL printed by Vite to use the application.
Chat history is kept in memory only for the currently selected exercise. It is
cleared when you switch exercises or reload the page, and is never saved in
browser storage. The latest six exchanges are sent to the model as context, and
**Clear history** clears the current exercise's conversation.

Exercise starter code, learner-facing instructions, and explanation are defined
by category in `src/exercises.js`. Selecting a category displays its explanation
without sending the solution or answer key to the LLM. The exercise description
is included as context when the learner asks a question.
Saved conversations include the selected exercise ID. Run `python export_logs.py`
from the workspace root to refresh `pear_exports/conversations.csv` and create
one `conversations_<exercise-id>.csv` file for each exercise represented in the
logs. Conversations saved before exercise tracking was added have a blank
exercise ID and are included only in the combined export. Use
`python show_logs.py` to view formatted event logs in the terminal, or add
`--user-id <id>` to filter them. The report includes condition and exercise IDs,
the editor code submitted for runs, Ælæctra/Mów/Silero analysis, and whether
the exercise has a verified-solution event.
The combined `events.csv` puts `condition_id` and its A/B/C label first.
`events_condition_A.csv`, `events_condition_B.csv`, and
`events_condition_C.csv` contain condition-specific event rows.
Code runs are counted per user in the database; the Output panel shows the
user's current run number and it continues across page reloads. Each run logs
the current editor code, confidence, and belief text.

Currently, two official plugins are available:

- [@vitejs/plugin-react](https://github.com/vitejs/vite-plugin-react/blob/main/packages/plugin-react) uses [Oxc](https://oxc.rs)
- [@vitejs/plugin-react-swc](https://github.com/vitejs/vite-plugin-react/blob/main/packages/plugin-react-swc) uses [SWC](https://swc.rs/)

## React Compiler

The React Compiler is not enabled on this template because of its impact on dev & build performances. To add it, see [this documentation](https://react.dev/learn/react-compiler/installation).

## Expanding the Oxlint configuration

If you are developing a production application, we recommend using TypeScript with type-aware lint rules enabled. Check out the [TS template](https://github.com/vitejs/vite/tree/main/packages/create-vite/template-react-ts) for information on how to integrate TypeScript and Oxlint's TypeScript related rules in your project.
