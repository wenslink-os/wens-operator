"""Offline, user-initiated voice transcription. Never executes a command."""
from __future__ import annotations
import json
import wave
from pathlib import Path
from .core import OperatorError, parse_command

RATE = 16000

def read_wav(path):
    try:
        with wave.open(str(path), "rb") as source:
            if source.getnchannels()!=1 or source.getsampwidth()!=2 or source.getframerate()!=RATE:
                raise OperatorError("Use 16 kHz, mono, 16-bit PCM WAV.")
            duration = source.getnframes()/RATE
            if not 0<duration<=15:
                raise OperatorError("WAV duration must be 0–15 seconds.")
            return source.readframes(source.getnframes())
    except (OSError, wave.Error) as exc:
        raise OperatorError("Unable to read WAV file.") from exc

def microphone(seconds):
    if not 1<=seconds<=15:
        raise OperatorError("Recording must be 1–15 seconds.")
    try:
        import sounddevice
        with sounddevice.RawInputStream(samplerate=RATE, channels=1, dtype="int16") as stream:
            data, overflow = stream.read(seconds*RATE)
            if overflow:
                raise OperatorError("Microphone input overflowed.")
            return bytes(data)
    except ImportError as exc:
        raise OperatorError("Install voice dependencies using install-windows.ps1 -Voice.") from exc
    except Exception as exc:
        raise OperatorError(f"Microphone unavailable: {type(exc).__name__}") from exc

def transcribe(recognizer, pcm: bytes) -> str:
    if not pcm or len(pcm)>RATE*2*15 or len(pcm)%2:
        raise OperatorError("Invalid PCM length.")
    parts=[]
    try:
        for i in range(0,len(pcm),8000):
            if recognizer.AcceptWaveform(pcm[i:i+8000]):
                parts.append(json.loads(recognizer.Result()).get("text",""))
        parts.append(json.loads(recognizer.FinalResult()).get("text",""))
        return " ".join(p.strip() for p in parts if isinstance(p,str) and p.strip())
    except (ValueError, TypeError, RuntimeError, AttributeError) as exc:
        raise OperatorError("Local speech recognition failed.") from exc

def voice_preview(model_path, wav_path=None, seconds=5):
    path=Path(model_path).expanduser().resolve()
    if not path.is_dir():
        raise OperatorError("Provide a downloaded, extracted Vosk model directory.")
    try:
        from vosk import Model, KaldiRecognizer, SetLogLevel
        SetLogLevel(-1)
        recognizer=KaldiRecognizer(Model(str(path)), RATE)
    except ImportError as exc:
        raise OperatorError("Install the optional voice dependencies first.") from exc
    except Exception as exc:
        raise OperatorError("Cannot load the Vosk model.") from exc
    pcm=read_wav(wav_path) if wav_path else microphone(seconds)
    text=transcribe(recognizer, pcm)
    try:
        plan=parse_command(text)
    except OperatorError:
        plan=None
    return {"status":"preview","transcript":text,"plan":plan,"side_effects":False}
