# Fish Speech OpenAudio S1-mini API

A FastAPI wrapper for [Fish Speech](https://github.com/fishaudio/fish-speech) OpenAudio S1-mini (0.5B parameter model) with S3 integration.

This is a migration from HierSpeech++ to Fish Speech, maintaining API compatibility.

## Features

- 🎤 Text-to-Speech with voice cloning
- 🌍 Multi-language support (English, Japanese, Korean, Chinese, French, German, Arabic, Spanish)
- 😊 Emotion control markers
- ☁️ S3 integration for audio storage
- 🔄 HierSpeech++ API compatible

## Quick Start (macOS)

```bash
# 1. Setup
cd ~/Desktop/vikram/fish-speech
python3.11 -m venv venv
source venv/bin/activate

# 2. Install PyTorch
pip install torch==2.1.0 torchaudio==2.1.0

# 3. Clone and install Fish Speech
git clone https://github.com/fishaudio/fish-speech.git fish-speech-core
cd fish-speech-core
pip install -e .
cd ..

# 4. Download model
pip install huggingface_hub[cli]
huggingface-cli download fishaudio/openaudio-s1-mini --local-dir fish-speech-core/checkpoints/openaudio-s1-mini

# 5. Start Fish Speech server
cd fish-speech-core
python -m tools.api_server \
    --listen 0.0.0.0:8080 \
    --llama-checkpoint-path checkpoints/openaudio-s1-mini \
    --decoder-checkpoint-path checkpoints/openaudio-s1-mini/codec.pth \
    --decoder-config-name modded_dac_vq

# 6. In new terminal, start wrapper
cd ~/Desktop/vikram/fish-speech
source venv/bin/activate
pip install -r requirements.txt
export FISH_SPEECH_API_URL="http://localhost:8080"
python fish_speech_wrapper.py
```

## API Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/health` | GET | Health check |
| `/audio/runsync` | POST | Generate audio with S3 (HierSpeech++ compatible) |
| `/audio/clean` | POST | Clean/normalize voice sample |
| `/audio/tts` | POST | Direct TTS (returns audio file) |

## Environment Variables

```bash
# Required for S3 features
export AWS_ACCESS_KEY_ID="your-key"
export AWS_SECRET_ACCESS_KEY="your-secret"
export AWS_REGION="us-east-1"

# Fish Speech server
export FISH_SPEECH_API_URL="http://localhost:8080"

# Optional
export S3_INPUT_BUCKET="your-input-bucket"
export S3_OUTPUT_BUCKET="your-output-bucket"
export AUDIO_SAMPLES_DIR="./audio-samples"
```

## Project Structure

```
fish-speech/
├── fish_speech_wrapper.py   # Main API wrapper
├── requirements.txt         # Python dependencies
├── start_macos.sh          # macOS startup script
├── test_api.py             # Test script
├── .env.example            # Environment template
├── .gitignore              # Git ignore file
├── INSTALL.md              # Detailed installation guide
└── fish-speech-core/       # Fish Speech repo (clone here)
    └── checkpoints/
        └── openaudio-s1-mini/  # Model files
```

## License

- This wrapper: MIT
- Fish Speech model: CC-BY-NC-SA-4.0 (Non-commercial)

## Links

- [Fish Speech GitHub](https://github.com/fishaudio/fish-speech)
- [OpenAudio S1-mini on HuggingFace](https://huggingface.co/fishaudio/openaudio-s1-mini)
- [Fish Audio (Commercial API)](https://fish.audio)
