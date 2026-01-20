"""
Fish Speech API Wrapper for OpenAudio S1-mini

This wrapper connects to the official Fish Speech tools.api_server
and adds your business logic (S3 integration, caching, etc.)

Prerequisites:
    1. Fish Speech API server running (see INSTALL.md)
    2. pip install fastapi uvicorn httpx boto3 python-multipart pydantic

Usage:
    export AWS_ACCESS_KEY_ID="your-key"
    export AWS_SECRET_ACCESS_KEY="your-secret"
    export FISH_SPEECH_API_URL="http://localhost:8080"
    python fish_speech_wrapper.py
"""

import os
import io
import base64
import logging
import traceback
import hashlib
from typing import Optional
from datetime import datetime

import httpx
from fastapi import FastAPI, HTTPException, UploadFile, File, Form
from fastapi.responses import Response
from pydantic import BaseModel
import boto3
from botocore.exceptions import ClientError

# ============================================================================
# CONFIGURATION
# ============================================================================

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Fish Speech API server URL
FISH_SPEECH_API_URL = os.environ.get("FISH_SPEECH_API_URL", "http://localhost:8080")

# AWS Configuration - USE ENVIRONMENT VARIABLES!
AWS_ACCESS_KEY_ID = os.environ.get("AWS_ACCESS_KEY_ID")
AWS_SECRET_ACCESS_KEY = os.environ.get("AWS_SECRET_ACCESS_KEY")
AWS_REGION = os.environ.get("AWS_REGION", "us-east-1")
S3_INPUT_BUCKET = os.environ.get("S3_INPUT_BUCKET", "crushchat-audio-samples")
S3_OUTPUT_BUCKET = os.environ.get("S3_OUTPUT_BUCKET", "crushchat-audio-output")

# Local cache directory
AUDIO_SAMPLES_DIR = os.environ.get("AUDIO_SAMPLES_DIR", "./audio-samples")

# Request timeout (Fish Speech can take a while for long texts)
REQUEST_TIMEOUT = float(os.environ.get("REQUEST_TIMEOUT", "180"))

# ============================================================================
# AWS SETUP
# ============================================================================

def get_s3_session():
    """Get boto3 session with proper credentials."""
    if AWS_ACCESS_KEY_ID and AWS_SECRET_ACCESS_KEY:
        return boto3.Session(
            aws_access_key_id=AWS_ACCESS_KEY_ID,
            aws_secret_access_key=AWS_SECRET_ACCESS_KEY,
            region_name=AWS_REGION
        )
    else:
        # Use default credential chain (IAM role, env, ~/.aws/credentials)
        return boto3.Session(region_name=AWS_REGION)

# Create samples directory
os.makedirs(AUDIO_SAMPLES_DIR, exist_ok=True)

# ============================================================================
# FISH SPEECH CLIENT
# ============================================================================

class FishSpeechClient:
    """
    Client for Fish Speech's official HTTP API (tools.api_server).
    
    API Docs: http://localhost:8080/docs
    """
    
    def __init__(self, base_url: str = FISH_SPEECH_API_URL):
        self.base_url = base_url.rstrip("/")
        logger.info(f"Fish Speech client initialized with URL: {self.base_url}")
        
    async def health_check(self) -> dict:
        """Check if Fish Speech server is running."""
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                response = await client.get(f"{self.base_url}/health")
                if response.status_code == 200:
                    return {"status": "healthy", "data": response.json()}
                return {"status": "unhealthy", "code": response.status_code}
        except httpx.ConnectError:
            return {"status": "unreachable", "error": "Cannot connect to Fish Speech server"}
        except Exception as e:
            return {"status": "error", "error": str(e)}
    
    async def text_to_speech(
        self,
        text: str,
        reference_audio_path: Optional[str] = None,
        reference_text: Optional[str] = None,
        max_new_tokens: int = 1024,
        chunk_length: int = 200,
        top_p: float = 0.7,
        repetition_penalty: float = 1.2,
        temperature: float = 0.7,
        seed: Optional[int] = None,
        output_format: str = "wav"
    ) -> bytes:
        """
        Generate speech using Fish Speech API.
        
        Args:
            text: Text to synthesize
            reference_audio_path: Path to reference audio for voice cloning
            reference_text: Transcript of reference audio (improves quality)
            max_new_tokens: Maximum tokens to generate (longer = more audio)
            chunk_length: Text chunk length for processing
            top_p: Nucleus sampling parameter (0.0-1.0)
            repetition_penalty: Penalty for repeated tokens (1.0 = no penalty)
            temperature: Sampling temperature (higher = more random)
            seed: Random seed for reproducibility
            output_format: Output format (wav, mp3, flac)
            
        Returns:
            Audio bytes in specified format
        """
        # Build request payload
        payload = {
            "text": text,
            "normalize": True,
            "format": output_format,
            "max_new_tokens": max_new_tokens,
            "chunk_length": chunk_length,
            "top_p": top_p,
            "repetition_penalty": repetition_penalty,
            "temperature": temperature,
        }
        
        # Add seed if specified
        if seed is not None:
            payload["seed"] = seed
            
        # Add reference audio for voice cloning
        if reference_audio_path and os.path.exists(reference_audio_path):
            logger.info(f"Loading reference audio: {reference_audio_path}")
            with open(reference_audio_path, "rb") as f:
                audio_bytes = f.read()
            
            # Base64 encode the audio
            payload["reference_audio"] = base64.b64encode(audio_bytes).decode("utf-8")
            
            # Add reference text if provided (improves cloning quality)
            if reference_text:
                payload["reference_text"] = reference_text
                
            logger.info(f"Reference audio loaded: {len(audio_bytes)} bytes")
        
        # Make request to Fish Speech server
        logger.info(f"Sending TTS request: {len(text)} chars, format={output_format}")
        
        try:
            async with httpx.AsyncClient(timeout=REQUEST_TIMEOUT) as client:
                response = await client.post(
                    f"{self.base_url}/v1/tts",
                    json=payload
                )
                
                if response.status_code != 200:
                    error_text = response.text
                    logger.error(f"Fish Speech API error ({response.status_code}): {error_text}")
                    raise HTTPException(
                        status_code=response.status_code,
                        detail=f"Fish Speech API error: {error_text}"
                    )
                
                audio_data = response.content
                logger.info(f"TTS complete: {len(audio_data)} bytes")
                return audio_data
                
        except httpx.ConnectError:
            logger.error("Cannot connect to Fish Speech server")
            raise HTTPException(
                status_code=503,
                detail="Fish Speech server is not available. Please ensure it's running."
            )
        except httpx.TimeoutException:
            logger.error("Fish Speech request timed out")
            raise HTTPException(
                status_code=504,
                detail="Fish Speech request timed out. Try shorter text or increase timeout."
            )


# ============================================================================
# FASTAPI APPLICATION
# ============================================================================

app = FastAPI(
    title="Fish Speech API Wrapper",
    description="Wrapper for Fish Speech OpenAudio S1-mini with S3 integration",
    version="1.0.0"
)

# Initialize client
fish_client = FishSpeechClient()


# ============================================================================
# PYDANTIC MODELS (Compatible with HierSpeech++ API)
# ============================================================================

class AudioGenerationRequest(BaseModel):
    """Request model matching HierSpeech++ interface."""
    text: str
    hashString: str
    sampleFile: str
    # Fish Speech specific parameters
    temperature: float = 0.7
    top_p: float = 0.7
    repetition_penalty: float = 1.2
    max_new_tokens: int = 1024
    seed: int = 42


class AudioCleanRequest(BaseModel):
    """Request for audio cleaning."""
    sampleFile: str


class AudioOutput(BaseModel):
    """Response model."""
    output: str


# ============================================================================
# ENDPOINTS
# ============================================================================

@app.on_event("startup")
async def startup():
    """Check Fish Speech server on startup."""
    logger.info("Starting Fish Speech API Wrapper...")
    logger.info(f"Fish Speech URL: {FISH_SPEECH_API_URL}")
    logger.info(f"Audio samples dir: {AUDIO_SAMPLES_DIR}")
    
    health = await fish_client.health_check()
    if health["status"] == "healthy":
        logger.info("✓ Fish Speech server is running")
    else:
        logger.warning(f"⚠ Fish Speech server status: {health}")


@app.get("/health")
async def health_check():
    """Health check for both wrapper and Fish Speech server."""
    fish_health = await fish_client.health_check()
    
    return {
        "wrapper": "healthy",
        "fish_speech": fish_health,
        "config": {
            "fish_speech_url": FISH_SPEECH_API_URL,
            "s3_input_bucket": S3_INPUT_BUCKET,
            "s3_output_bucket": S3_OUTPUT_BUCKET,
        }
    }


@app.post("/audio/runsync", response_model=AudioOutput)
async def audio_generation(data: AudioGenerationRequest):
    """
    Generate audio from text using a voice sample.
    
    This endpoint is compatible with the HierSpeech++ API interface.
    """
    try:
        text = data.text
        hash_string = data.hashString
        sample_file = data.sampleFile
        
        logger.info(f"Audio generation request:")
        logger.info(f"  Text: {text[:100]}{'...' if len(text) > 100 else ''}")
        logger.info(f"  Hash: {hash_string}")
        logger.info(f"  Sample: {sample_file}")
        
        # S3 setup
        session = get_s3_session()
        s3 = session.resource('s3')
        input_bucket = s3.Bucket(S3_INPUT_BUCKET)
        output_bucket = s3.Bucket(S3_OUTPUT_BUCKET)
        
        # Local file path
        local_file = os.path.join(AUDIO_SAMPLES_DIR, sample_file)
        
        # Download sample if not cached locally
        if not os.path.isfile(local_file):
            try:
                logger.info(f"Downloading from S3: {sample_file}")
                input_bucket.download_file(sample_file, local_file)
                logger.info(f"Downloaded to: {local_file}")
            except ClientError as e:
                logger.error(f"S3 download failed: {e}")
                raise HTTPException(
                    status_code=400, 
                    detail=f"Voice sample not found: {sample_file}"
                )
        
        # Check if output already exists (caching)
        output_filename = f"{hash_string}.wav"
        output_url = f"https://{S3_OUTPUT_BUCKET}.s3.{AWS_REGION}.amazonaws.com/{output_filename}"
        
        try:
            output_bucket.Object(output_filename).load()
            logger.info(f"Cache hit: {output_url}")
            return AudioOutput(output=output_url)
        except ClientError:
            pass  # Not cached, generate it
        
        # Generate audio with Fish Speech
        logger.info("Generating audio with Fish Speech...")
        audio_bytes = await fish_client.text_to_speech(
            text=text,
            reference_audio_path=local_file,
            temperature=data.temperature,
            top_p=data.top_p,
            repetition_penalty=data.repetition_penalty,
            max_new_tokens=data.max_new_tokens,
            seed=data.seed,
            output_format="wav"
        )
        
        # Upload to S3
        logger.info(f"Uploading to S3: {output_filename}")
        output_bucket.put_object(
            Key=output_filename,
            Body=audio_bytes,
            ContentType="audio/wav"
        )
        
        logger.info(f"Success: {output_url}")
        return AudioOutput(output=output_url)
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Audio generation failed: {traceback.format_exc()}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/audio/clean", response_model=AudioOutput)
async def audio_clean(data: AudioCleanRequest):
    """
    Clean and prepare audio sample for voice cloning.
    
    - Trims to first 30 seconds
    - Normalizes audio levels
    - Converts to optimal format for Fish Speech
    """
    try:
        sample_file = data.sampleFile
        logger.info(f"Cleaning audio: {sample_file}")
        
        local_file = os.path.join(AUDIO_SAMPLES_DIR, sample_file)
        
        # S3 setup
        session = get_s3_session()
        s3 = session.resource('s3')
        bucket = s3.Bucket(S3_INPUT_BUCKET)
        
        # Download from S3
        try:
            bucket.download_file(sample_file, local_file)
        except ClientError as e:
            raise HTTPException(status_code=400, detail=f"File not found: {sample_file}")
        
        # Process with ffmpeg
        # - Trim to 30 seconds (Fish Speech recommends 10-30s for cloning)
        # - Convert to WAV (most compatible)
        # - Mono channel (voice cloning works better)
        # - 44.1kHz sample rate (Fish Speech native)
        # - Normalize audio levels
        
        base_name = os.path.splitext(sample_file)[0]
        cleaned_filename = f"{base_name}-cleaned.wav"
        cleaned_path = os.path.join(AUDIO_SAMPLES_DIR, cleaned_filename)
        
        ffmpeg_cmd = (
            f'ffmpeg -y -i "{local_file}" '
            f'-ss 0 -t 30 '           # Trim to 30 seconds
            f'-ar 44100 '              # 44.1kHz sample rate
            f'-ac 1 '                  # Mono
            f'-filter:a loudnorm '     # Normalize audio
            f'"{cleaned_path}"'
        )
        
        logger.info(f"Running: {ffmpeg_cmd}")
        result = os.system(ffmpeg_cmd)
        
        if result != 0 or not os.path.exists(cleaned_path):
            raise HTTPException(status_code=400, detail="Audio processing failed")
        
        # Upload cleaned version back to S3
        # We'll save it with original name so it's used for future requests
        with open(cleaned_path, "rb") as f:
            bucket.put_object(
                Key=sample_file,
                Body=f.read(),
                ContentType="audio/wav"
            )
        
        # Also keep locally
        if cleaned_path != local_file:
            os.replace(cleaned_path, local_file)
        
        output_url = f"https://{S3_INPUT_BUCKET}.s3.{AWS_REGION}.amazonaws.com/{sample_file}"
        logger.info(f"Cleaned and uploaded: {output_url}")
        
        return AudioOutput(output=output_url)
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Audio cleaning failed: {traceback.format_exc()}")
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/audio/tts")
async def direct_tts(
    text: str = Form(..., description="Text to synthesize"),
    reference_audio: Optional[UploadFile] = File(None, description="Reference audio for voice cloning"),
    reference_text: Optional[str] = Form(None, description="Transcript of reference audio"),
    temperature: float = Form(0.7, description="Sampling temperature"),
    top_p: float = Form(0.7, description="Top-p sampling"),
    repetition_penalty: float = Form(1.2, description="Repetition penalty"),
    max_new_tokens: int = Form(1024, description="Maximum tokens"),
    seed: Optional[int] = Form(None, description="Random seed"),
    output_format: str = Form("wav", description="Output format: wav, mp3, flac")
):
    """
    Direct TTS endpoint - returns audio file without S3.
    
    Use this for testing or when you don't need S3 integration.
    """
    try:
        ref_path = None
        
        # Handle uploaded reference audio
        if reference_audio:
            ref_path = os.path.join(
                AUDIO_SAMPLES_DIR, 
                f"temp_{datetime.now().strftime('%Y%m%d%H%M%S')}_{reference_audio.filename}"
            )
            with open(ref_path, "wb") as f:
                content = await reference_audio.read()
                f.write(content)
            logger.info(f"Saved reference audio: {ref_path}")
        
        try:
            audio_bytes = await fish_client.text_to_speech(
                text=text,
                reference_audio_path=ref_path,
                reference_text=reference_text,
                temperature=temperature,
                top_p=top_p,
                repetition_penalty=repetition_penalty,
                max_new_tokens=max_new_tokens,
                seed=seed,
                output_format=output_format
            )
        finally:
            # Clean up temp file
            if ref_path and os.path.exists(ref_path):
                os.remove(ref_path)
        
        # Determine content type
        content_types = {
            "wav": "audio/wav",
            "mp3": "audio/mpeg",
            "flac": "audio/flac"
        }
        
        return Response(
            content=audio_bytes,
            media_type=content_types.get(output_format, "audio/wav"),
            headers={
                "Content-Disposition": f"attachment; filename=output.{output_format}"
            }
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Direct TTS failed: {traceback.format_exc()}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/audio/tts/json")
async def direct_tts_json(
    text: str,
    reference_audio_base64: Optional[str] = None,
    reference_text: Optional[str] = None,
    temperature: float = 0.7,
    top_p: float = 0.7,
    repetition_penalty: float = 1.2,
    max_new_tokens: int = 1024,
    seed: Optional[int] = None,
    output_format: str = "wav"
):
    """
    Direct TTS with JSON body - returns base64 encoded audio.
    
    Useful for API clients that prefer JSON over multipart.
    """
    try:
        ref_path = None
        
        # Handle base64 encoded reference audio
        if reference_audio_base64:
            ref_path = os.path.join(
                AUDIO_SAMPLES_DIR,
                f"temp_{datetime.now().strftime('%Y%m%d%H%M%S')}.wav"
            )
            with open(ref_path, "wb") as f:
                f.write(base64.b64decode(reference_audio_base64))
        
        try:
            audio_bytes = await fish_client.text_to_speech(
                text=text,
                reference_audio_path=ref_path,
                reference_text=reference_text,
                temperature=temperature,
                top_p=top_p,
                repetition_penalty=repetition_penalty,
                max_new_tokens=max_new_tokens,
                seed=seed,
                output_format=output_format
            )
        finally:
            if ref_path and os.path.exists(ref_path):
                os.remove(ref_path)
        
        return {
            "audio": base64.b64encode(audio_bytes).decode("utf-8"),
            "format": output_format,
            "size_bytes": len(audio_bytes)
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Direct TTS JSON failed: {traceback.format_exc()}")
        raise HTTPException(status_code=500, detail=str(e))


# ============================================================================
# MAIN
# ============================================================================

if __name__ == "__main__":
    import uvicorn
    
    port = int(os.environ.get("PORT", "8000"))
    host = os.environ.get("HOST", "0.0.0.0")
    
    logger.info(f"Starting wrapper server on {host}:{port}")
    uvicorn.run(app, host=host, port=port)
