import unittest
from unittest.mock import MagicMock, patch
import sys
import os

# Add src to path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

class TestMusicAPI(unittest.TestCase):
    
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

    def test_generate_music_with_prompt(self):
        from src.api import music
        
        # Mock sdk.music.compose to return an iterator
        self.mock_sdk.music.compose.return_value = iter([b"chunk1", b"chunk2"])
        
        audio = music.generate_music(
            prompt="test prompt", 
            duration_seconds=10.0,
            api_key="test_key"
        )
        
        # Verify SDK usage
        self.mock_get_instance.assert_called_with(api_key="test_key")
        self.mock_sdk.music.compose.assert_called_once()
        kwargs = self.mock_sdk.music.compose.call_args.kwargs
        self.assertEqual(kwargs['prompt'], "test prompt")
        self.assertEqual(kwargs['music_length_ms'], 10000)
        self.assertIsNone(kwargs.get('composition_plan'))
        
        # Verify result
        self.assertEqual(audio, b"chunk1chunk2")

    def test_generate_music_with_plan(self):
        from src.api import music
        
        # Mock sdk.music.compose
        self.mock_sdk.music.compose.return_value = iter([b"plan_audio"])

        # A UI-built plan: loose section missing negative_local_styles and
        # with no lines. The wrapper must normalize it so SongSection
        # validates (this was the broken compose/plan path).
        plan = {
            "positive_global_styles": ["jazz"],
            "sections": [
                {"section_name": "intro", "positive_local_styles": ["soft"], "duration_ms": 5000}
            ],
        }
        audio = music.generate_music(
            composition_plan=plan,
            api_key="test_key"
        )

        # Verify SDK usage
        self.mock_sdk.music.compose.assert_called_once()
        kwargs = self.mock_sdk.music.compose.call_args.kwargs
        sent = kwargs['composition_plan']
        sent_dict = sent.model_dump() if hasattr(sent, "model_dump") else sent
        self.assertEqual(sent_dict["positive_global_styles"], ["jazz"])
        section = sent_dict["sections"][0]
        self.assertEqual(section["section_name"], "intro")
        self.assertEqual(section["negative_local_styles"], [])  # filled by normalizer
        self.assertEqual(section["lines"], [])  # filled by normalizer
        self.assertIsNone(kwargs.get('prompt'))

        self.assertEqual(audio, b"plan_audio")

    def test_create_composition_plan(self):
        from src.api import music
        
        # Mock sdk.music.composition_plan.create
        expected_plan = {"style": "jazz"}
        self.mock_sdk.music.composition_plan.create.return_value = expected_plan
        
        result = music.create_composition_plan(
            prompt="jazz music",
            duration_seconds=5.0,
            api_key="test_key"
        )
        
        # Verify SDK usage
        self.mock_get_instance.assert_called_with(api_key="test_key")
        self.mock_sdk.music.composition_plan.create.assert_called_once()
        kwargs = self.mock_sdk.music.composition_plan.create.call_args.kwargs
        self.assertEqual(kwargs['prompt'], "jazz music")
        self.assertEqual(kwargs['music_length_ms'], 5000)
        
        self.assertEqual(result, expected_plan)

if __name__ == '__main__':
    unittest.main()
