# Fish Speech OpenAudio S1-mini - Installation Guide

Complete setup guide for the 0.5B parameter open-source model.

## System Requirements

- **Python**: 3.10 or 3.11 (recommended)
- **OS**: macOS, Linux, or Windows
- **GPU**: 
  - NVIDIA GPU with 12GB+ VRAM (fastest)
  - Apple Silicon M1/M2/M3 (uses MPS, slower)
  - CPU only (slowest)

## macOS Installation

### Step 1: Install Dependencies

```bash
# Install Homebrew if not present
/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"

# Install required packages
brew install python@3.11 ffmpeg git
```

### Step 2: Setup Project Directory

```bash
cd ~/Desktop/vikram/fish-speech

# Create virtual environment
python3.11 -m venv venv
source venv/bin/activate

# Upgrade pip
pip install --upgrade pip
```

### Step 3: Install PyTorch

```bash
# For macOS (Apple Silicon or Intel)
pip install torch==2.1.0 torchaudio==2.1.0

# Verify installation
python -c "import torch; print(f'PyTorch: {torch.__version__}'); print(f'MPS available: {torch.backends.mps.is_available()}')"
```

### Step 4: Clone Fish Speech

```bash
# Clone into a subdirectory
git clone https://github.com/fishaudio/fish-speech.git fish-speech-core
cd fish-speech-core
pip install -e .
cd ..
```

### Step 5: Download Model

```bash
pip install huggingface_hub[cli]

# Download OpenAudio S1-mini (0.5B, ~2GB)
huggingface-cli download fishaudio/openaudio-s1-mini \
    --local-dir fish-speech-core/checkpoints/openaudio-s1-mini
```

### Step 6: Install Wrapper Dependencies

```bash
pip install -r requirements.txt
```

### Step 7: Start Servers

**Terminal 1 - Fish Speech API Server:**
```bash
cd ~/Desktop/vikram/fish-speech
source venv/bin/activate
cd fish-speech-core

python -m tools.api_server \
    --listen 0.0.0.0:8080 \
    --llama-checkpoint-path checkpoints/openaudio-s1-mini \
    --decoder-checkpoint-path checkpoints/openaudio-s1-mini/codec.pth \
    --decoder-config-name modded_dac_vq
```

**Terminal 2 - Wrapper API:**
```bash
cd ~/Desktop/vikram/fish-speech
source venv/bin/activate

export FISH_SPEECH_API_URL="http://localhost:8080"
export AWS_ACCESS_KEY_ID="your-key"
export AWS_SECRET_ACCESS_KEY="your-secret"

python fish_speech_wrapper.py
```

### Step 8: Test

```bash
# Test Fish Speech directly
curl -X POST "http://localhost:8080/v1/tts" \
    -H "Content-Type: application/json" \
    -d '{"text": "Hello from Fish Speech!"}' \
    --output test.wav

# Play audio (macOS)
afplay test.wav

# Test wrapper
curl http://localhost:8000/health
```

---

## Linux Installation

### Step 1: Install Dependencies

```bash
# Ubuntu/Debian
sudo apt update
sudo apt install -y git ffmpeg python3.11 python3.11-venv python3-pip

# RHEL/CentOS
sudo yum install -y git ffmpeg python3.11
```

### Step 2: Setup Environment

```bash
cd ~/fish-speech  # or your preferred directory

python3.11 -m venv venv
source venv/bin/activate
pip install --upgrade pip
```

### Step 3: Install PyTorch (CUDA)

```bash
# For CUDA 11.8
pip install torch==2.1.0 torchaudio==2.1.0 --index-url https://download.pytorch.org/whl/cu118

# For CUDA 12.1
pip install torch==2.1.0 torchaudio==2.1.0 --index-url https://download.pytorch.org/whl/cu121

# Verify CUDA
python -c "import torch; print(f'CUDA: {torch.cuda.is_available()}')"
```

### Step 4-8: Same as macOS

Follow steps 4-8 from the macOS section above.

**Linux-specific**: You can use `--compile` flag for 10x faster inference:
```bash
python -m tools.api_server \
    --listen 0.0.0.0:8080 \
    --llama-checkpoint-path checkpoints/openaudio-s1-mini \
    --decoder-checkpoint-path checkpoints/openaudio-s1-mini/codec.pth \
    --decoder-config-name modded_dac_vq \
    --compile
```

---

## API Reference

### Fish Speech Server (port 8080)

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/health` | GET | Health check |
| `/v1/tts` | POST | Text-to-speech |
| `/docs` | GET | Swagger documentation |

### Wrapper API (port 8000)

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/health` | GET | Health check (both servers) |
| `/audio/runsync` | POST | TTS with S3 (HierSpeech++ compatible) |
| `/audio/clean` | POST | Clean/normalize voice sample |
| `/audio/tts` | POST | Direct TTS (returns audio) |
| `/audio/tts/json` | POST | TTS with JSON (base64 response) |

---

## Troubleshooting

### "MPS backend out of memory" (Mac)
```bash
export PYTORCH_MPS_HIGH_WATERMARK_RATIO=0.7
```

### Very slow on Mac
- Expected: ~0.3-0.5x realtime on M1/M2
- Use shorter text (<200 chars)
- Use shorter reference audio (10-15s)

### "Module not found"
```bash
cd fish-speech-core
pip install -e .
```

### Port in use
```bash
lsof -i :8080
kill -9 <PID>
```

---

## Performance

| Hardware | Speed | Notes |
|----------|-------|-------|
| RTX 4090 | ~7x realtime | With --compile |
| RTX 3080 | ~3x realtime | With --compile |
| M3 Max | ~0.5-0.8x realtime | No compile |
| M1 | ~0.3-0.5x realtime | No compile |
| CPU | ~0.1x realtime | Very slow |

"1x realtime" = 10s of audio takes 10s to generate.
