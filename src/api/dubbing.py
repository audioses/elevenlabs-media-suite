"""Helpers for ElevenLabs Dubbing API."""

import typing
import os
from .sdk_client import SDKWrapper

def dub_video(client, file_path: str, target_lang: str, source_lang: typing.Optional[str] = None) -> str:
    """
    Start a dubbing project for a video or audio file.

    Args:
        client: Legacy client (for API key)
        file_path: Path to the source file
        target_lang: Target language code (e.g. "en", "es")
        source_lang: Source language code (optional)

    Returns:
        dubbing_id (str)
    """
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"File not found: {file_path}")

    api_key = getattr(client, "api_key", None)
    sdk = SDKWrapper.get_instance(api_key=api_key).sdk

    try:
        with open(file_path, "rb") as f:
            response = sdk.dubbing.dub_a_video_or_an_audio_file(
                file=f,
                target_lang=target_lang,
                source_lang=source_lang
            )
            # Response should have dubbing_id
            return response.dubbing_id
    except Exception as e:
        raise RuntimeError(f"Dubbing failed: {str(e)}") from e

def get_dubbing_status(client, dubbing_id: str) -> str:
    """Get the status of a dubbing project."""
    api_key = getattr(client, "api_key", None)
    sdk = SDKWrapper.get_instance(api_key=api_key).sdk
    
    try:
        metadata = sdk.dubbing.get_dubbing_project_metadata(dubbing_id=dubbing_id)
        return metadata.status
    except Exception as e:
        raise RuntimeError(f"Failed to get dubbing status: {str(e)}") from e

def get_dubbed_file(client, dubbing_id: str, language_code: str) -> typing.Tuple[bytes, str]:
    """Download the dubbed file."""
    api_key = getattr(client, "api_key", None)
    sdk = SDKWrapper.get_instance(api_key=api_key).sdk
    
    try:
        # returns iterator or bytes? usually iterator for files
        response_iter = sdk.dubbing.get_dubbed_file(
            dubbing_id=dubbing_id,
            language_code=language_code
        )
        file_bytes = b"".join(response_iter)
        
        # Content type? Usually video/mp4 or audio/mpeg depending on input.
        # We return generic binary stream type.
        return file_bytes, "application/octet-stream" 
    except Exception as e:
        raise RuntimeError(f"Failed to download dubbed file: {str(e)}") from e
