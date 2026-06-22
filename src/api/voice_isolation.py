"""Helpers for ElevenLabs Voice Isolation API."""

import typing
import os
from .sdk_client import SDKWrapper

def isolate_voice(client, audio_file_path: str) -> typing.Tuple[bytes, str]:
    """
    Isolate voice from an audio file using the native ElevenLabs SDK.

    Args:
        client: Legacy client passed from UI (used to retrieve API key)
        audio_file_path: Path to the input audio file

    Returns:
        (audio_bytes, content_type)
    """
    if not os.path.exists(audio_file_path):
        raise FileNotFoundError(f"Audio file not found: {audio_file_path}")

    # Initialize SDK client
    api_key = getattr(client, "api_key", None)
    sdk = SDKWrapper.get_instance(api_key=api_key).sdk

    try:
        # Open the file in binary mode
        with open(audio_file_path, "rb") as audio_file:
            # Perform voice isolation. SDK 2.x renamed the method
            # audio_isolation -> convert.
            convert = getattr(sdk.audio_isolation, "convert", None)
            if convert is None:
                convert = sdk.audio_isolation.audio_isolation
            audio_stream = convert(audio=audio_file)
            
            # Consume the generator to get full bytes
            audio_bytes = b"".join(audio_stream)
            
            # Return proper content type (usually mp3 or matches input?)
            content_type = "audio/mpeg" 
            
            return audio_bytes, content_type

    except Exception as e:
        raise RuntimeError(f"Voice isolation failed: {str(e)}") from e
