#!/usr/bin/env python3
"""
Test script for Fish Speech API

Usage:
    python test_api.py
    python test_api.py --reference voice_sample.wav
"""

import argparse
import base64
import sys
from pathlib import Path

try:
    import httpx
except ImportError:
    print("Please install httpx: pip install httpx")
    sys.exit(1)


def test_health(base_url: str, name: str) -> bool:
    """Test health endpoint."""
    print(f"\n📡 Testing {name} health: {base_url}/health")
    try:
        response = httpx.get(f"{base_url}/health", timeout=10)
        print(f"   Status: {response.status_code}")
        if response.status_code == 200:
            print(f"   ✅ {name} is healthy")
            return True
        return False
    except httpx.ConnectError:
        print(f"   ❌ Cannot connect to {name}")
        return False
    except Exception as e:
        print(f"   ❌ Error: {e}")
        return False


def test_tts(base_url: str, text: str, output_file: str) -> bool:
    """Test TTS endpoint."""
    print(f"\n🎤 Testing TTS: {base_url}/v1/tts")
    print(f"   Text: {text[:50]}...")
    
    try:
        response = httpx.post(
            f"{base_url}/v1/tts",
            json={"text": text},
            timeout=120
        )
        
        if response.status_code == 200:
            Path(output_file).write_bytes(response.content)
            print(f"   ✅ Success! Saved to: {output_file}")
            print(f"   Size: {len(response.content):,} bytes")
            return True
        else:
            print(f"   ❌ Failed: {response.status_code}")
            print(f"   {response.text[:200]}")
            return False
            
    except httpx.TimeoutException:
        print("   ❌ Request timed out")
        return False
    except Exception as e:
        print(f"   ❌ Error: {e}")
        return False


def test_voice_cloning(base_url: str, text: str, reference: str, output_file: str) -> bool:
    """Test TTS with voice cloning."""
    print(f"\n🎭 Testing voice cloning: {base_url}/v1/tts")
    print(f"   Text: {text[:50]}...")
    print(f"   Reference: {reference}")
    
    ref_path = Path(reference)
    if not ref_path.exists():
        print(f"   ❌ Reference file not found")
        return False
    
    ref_b64 = base64.b64encode(ref_path.read_bytes()).decode()
    
    try:
        response = httpx.post(
            f"{base_url}/v1/tts",
            json={
                "text": text,
                "reference_audio": ref_b64,
            },
            timeout=180
        )
        
        if response.status_code == 200:
            Path(output_file).write_bytes(response.content)
            print(f"   ✅ Success! Saved to: {output_file}")
            print(f"   Size: {len(response.content):,} bytes")
            return True
        else:
            print(f"   ❌ Failed: {response.status_code}")
            return False
            
    except Exception as e:
        print(f"   ❌ Error: {e}")
        return False


def test_wrapper_tts(base_url: str, text: str, output_file: str) -> bool:
    """Test wrapper's direct TTS endpoint."""
    print(f"\n📝 Testing wrapper TTS: {base_url}/audio/tts")
    
    try:
        response = httpx.post(
            f"{base_url}/audio/tts",
            data={"text": text},
            timeout=120
        )
        
        if response.status_code == 200:
            Path(output_file).write_bytes(response.content)
            print(f"   ✅ Success! Saved to: {output_file}")
            return True
        else:
            print(f"   ❌ Failed: {response.status_code}")
            return False
            
    except Exception as e:
        print(f"   ❌ Error: {e}")
        return False


def main():
    parser = argparse.ArgumentParser(description="Test Fish Speech API")
    parser.add_argument("--fish-speech-url", default="http://localhost:8080")
    parser.add_argument("--wrapper-url", default="http://localhost:8000")
    parser.add_argument("--text", default="Hello! This is a test of Fish Speech text to speech.")
    parser.add_argument("--reference", help="Reference audio for voice cloning")
    parser.add_argument("--output-dir", default=".", help="Output directory for audio files")
    args = parser.parse_args()
    
    output_dir = Path(args.output_dir)
    output_dir.mkdir(exist_ok=True)
    
    results = []
    
    print("=" * 60)
    print("Fish Speech API Test Suite")
    print("=" * 60)
    
    # Test Fish Speech server
    print("\n--- Fish Speech Server ---")
    
    if test_health(args.fish_speech_url, "Fish Speech"):
        results.append(("Fish Speech Health", True))
        
        if test_tts(args.fish_speech_url, args.text, str(output_dir / "test_simple.wav")):
            results.append(("Simple TTS", True))
        else:
            results.append(("Simple TTS", False))
        
        if args.reference:
            if test_voice_cloning(
                args.fish_speech_url, 
                args.text, 
                args.reference,
                str(output_dir / "test_cloned.wav")
            ):
                results.append(("Voice Cloning", True))
            else:
                results.append(("Voice Cloning", False))
    else:
        results.append(("Fish Speech Health", False))
    
    # Test wrapper
    print("\n--- Wrapper API ---")
    
    if test_health(args.wrapper_url, "Wrapper"):
        results.append(("Wrapper Health", True))
        
        if test_wrapper_tts(args.wrapper_url, args.text, str(output_dir / "test_wrapper.wav")):
            results.append(("Wrapper TTS", True))
        else:
            results.append(("Wrapper TTS", False))
    else:
        results.append(("Wrapper Health", False))
    
    # Summary
    print("\n" + "=" * 60)
    print("Results")
    print("=" * 60)
    
    passed = sum(1 for _, ok in results if ok)
    
    for name, ok in results:
        status = "✅ PASS" if ok else "❌ FAIL"
        print(f"  {status}: {name}")
    
    print(f"\nTotal: {passed}/{len(results)} passed")
    
    # Play audio on macOS
    if sys.platform == "darwin" and passed > 0:
        test_file = output_dir / "test_simple.wav"
        if test_file.exists():
            print(f"\n🔊 Playing {test_file}...")
            import os
            os.system(f"afplay {test_file}")
    
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
