"""Tests for the SDKWrapper singleton."""

import unittest
from unittest.mock import MagicMock, patch


class TestSDKWrapper(unittest.TestCase):
    def setUp(self) -> None:
        # Ensure each test starts from a clean singleton.
        from api.sdk_client import SDKWrapper

        SDKWrapper._instance = None

    @patch("api.sdk_client.ElevenLabs")
    @patch("api.sdk_client.load_api_key")
    def test_singleton_initialization(self, mock_load_key: MagicMock, mock_client: MagicMock) -> None:
        from api.sdk_client import SDKWrapper

        mock_load_key.return_value = None
        wrapper1 = SDKWrapper.get_instance("test_key_1")
        mock_client.assert_called_with(api_key="test_key_1")
        self.assertIsNotNone(wrapper1)

        wrapper2 = SDKWrapper.get_instance()
        self.assertIs(wrapper1, wrapper2)

        wrapper3 = SDKWrapper.get_instance("test_key_2")
        mock_client.assert_called_with(api_key="test_key_2")
        self.assertIsNot(wrapper1, wrapper3)
        self.assertEqual(wrapper3._api_key, "test_key_2")

    @patch("api.sdk_client.ElevenLabs")
    @patch("api.sdk_client.load_api_key")
    def test_load_from_storage(self, mock_load_key: MagicMock, mock_client: MagicMock) -> None:
        from api.sdk_client import SDKWrapper

        mock_load_key.return_value = "stored_key"
        wrapper = SDKWrapper.get_instance()

        mock_client.assert_called_with(api_key="stored_key")
        self.assertEqual(wrapper._api_key, "stored_key")


if __name__ == "__main__":
    unittest.main()
