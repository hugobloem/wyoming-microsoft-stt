"""Tests for collecting the segments of a continuous recognition.

These run offline: the Azure recognizer is replaced by a fake whose events
the tests fire by hand.
"""

from types import SimpleNamespace

import azure.cognitiveservices.speech as speechsdk
import pytest

from wyoming_microsoft_stt import SpeechConfig
from wyoming_microsoft_stt import microsoft_stt as module
from wyoming_microsoft_stt.microsoft_stt import MicrosoftSTT


class FakeSignal:
    """Stands in for an EventSignal of the Speech SDK."""

    def __init__(self) -> None:
        """Initialize."""
        self.callbacks = []

    def connect(self, callback) -> None:
        """Remember a callback."""
        self.callbacks.append(callback)

    def fire(self, event) -> None:
        """Call every connected callback."""
        for callback in self.callbacks:
            callback(event)


class FakeRecognizer:
    """Stands in for speechsdk.SpeechRecognizer, without network access."""

    def __init__(self, *args, **kwargs) -> None:
        """Initialize."""
        self.recognizing = FakeSignal()
        self.recognized = FakeSignal()
        self.session_started = FakeSignal()
        self.session_stopped = FakeSignal()
        self.canceled = FakeSignal()

    def start_continuous_recognition_async(self) -> None:
        """Start nothing."""

    def stop_continuous_recognition_async(self):
        """Return a finished future."""
        return SimpleNamespace(get=lambda: None)


def _segment(text: str, reason=speechsdk.ResultReason.RecognizedSpeech):
    return SimpleNamespace(result=SimpleNamespace(reason=reason, text=text))


@pytest.fixture
def stt(monkeypatch) -> MicrosoftSTT:
    """Return a MicrosoftSTT whose recognizer is a FakeRecognizer."""
    monkeypatch.setattr(module.speechsdk, "SpeechRecognizer", FakeRecognizer)
    return MicrosoftSTT(
        SpeechConfig(subscription_key="offline-test", service_region="westeurope")
    )


def _transcribe(stt: MicrosoftSTT, segments) -> str:
    stt.start_transcribe(language="de-DE")
    for segment in segments:
        stt._speech_recognizer.recognized.fire(segment)
    stt._speech_recognizer.session_stopped.fire(None)
    return stt.transcribe()


def test_all_segments_are_returned(stt):
    """Speech split at a pause comes back whole, not only the last segment."""
    text = _transcribe(stt, [_segment("Was steht heute?"), _segment("Im Kalender.")])
    assert text == "Was steht heute? Im Kalender."


def test_segments_without_speech_are_skipped(stt):
    """NoMatch results and empty texts add nothing."""
    text = _transcribe(
        stt,
        [
            _segment("", speechsdk.ResultReason.NoMatch),
            _segment("Turn on the lights."),
            _segment(""),
        ],
    )
    assert text == "Turn on the lights."


def test_no_text_from_the_previous_transcription(stt):
    """A transcription with nothing recognized does not repeat the last one."""
    assert _transcribe(stt, [_segment("Hello world.")]) == "Hello world."
    assert _transcribe(stt, []) == ""
