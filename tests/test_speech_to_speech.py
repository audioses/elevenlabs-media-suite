import unittest
from unittest.mock import MagicMock, patch, mock_open
import sys
import os

# Add src to path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from src.api import speech_to_speech

class TestSpeechToSpeechAPI(unittest.TestCase):
    
    @patch('src.api.sdk_client.SDKWrapper.get_instance')
    @patch('builtins.open', new_callable=mock_open, read_data=b"audio_data")
    def test_convert_success(self, mock_file, mock_get_instance):
        # Setup mocks
        mock_sdk = MagicMock()
        mock_wrapper = MagicMock()
        mock_wrapper.sdk = mock_sdk
        mock_get_instance.return_value = mock_wrapper
        
        # Mock SDK response (generator)
        mock_sdk.speech_to_speech.convert.return_value = iter([b"chunk1", b"chunk2"])
        
        # Mock legacy client
        mock_client = MagicMock()
        mock_client.api_key = "test_key"
        
        # Execute
        audio, content_type = speech_to_speech.convert(
            mock_client, 
            audio_file_path="test.mp3", 
            voice_id="voice123"
        )
        
        # Verify
        mock_get_instance.assert_called_with(api_key="test_key")
        mock_file.assert_called_with("test.mp3", "rb")
        
        mock_sdk.speech_to_speech.convert.assert_called_once()
        kwargs = mock_sdk.speech_to_speech.convert.call_args.kwargs
        self.assertEqual(kwargs['voice_id'], "voice123")
        self.assertEqual(kwargs['model_id'], None)
        self.assertEqual(kwargs['output_format'], "mp3_44100_128")
        # Ensure 'audio' arg is the file object returned by open()
        self.assertEqual(kwargs['audio'], mock_file.return_value)
        
        self.assertEqual(audio, b"chunk1chunk2")
        self.assertEqual(content_type, "audio/mpeg")

    @patch('src.api.sdk_client.SDKWrapper.get_instance')
    @patch('builtins.open', new_callable=mock_open, read_data=b"audio_data")
    def test_convert_with_model_id(self, mock_file, mock_get_instance):
        mock_sdk = MagicMock()
        mock_wrapper = MagicMock()
        mock_wrapper.sdk = mock_sdk
        mock_get_instance.return_value = mock_wrapper
        mock_sdk.speech_to_speech.convert.return_value = iter([b"data"])
        
        mock_client = MagicMock()
        
        speech_to_speech.convert(
            mock_client, 
            audio_file_path="test.mp3", 
            voice_id="voice123",
            model_id="eleven_english_v2"
        )
        
        kwargs = mock_sdk.speech_to_speech.convert.call_args.kwargs
        self.assertEqual(kwargs['model_id'], "eleven_english_v2")

    @patch('src.api.sdk_client.SDKWrapper.get_instance')
    @patch('builtins.open', new_callable=mock_open, read_data=b"audio_data")
    def test_convert_voice_settings_serialized_to_json_string(self, mock_file, mock_get_instance):
        # The SDK's multipart endpoint requires voice_settings as a JSON string,
        # not a VoiceSettings object/dict (regression: "Expected primitive type, got dict").
        mock_sdk = MagicMock()
        mock_wrapper = MagicMock()
        mock_wrapper.sdk = mock_sdk
        mock_get_instance.return_value = mock_wrapper
        mock_sdk.speech_to_speech.convert.return_value = iter([b"data"])

        speech_to_speech.convert(
            MagicMock(),
            audio_file_path="test.mp3",
            voice_id="voice123",
            voice_settings={"stability": 0.0, "similarity_boost": 1.0, "style": 0.1},
        )

        kwargs = mock_sdk.speech_to_speech.convert.call_args.kwargs
        self.assertIsInstance(kwargs['voice_settings'], str)
        import json
        self.assertEqual(
            json.loads(kwargs['voice_settings']),
            {"stability": 0.0, "similarity_boost": 1.0, "style": 0.1},
        )

    @patch('src.api.sdk_client.SDKWrapper.get_instance')
    @patch('builtins.open', new_callable=mock_open)
    def test_convert_error(self, mock_file, mock_get_instance):
        mock_sdk = MagicMock()
        mock_wrapper = MagicMock()
        mock_wrapper.sdk = mock_sdk
        mock_get_instance.return_value = mock_wrapper
        
        # Mock error
        mock_sdk.speech_to_speech.convert.side_effect = Exception("SDK Error")
        
        mock_client = MagicMock()
        
        with self.assertRaises(RuntimeError) as cm:
            speech_to_speech.convert(mock_client, "test.mp3", "voice123")
            
        self.assertIn("SDK Speech-to-Speech conversion failed", str(cm.exception))

if __name__ == '__main__':
    unittest.main()
