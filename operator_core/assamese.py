"""Optional CPU-based multilingual Whisper recognition, using local models only."""
from pathlib import Path
from .core import OperatorError, parse_command
from .voice import read_wav, microphone, audio_stats
from .tasks import plan_task

NUMBERS={"শূন্য":"0","এক":"1","দুই":"2","তিনি":"3","চাৰি":"4","পাঁচ":"5",
         "ছয়":"6","ছয়":"6","সাত":"7","আঠ":"8","ন":"9","নয়":"9","নয়":"9"}


def normalize(text):
    text=" ".join(text.strip().rstrip("।.!?").split())
    return " ".join(NUMBERS.get(word,word) for word in text.split())


def assamese_preview(model_path, wav_path=None, seconds=5, device=None, on_ready=None, stop=None):
    path=Path(model_path).expanduser().resolve()
    if not all((path/name).is_file() for name in ("model.bin","config.json","tokenizer.json")):
        raise OperatorError("Select an extracted multilingual CTranslate2 Whisper model with tokenizer.json.")
    if wav_path and device is not None:
        raise OperatorError("--device applies only to microphone recording.")
    try:
        import numpy as np
        from faster_whisper import WhisperModel
        model=WhisperModel(str(path),device="cpu",compute_type="int8",local_files_only=True)
        pcm=read_wav(wav_path) if wav_path else microphone(seconds,device,on_ready,stop)
        stats=audio_stats(pcm)
        if stop is not None and stop.is_set():
            raise OperatorError("Recording stopped.")
        text=""
        if stats["peak"]:
            segments,_=model.transcribe(np.frombuffer(pcm,dtype="<i2").astype(np.float32)/32768,
                                        language="as",task="transcribe",beam_size=3,
                                        condition_on_previous_text=False)
            parts=[]
            for segment in segments:
                if stop is not None and stop.is_set():
                    raise OperatorError("Recording stopped.")
                parts.append(segment.text)
            text=" ".join(parts).strip()
    except OperatorError:
        raise
    except ImportError as exc:
        raise OperatorError("Install requirements-assamese.txt in the source environment.") from exc
    except Exception as exc:
        raise OperatorError(f"Local Assamese recognition failed ({type(exc).__name__}).") from exc
    command=normalize(text)
    plan=None
    if command:
        try:
            plan=parse_command(command)
        except OperatorError:
            try:
                plan={"calculator":plan_task(command)}
            except OperatorError:
                pass
    return {"status":"preview","transcript":text,"command":command,"plan":plan,
            "audio":stats,"language":"as","side_effects":False}
