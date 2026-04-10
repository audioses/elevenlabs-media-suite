import types
import io
import pytest

from api.client import ElevenLabsClient, APIError
from api import tts

class DummyResponse:
    def __init__(self, status_code=200, content=b"", headers=None, json_data=None):
        self.status_code = status_code
        self._content = content
        self.headers = headers or {}
        self._json = json_data
        self.closed = False

    @property
    def content(self):
        return self._content

    def json(self):
        if self._json is None:
            raise ValueError("No JSON")
        return self._json

    @property
    def text(self):
        try:
            return self._content.decode("utf-8")
        except Exception:
            return str(self._content)

    def close(self):
        self.closed = True


class DummySession:
    def __init__(self, responder):
        """
        responder: Callable(method, url, headers, timeout, stream, **kwargs) -> DummyResponse
        """
        self.responder = responder

    def request(self, method, url, headers=None, timeout=None, stream=False, **kwargs):
        return self.responder(method, url, headers=headers, timeout=timeout, stream=stream, **kwargs)


def test_get_json_success():
    def responder(method, url, **kwargs):
        return DummyResponse(status_code=200, content=b'{"ok": true}', headers={"Content-Type": "application/json"}, json_data={"ok": True})

    c = ElevenLabsClient("key-test", base_url="https://api.test")
    c.session = DummySession(responder)

    result = c.get("/ping")
    assert result == {"ok": True}


def test_non_json_returns_bytes():
    def responder(method, url, **kwargs):
        return DummyResponse(status_code=200, content=b"binary-data", headers={"Content-Type": "application/octet-stream"})

    c = ElevenLabsClient("k", base_url="https://api.test")
    c.session = DummySession(responder)

    result = c.get("/file")
    assert isinstance(result, (bytes, bytearray))
    assert result == b"binary-data"


def test_error_raises_apierror_non_stream():
    def responder(method, url, **kwargs):
        return DummyResponse(status_code=500, content=b"server error")

    c = ElevenLabsClient("k", base_url="https://api.test")
    c.session = DummySession(responder)

    with pytest.raises(APIError) as excinfo:
        c.get("/bad")
    assert excinfo.value.status_code == 500


def test_stream_returns_response_and_raises_on_error_streaming():
    # Good streaming response
    def responder_ok(method, url, **kwargs):
        return DummyResponse(status_code=200, content=b"stream-bytes", headers={"Content-Type": "application/octet-stream"})

    c_ok = ElevenLabsClient("k", base_url="https://api.test")
    c_ok.session = DummySession(responder_ok)
    resp = c_ok.post_stream("/stream")
    assert hasattr(resp, "content")
    assert resp.content == b"stream-bytes"

    # Error streaming response should raise APIError
    def responder_err(method, url, **kwargs):
        return DummyResponse(status_code=404, content=b"not found")

    c_err = ElevenLabsClient("k", base_url="https://api.test")
    c_err.session = DummySession(responder_err)
    with pytest.raises(APIError):
        c_err.post_stream("/stream")

def test_synthesize_text_wrapper():
    # Test that synthesize_text handles the client correctly
    class MockSDK:
        class TextToSpeech:
            def convert(self, voice_id, text, model_id=None, voice_settings=None, output_format=None):
                yield b"chunk1"
                yield b"chunk2"
        
        def __init__(self):
            self.text_to_speech = self.TextToSpeech()

    # Mock the SDKWrapper.get_instance to return our mock
    from api.sdk_client import SDKWrapper
    original_get_instance = SDKWrapper.get_instance
    
    try:
        mock_sdk = MockSDK()
        class MockWrapper:
            @property
            def sdk(self):
                return mock_sdk
        
        SDKWrapper.get_instance = lambda api_key=None: MockWrapper()
        
        client = ElevenLabsClient("test-key")
        audio, content_type = tts.synthesize_text(client, "test text")
        
        assert audio == b"chunk1chunk2"
        assert content_type == "audio/mpeg"
        
    finally:
        SDKWrapper.get_instance = original_get_instance
