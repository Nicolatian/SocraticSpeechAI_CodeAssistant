FROM nvcr.io/nvidia/vllm:26.11-py3

ARG LLAMA_CPP_REF=d4adfb478e8f217a971686ed37a8cedd7c9cc7dd

RUN apt-get update && \
    apt-get install -y git curl ffmpeg ca-certificates gnupg cmake build-essential && \
    install -d /etc/apt/keyrings && \
    curl -fsSL https://developer.download.nvidia.com/compute/cuda/repos/ubuntu2404/sbsa/3bf863cc.pub | \
      gpg --dearmor -o /etc/apt/keyrings/cuda-archive-keyring.gpg && \
    echo "deb [signed-by=/etc/apt/keyrings/cuda-archive-keyring.gpg] https://developer.download.nvidia.com/compute/cuda/repos/ubuntu2404/sbsa/ /" \
      > /etc/apt/sources.list.d/cuda.list && \
    curl -fsSL https://deb.nodesource.com/gpgkey/nodesource-repo.gpg.key | gpg --dearmor -o /etc/apt/keyrings/nodesource.gpg && \
    echo "deb [signed-by=/etc/apt/keyrings/nodesource.gpg] https://deb.nodesource.com/node_22.x nodistro main" > /etc/apt/sources.list.d/nodesource.list && \
    apt-get update && \
    apt-get install -y nodejs libcufft-13-0=12.0.0.61-1 && \
    rm -rf /var/lib/apt/lists/*

RUN git init /opt/llama.cpp && \
    git -C /opt/llama.cpp remote add origin https://github.com/ggml-org/llama.cpp.git && \
    git -C /opt/llama.cpp fetch --depth 1 origin "${LLAMA_CPP_REF}" && \
    git -C /opt/llama.cpp checkout --detach FETCH_HEAD && \
    cmake -S /opt/llama.cpp -B /opt/llama.cpp/build \
      -DGGML_CUDA=ON \
      -DCMAKE_CUDA_ARCHITECTURES=121 \
      -DCMAKE_BUILD_TYPE=Release && \
    cmake --build /opt/llama.cpp/build --target llama-server -j 8

ENV PATH="/opt/llama.cpp/build/bin:${PATH}"
ENV LD_LIBRARY_PATH="/usr/local/cuda-13.0/targets/sbsa-linux/lib:${LD_LIBRARY_PATH}"

COPY speech_analysis/requirements-vad.txt /tmp/requirements-vad.txt

RUN python -m pip install --no-cache-dir \
      onnxruntime librosa scikit-learn "transformers==4.57.1" && \
    python -m pip install --no-cache-dir -r /tmp/requirements-vad.txt

WORKDIR /workspace