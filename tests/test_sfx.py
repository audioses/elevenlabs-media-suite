import unittest
from unittest.mock import MagicMock, patch
import sys
import os

# Add src to path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

class TestSfxAPI(unittest.TestCase):
    
    def setUp(self):
        # Create a mock SDKWrapper and SDK
        self.mock_sdk = MagicMock()
        self.mock_wrapper = MagicMock()
        self.mock_wrapper.sdk = self.mock_sdk
        
        # Patch SDKWrapper.get_instance
        self.patcher = patch('src.api.sdk_client.SDKWrapper.get_instance')
        self.mock_get_instance = self.patcher.start()
        self.mock_get_instance.return_value = self.mock_wrapper

    def tearDown(self):
        self.patcher.stop()

    def test_generate_sfx(self):
        from src.api import sfx
        
        # Mock sdk.text_to_sound_effects.convert to return an iterator
        self.mock_sdk.text_to_sound_effects.convert.return_value = iter([b"chunk1", b"chunk2"])
        
        audio, content_type = sfx.generate_sfx(
            text="test sfx", 
            duration_seconds=5.0,
            prompt_influence=0.5,
            api_key="test_key"
        )
        
        # Verify SDK usage
        self.mock_get_instance.assert_called_with(api_key="test_key")
        self.mock_sdk.text_to_sound_effects.convert.assert_called_once()
        kwargs = self.mock_sdk.text_to_sound_effects.convert.call_args.kwargs
        self.assertEqual(kwargs['text'], "test sfx")
        self.assertEqual(kwargs['model_id'], "eleven_text_to_sound_v2")
        self.assertEqual(kwargs['duration_seconds'], 5.0)
        self.assertEqual(kwargs['prompt_influence'], 0.5)
        
        # Verify result
        self.assertEqual(audio, b"chunk1chunk2")
        self.assertEqual(content_type, "audio/mpeg")

    def test_generate_sfx_minimal_args(self):
        from src.api import sfx
        
        self.mock_sdk.text_to_sound_effects.convert.return_value = iter([b"sfx"])
        
        audio, content_type = sfx.generate_sfx(
            text="minimal sfx",
            api_key="test_key"
        )
        
        # Verify SDK usage
        self.mock_sdk.text_to_sound_effects.convert.assert_called_once()
        kwargs = self.mock_sdk.text_to_sound_effects.convert.call_args.kwargs
        self.assertEqual(kwargs['text'], "minimal sfx")
        self.assertEqual(kwargs['model_id'], "eleven_text_to_sound_v2")
        self.assertNotIn('duration_seconds', kwargs)
        self.assertNotIn('prompt_influence', kwargs)
        
        self.assertEqual(audio, b"sfx")

if __name__ == '__main__':
    unittest.main()
