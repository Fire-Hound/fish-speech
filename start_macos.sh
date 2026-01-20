#!/bin/bash
# Fish Speech Startup Script for macOS
# Usage: ./start_macos.sh [server|wrapper|both|test]

set -e

# Configuration
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
FISH_SPEECH_CORE="$SCRIPT_DIR/fish-speech-core"
CHECKPOINT_PATH="checkpoints/openaudio-s1-mini"
FISH_SPEECH_PORT="${FISH_SPEECH_PORT:-8080}"
WRAPPER_PORT="${WRAPPER_PORT:-8000}"

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

log_info() { echo -e "${GREEN}[INFO]${NC} $1"; }
log_warn() { echo -e "${YELLOW}[WARN]${NC} $1"; }
log_error() { echo -e "${RED}[ERROR]${NC} $1"; }
log_step() { echo -e "${BLUE}[STEP]${NC} $1"; }

activate_venv() {
    if [ -f "$SCRIPT_DIR/venv/bin/activate" ]; then
        source "$SCRIPT_DIR/venv/bin/activate"
        log_info "Virtual environment activated"
    else
        log_error "Virtual environment not found at $SCRIPT_DIR/venv"
        log_info "Create it with: python3.11 -m venv venv"
        exit 1
    fi
}

check_model() {
    if [ -d "$FISH_SPEECH_CORE/$CHECKPOINT_PATH" ]; then
        log_info "Model found"
    else
        log_error "Model not found at $FISH_SPEECH_CORE/$CHECKPOINT_PATH"
        log_info "Download with:"
        echo "  huggingface-cli download fishaudio/openaudio-s1-mini --local-dir $FISH_SPEECH_CORE/$CHECKPOINT_PATH"
        exit 1
    fi
}

check_fish_speech_core() {
    if [ -d "$FISH_SPEECH_CORE" ]; then
        log_info "Fish Speech core found"
    else
        log_error "Fish Speech core not found at $FISH_SPEECH_CORE"
        log_info "Clone with:"
        echo "  git clone https://github.com/fishaudio/fish-speech.git $FISH_SPEECH_CORE"
        exit 1
    fi
}

start_fish_speech() {
    log_step "Starting Fish Speech API server on port $FISH_SPEECH_PORT..."
    
    cd "$FISH_SPEECH_CORE"
    
    # Note: Don't use --compile on Mac
    python -m tools.api_server \
        --listen 0.0.0.0:$FISH_SPEECH_PORT \
        --llama-checkpoint-path "$CHECKPOINT_PATH" \
        --decoder-checkpoint-path "$CHECKPOINT_PATH/codec.pth" \
        --decoder-config-name modded_dac_vq
}

start_wrapper() {
    log_step "Starting wrapper API on port $WRAPPER_PORT..."
    
    cd "$SCRIPT_DIR"
    
    if [ ! -f "fish_speech_wrapper.py" ]; then
        log_error "fish_speech_wrapper.py not found"
        exit 1
    fi
    
    export FISH_SPEECH_API_URL="http://localhost:$FISH_SPEECH_PORT"
    export PORT="$WRAPPER_PORT"
    export AUDIO_SAMPLES_DIR="$SCRIPT_DIR/audio-samples"
    
    mkdir -p "$AUDIO_SAMPLES_DIR"
    
    python fish_speech_wrapper.py
}

wait_for_server() {
    local url=$1
    local name=$2
    local max_wait=120
    local waited=0
    
    log_info "Waiting for $name..."
    while [ $waited -lt $max_wait ]; do
        if curl -s "$url/health" > /dev/null 2>&1; then
            log_info "$name is ready!"
            return 0
        fi
        sleep 2
        waited=$((waited + 2))
        echo -n "."
    done
    echo ""
    log_error "$name failed to start"
    return 1
}

start_both() {
    log_step "Starting both servers..."
    
    # Start Fish Speech in background
    start_fish_speech &
    FISH_PID=$!
    
    if ! wait_for_server "http://localhost:$FISH_SPEECH_PORT" "Fish Speech"; then
        kill $FISH_PID 2>/dev/null
        exit 1
    fi
    
    # Start wrapper in background
    start_wrapper &
    WRAPPER_PID=$!
    
    sleep 3
    
    echo ""
    log_info "════════════════════════════════════════════════"
    log_info "Both servers running!"
    log_info "  Fish Speech: http://localhost:$FISH_SPEECH_PORT"
    log_info "  Wrapper:     http://localhost:$WRAPPER_PORT"
    log_info "  Docs:        http://localhost:$FISH_SPEECH_PORT/docs"
    log_info "════════════════════════════════════════════════"
    log_info "Press Ctrl+C to stop"
    
    trap "log_info 'Stopping...'; kill $FISH_PID $WRAPPER_PID 2>/dev/null; exit 0" SIGINT SIGTERM
    wait $FISH_PID $WRAPPER_PID
}

run_test() {
    log_step "Testing setup..."
    
    if curl -s "http://localhost:$FISH_SPEECH_PORT/health" > /dev/null; then
        log_info "✓ Fish Speech server running"
        
        log_info "Generating test audio..."
        curl -s -X POST "http://localhost:$FISH_SPEECH_PORT/v1/tts" \
            -H "Content-Type: application/json" \
            -d '{"text": "Hello, this is a test of Fish Speech."}' \
            --output /tmp/fish_test.wav
        
        if [ -s /tmp/fish_test.wav ]; then
            log_info "✓ TTS working!"
            log_info "Playing audio..."
            afplay /tmp/fish_test.wav
            rm /tmp/fish_test.wav
        else
            log_error "✗ TTS failed"
        fi
    else
        log_error "✗ Fish Speech server not running"
    fi
    
    if curl -s "http://localhost:$WRAPPER_PORT/health" > /dev/null; then
        log_info "✓ Wrapper API running"
    else
        log_warn "○ Wrapper API not running"
    fi
}

show_help() {
    echo "Fish Speech macOS Startup Script"
    echo ""
    echo "Usage: $0 [command]"
    echo ""
    echo "Commands:"
    echo "  server   Start Fish Speech API server"
    echo "  wrapper  Start wrapper API"
    echo "  both     Start both (default)"
    echo "  test     Test servers"
    echo "  help     Show this help"
    echo ""
    echo "Environment variables:"
    echo "  AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY  - For S3"
    echo "  FISH_SPEECH_PORT  - Default: 8080"
    echo "  WRAPPER_PORT      - Default: 8000"
}

# Main
cd "$SCRIPT_DIR"

case "${1:-both}" in
    server)
        activate_venv
        check_fish_speech_core
        check_model
        start_fish_speech
        ;;
    wrapper)
        activate_venv
        start_wrapper
        ;;
    both)
        activate_venv
        check_fish_speech_core
        check_model
        start_both
        ;;
    test)
        run_test
        ;;
    help|--help|-h)
        show_help
        ;;
    *)
        log_error "Unknown command: $1"
        show_help
        exit 1
        ;;
esac
