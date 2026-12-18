import tempfile
import unittest
import wave
from unittest.mock import Mock
from pathlib import Path
from operator_core.core import OperatorError
from operator_core.voice import read_wav, transcribe

class VoiceTests(unittest.TestCase):
    def test_wav_pcm(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/"demo.wav"
            with wave.open(str(path),"wb") as f:
                f.setnchannels(1); f.setsampwidth(2); f.setframerate(16000); f.writeframes(b"\0\0"*16000)
            self.assertEqual(len(read_wav(path)),32000)
    def test_rejects_wrong_sampling_rate(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/"demo.wav"
            with wave.open(str(path),"wb") as f:
                f.setnchannels(1); f.setsampwidth(2); f.setframerate(8000); f.writeframes(b"\0\0"*8000)
            with self.assertRaises(OperatorError): read_wav(path)
    def test_transcription_no_execution(self):
        model=Mock(); model.AcceptWaveform.side_effect=[True,False]; model.Result.return_value='{"text":"list"}'; model.FinalResult.return_value='{"text":"files"}'
        self.assertEqual(transcribe(model,b"\0"*16000),"list files")
    def test_rejects_oversized_pcm(self):
        with self.assertRaises(OperatorError): transcribe(Mock(),b"\0"*(16000*2*16))
    def test_malformed_recognizer_output(self):
        model=Mock(); model.AcceptWaveform.return_value=False; model.FinalResult.return_value="not json"
        with self.assertRaises(OperatorError): transcribe(model,b"\0"*8000)

if __name__=="__main__": unittest.main()
