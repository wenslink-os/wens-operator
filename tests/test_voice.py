import struct
import tempfile
import sys
import unittest
import wave
from unittest.mock import MagicMock, Mock, patch
from pathlib import Path
from operator_core.core import OperatorError
from operator_core.voice import audio_stats, microphone, read_wav, transcribe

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

    def test_audio_statistics(self):
        raw=struct.pack("<hhhh",-32768,0,1000,-1000)
        self.assertEqual(audio_stats(raw)["peak"],32768)
        self.assertGreater(audio_stats(raw)["rms"],16000)

    def test_silence_statistics(self):
        self.assertEqual(audio_stats(b"\0\0"*16000),{"peak":0,"rms":0.0,"recorded_seconds":1.0})

    def test_microphone_buffer_conversion_and_device_selection(self):
        mod=MagicMock()
        stream=mod.RawInputStream.return_value.__enter__.return_value
        stream.read.return_value=(memoryview(b"\0\0"*16000),False)
        with patch.dict(sys.modules,{"sounddevice":mod}):
            self.assertEqual(len(microphone(1,2)),32000)
        mod.RawInputStream.assert_called_once_with(samplerate=16000,channels=1,dtype="int16",device=2)

if __name__=="__main__": unittest.main()
