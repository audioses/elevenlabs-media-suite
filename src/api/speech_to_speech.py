"""Helpers for ElevenLabs Speech-to-Speech operations."""
import typing
from .sdk_client import SDKWrapper

def convert(client, audio_file_path: str, voice_id: str,
            model_id: typing.Optional[str] = None) -> typing.Tuple[bytes, str]:
    """
    Convert speech-to-speech using the native ElevenLabs SDK.
    
    Args:
        client: Legacy client passed from UI (used to retrieve API key)
        audio_file_path: Path to the input audio file
        voice_id: Target Voice ID
        model_id: Model ID to use (optional)
        
    Returns:
        (audio_bytes, content_type)
    """
    api_key = getattr(client, "api_key", None)
    sdk = SDKWrapper.get_instance(api_key=api_key).sdk
    
    output_format = "mp3_44100_128"
    
    try:
        # Open the file in binary read mode
        with open(audio_file_path, "rb") as audio_file:
            audio_stream = sdk.speech_to_speech.convert(
                voice_id=voice_id,
                audio=audio_file,
                model_id=model_id,
                output_format=output_format
            )
            
            # Consume the generator
            audio_bytes = b"".join(audio_stream)
            
        content_type = "audio/mpeg"
        return audio_bytes, content_type
        
    except Exception as e:
        raise RuntimeError(f"SDK Speech-to-Speech conversion failed: {str(e)}") from e
