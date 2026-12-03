FROM nvcr.io/nvidia/vllm:26.01-py3

RUN apt-get update && \
    apt-get install -y git curl ffmpeg ca-certificates gnupg && \
    install -d /etc/apt/keyrings && \
    curl -fsSL https://deb.nodesource.com/gpgkey/nodesource-repo.gpg.key | gpg --dearmor -o /etc/apt/keyrings/nodesource.gpg && \
    echo "deb [signed-by=/etc/apt/keyrings/nodesource.gpg] https://deb.nodesource.com/node_22.x nodistro main" > /etc/apt/sources.list.d/nodesource.list && \
    apt-get update && \
    apt-get install -y nodejs && \
    rm -rf /var/lib/apt/lists/*

RUN python -m pip install onnxruntime
RUN python -m pip install --no-cache-dir --no-deps vllm-gguf-plugin

WORKDIR /workspace