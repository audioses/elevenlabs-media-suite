import pytest
import io
from unittest.mock import MagicMock, patch
from api import voice_isolation, voice_design, dubbing

# Test data
FAKE_API_KEY = "test_api_key"

@pytest.fixture
def mock_sdk_wrapper():
    with patch("api.voice_isolation.SDKWrapper") as mock_wrapper, \
         patch("api.voice_design.SDKWrapper") as mock_wrapper2, \
         patch("api.dubbing.SDKWrapper") as mock_wrapper3:
         
        # Shared mock instance
        mock_instance = MagicMock()
        mock_sdk = MagicMock()
        mock_instance.sdk = mock_sdk
        
        # Setup get_instance to return the mock instance
        mock_wrapper.get_instance.return_value = mock_instance
        mock_wrapper2.get_instance.return_value = mock_instance
        mock_wrapper3.get_instance.return_value = mock_instance
        
        yield mock_sdk

@pytest.fixture
def mock_client():
    client = MagicMock()
    client.api_key = FAKE_API_KEY
    return client

def test_isolate_voice(mock_client, mock_sdk_wrapper):
    # Setup — SDK 2.x renamed audio_isolation.audio_isolation -> convert.
    mock_audio_stream = iter([b"chunk1", b"chunk2"])
    mock_sdk_wrapper.audio_isolation.convert.return_value = mock_audio_stream

    with patch("builtins.open", new_callable=MagicMock) as mock_open:
        mock_open.return_value.__enter__.return_value = io.BytesIO(b"data")
        with patch("os.path.exists", return_value=True):
            # Execute
            audio_bytes, content_type = voice_isolation.isolate_voice(mock_client, "dummy.mp3")

            # Verify
            assert audio_bytes == b"chunk1chunk2"
            assert content_type == "audio/mpeg"
            mock_sdk_wrapper.audio_isolation.convert.assert_called_once()

def test_design_voice(mock_client, mock_sdk_wrapper):
    # Setup - SDK 2.x text_to_voice.design returns a
    # VoiceDesignPreviewResponse with previews[i].audio_base_64 (base64).
    import base64
    from types import SimpleNamespace

    b64 = base64.b64encode(b"voicedata").decode()
    preview = SimpleNamespace(audio_base_64=b64, media_type="audio/mpeg")
    response = SimpleNamespace(previews=[preview], text="Hello")
    mock_sdk_wrapper.text_to_voice.design.return_value = response

    # Execute
    audio_bytes, content_type = voice_design.design_voice(
        mock_client,
        voice_description="A deep voice",
        text="Hello",
    )

    # Verify
    assert audio_bytes == b"voicedata"
    assert content_type == "audio/mpeg"
    mock_sdk_wrapper.text_to_voice.design.assert_called_with(
        voice_description="A deep voice",
        text="Hello",
    )

def test_dub_video(mock_client, mock_sdk_wrapper):
    # Setup
    mock_response = MagicMock()
    mock_response.dubbing_id = "dub_123"
    mock_sdk_wrapper.dubbing.dub_a_video_or_an_audio_file.return_value = mock_response
    
    with patch("builtins.open", new_callable=MagicMock) as mock_open:
        mock_open.return_value.__enter__.return_value = io.BytesIO(b"data")
        with patch("os.path.exists", return_value=True):
            # Execute
            dub_id = dubbing.dub_video(mock_client, "video.mp4", "es", "en")
            
            # Verify
            assert dub_id == "dub_123"
            mock_sdk_wrapper.dubbing.dub_a_video_or_an_audio_file.assert_called_once()

def test_get_dubbing_status(mock_client, mock_sdk_wrapper):
    # Setup — SDK 2.x renamed get_dubbing_project_metadata -> get.
    mock_metadata = MagicMock()
    mock_metadata.status = "dubbed"
    mock_sdk_wrapper.dubbing.get.return_value = mock_metadata

    # Execute
    status = dubbing.get_dubbing_status(mock_client, "dub_123")

    # Verify
    assert status == "dubbed"
    mock_sdk_wrapper.dubbing.get.assert_called_with(dubbing_id="dub_123")

def test_get_dubbed_file(mock_client, mock_sdk_wrapper):
    # Setup — SDK 2.x moved get_dubbed_file -> dubbing.audio.get.
    mock_file_iter = iter([b"file", b"content"])
    mock_sdk_wrapper.dubbing.audio.get.return_value = mock_file_iter

    # Execute
    file_bytes, content_type = dubbing.get_dubbed_file(mock_client, "dub_123", "es")

    # Verify
    assert file_bytes == b"filecontent"
    mock_sdk_wrapper.dubbing.audio.get.assert_called_with("dub_123", "es")
