"""Offline, user-initiated voice transcription. Never executes a command."""
from __future__ import annotations
import array
import json
import math
import sys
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

def microphone(seconds, device=None, on_ready=None, stop=None):
    if not 1<=seconds<=15:
        raise OperatorError("Recording must be 1–15 seconds.")
    try:
        import sounddevice
        if stop is not None and stop.is_set():
            raise OperatorError("Recording stopped.")
        with sounddevice.RawInputStream(samplerate=RATE, channels=1, dtype="int16", device=device) as stream:
            print(f"Speak now for {seconds} seconds.", file=sys.stderr, flush=True)
            if on_ready:
                on_ready()
            chunks = []
            count = seconds*10 if stop is not None else 1
            for _ in range(count):
                if stop is not None and stop.is_set():
                    raise OperatorError("Recording stopped.")
                data, overflow = stream.read(seconds*RATE//count)
                if overflow:
                    raise OperatorError("Microphone input overflowed.")
                chunks.append(bytes(data))
            return b"".join(chunks)
    except ImportError as exc:
        raise OperatorError("Install voice dependencies using install-windows.ps1 -Voice.") from exc
    except OperatorError:
        raise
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

def audio_stats(pcm: bytes):
    if not pcm or len(pcm)%2 or len(pcm)>RATE*2*15:
        raise OperatorError("Invalid PCM length.")
    samples=array.array("h")
    samples.frombytes(bytes(pcm))
    if sys.byteorder!="little":
        samples.byteswap()
    return {"peak":max(map(abs,samples)),
            "rms":round(math.sqrt(sum(v*v for v in samples)/len(samples)),2),
            "recorded_seconds":round(len(samples)/RATE,3)}

def voice_preview(model_path, wav_path=None, seconds=5, device=None, commands=False, on_ready=None, stop=None):
    path=Path(model_path).expanduser().resolve()
    if not path.is_dir():
        raise OperatorError("Provide a downloaded, extracted Vosk model directory.")
    try:
        from vosk import Model, KaldiRecognizer, SetLogLevel
        SetLogLevel(-1)
        model=Model(str(path))
        if commands:
            from .tasks import GRAMMAR
            recognizer=KaldiRecognizer(model, RATE, json.dumps(GRAMMAR))
        else:
            recognizer=KaldiRecognizer(model, RATE)
    except ImportError as exc:
        raise OperatorError("Install the optional voice dependencies first.") from exc
    except Exception as exc:
        raise OperatorError("Cannot load the Vosk model.") from exc
    if wav_path and device is not None:
        raise OperatorError("--device applies only to microphone recording.")
    pcm=read_wav(wav_path) if wav_path else microphone(seconds,device,on_ready,stop)
    stats=audio_stats(pcm)
    text=transcribe(recognizer, pcm) if stats["peak"] else ""
    if not text or "[unk]" in text:
        return {"status":"preview","transcript":text,"plan":None,"audio":stats,
                "reason":"no_speech" if not text else "unknown_words","side_effects":False}
    try:
        plan=parse_command(text)
    except OperatorError:
        from .tasks import plan_task
        try:
            plan={"calculator":plan_task(text)}
        except OperatorError:
            plan=None
    return {"status":"preview","transcript":text,"plan":plan,"audio":stats,"side_effects":False}
