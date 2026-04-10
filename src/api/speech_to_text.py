import typing
import os
from .sdk_client import SDKWrapper
from elevenlabs.core import ApiError

def transcribe(client, audio_file_path: str, model_id: typing.Optional[str] = None, 
               language_code: typing.Optional[str] = None, 
               tag_audio_events: bool = False) -> typing.Any:
    """
    Transcribe an audio file using ElevenLabs Speech-to-Text API.
    
    Args:
        client: Legacy client (used for API key retrieval).
        audio_file_path: Path to the audio file.
        model_id: Model ID (e.g., "scribe_v1").
        language_code: Language code (ISO 639-1).
        tag_audio_events: Whether to tag audio events.
        
    Returns:
        Transcription object with .text property.
    """
    if not os.path.exists(audio_file_path):
        raise FileNotFoundError(f"Audio file not found: {audio_file_path}")

    api_key = getattr(client, "api_key", None)
    sdk = SDKWrapper.get_instance(api_key=api_key).sdk
    
    try:
        with open(audio_file_path, "rb") as audio_file:
            transcription = sdk.speech_to_text.convert(
                file=audio_file,
                model_id=model_id,
                language_code=language_code,
                tag_audio_events=tag_audio_events
            )
        return transcription
    except ApiError:
        raise
    except Exception as e:
        raise RuntimeError(f"Transcription failed: {str(e)}") from e
