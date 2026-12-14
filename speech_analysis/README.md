# Speech analysis benchmarking

`mow_benchmark_examples.txt` contains the student messages, one per line.
Run the Mów-only benchmark from the workspace root with:

```bash
python -m speech_analysis.benchmark_mow --mow-only \
  --output speech_analysis/mow-only-results.csv
```

By default, the benchmark also calls the running local prompt API at
`http://127.0.0.1:8001/api/ask`. That path runs Ælæctra and Mów, then requests
the app's LLM answer. Start the app's prompt API and model server first, then
run:

```bash
python -m speech_analysis.benchmark_mow \
  --output speech_analysis/full-system-results.csv
```

The app comparison sends each transcript as an independent typed question
without a participant ID, so benchmark requests are not written to participant
logs. It does use the live model server and may take time for 98 generated
answers. Ælæctra, Mów, and Hviske load when the prompt API starts, so model
startup time is excluded from per-request latency; the first request can still
include cold-inference overhead.

The CSV contains a row per message, Mów's token-level `O`, `FP`, `RP`, `RV`,
and `PW` predictions, aggregate label counts, measured latencies, resource
snapshots, and (when enabled) the generated answer. A sibling
`.summary.json` reports mean, median, 95th-percentile, minimum, and maximum
latency. CPU and memory snapshots are system-wide; they include unrelated
processes, while benchmark-process CPU time and RSS do not include the separate
app/model-server processes.

The installed ONNX Runtime provider can be selected with `--provider`.
`CUDAExecutionProvider` must be available in the active runtime to use a GPU;
the benchmark fails explicitly if the requested provider is missing. This
machine currently has CPU and Azure providers only. GPU utilization and power
are not sampled; compare provider selection and latency only when a GPU
provider is installed. These examples have no ground-truth tags, so the
benchmark exports predictions for manual review and does not calculate
classification accuracy.

The full-system comparison starts from text at `/api/ask`; it includes
Ælæctra, Mów, and the LLM answer, but not microphone capture, VAD, ASR, browser
rendering, or TTS.

To benchmark another newline-delimited transcript file, pass `--input
path/to/messages.txt`. `--limit N` runs only the first N non-empty lines.
