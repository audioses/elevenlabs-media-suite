import unittest
from unittest.mock import MagicMock, patch, mock_open
import sys
import os

# Add src to path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from src.api.speech_to_text import transcribe
from elevenlabs.core import ApiError

class TestSpeechToText(unittest.TestCase):

    @patch('src.api.speech_to_text.SDKWrapper.get_instance')
    @patch('os.path.exists')
    @patch('builtins.open', new_callable=mock_open, read_data=b"audio data")
    def test_transcribe_success(self, mock_file, mock_exists, mock_get_instance):
        mock_exists.return_value = True
        
        # Mock SDK
        mock_sdk = MagicMock()
        mock_wrapper = MagicMock()
        mock_wrapper.sdk = mock_sdk
        mock_get_instance.return_value = mock_wrapper
        
        # Mock Response
        mock_transcription = MagicMock()
        mock_transcription.text = "Hello world"
        mock_sdk.speech_to_text.convert.return_value = mock_transcription
        
        # Legacy Client Mock
        mock_client = MagicMock()
        mock_client.api_key = "test_key"
        
        result = transcribe(mock_client, "test.mp3", model_id="scribe_v1")
        
        self.assertEqual(result.text, "Hello world")
        mock_sdk.speech_to_text.convert.assert_called_once()
        
        # Verify call arguments
        call_args = mock_sdk.speech_to_text.convert.call_args
        self.assertEqual(call_args.kwargs['model_id'], "scribe_v1")
        # Ensure file object was passed
        self.assertTrue('file' in call_args.kwargs)
        
    @patch('os.path.exists')
    def test_transcribe_file_not_found(self, mock_exists):
        mock_exists.return_value = False
        with self.assertRaises(FileNotFoundError):
            transcribe(MagicMock(), "missing.mp3")

    @patch('src.api.speech_to_text.SDKWrapper.get_instance')
    @patch('os.path.exists')
    @patch('builtins.open', new_callable=mock_open, read_data=b"audio data")
    def test_transcribe_api_error(self, mock_file, mock_exists, mock_get_instance):
        mock_exists.return_value = True
        mock_sdk = MagicMock()
        mock_wrapper = MagicMock()
        mock_wrapper.sdk = mock_sdk
        mock_get_instance.return_value = mock_wrapper
        
        # Mock ApiError
        mock_sdk.speech_to_text.convert.side_effect = ApiError(body="Error")
        
        with self.assertRaises(ApiError):
            transcribe(MagicMock(), "test.mp3")

    @patch('src.api.speech_to_text.SDKWrapper.get_instance')
    @patch('os.path.exists')
    @patch('builtins.open', new_callable=mock_open, read_data=b"audio data")
    def test_transcribe_runtime_error(self, mock_file, mock_exists, mock_get_instance):
        mock_exists.return_value = True
        mock_sdk = MagicMock()
        mock_wrapper = MagicMock()
        mock_wrapper.sdk = mock_sdk
        mock_get_instance.return_value = mock_wrapper
        
        # Mock Generic Exception
        mock_sdk.speech_to_text.convert.side_effect = Exception("Unknown error")
        
        with self.assertRaises(RuntimeError) as cm:
            transcribe(MagicMock(), "test.mp3")
        self.assertIn("Transcription failed", str(cm.exception))

if __name__ == '__main__':
    unittest.main()
