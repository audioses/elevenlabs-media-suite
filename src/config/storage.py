import keyring
import typing
import os
import tempfile

SERVICE_NAME = "elevenlabs-desktop"
API_KEY_NAME = "xi-api-key"

def save_api_key(api_key: str) -> None:
    """Save API key to the OS keyring."""
    keyring.set_password(SERVICE_NAME, API_KEY_NAME, api_key)

def load_api_key() -> typing.Optional[str]:
    """Load API key from the OS keyring, or return None if not set."""
    return keyring.get_password(SERVICE_NAME, API_KEY_NAME)

def clear_api_key() -> None:
    """Remove the stored API key from the OS keyring."""
    try:
        keyring.delete_password(SERVICE_NAME, API_KEY_NAME)
    except Exception:
        # Ignore errors if the password does not exist
        pass

# Asset storage helpers
def _project_root() -> str:
    """Return the repository/project root path (two levels up from this file)."""
    return os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))

def ensure_asset_dir(category: str) -> str:
    """
    Ensure an asset directory exists under the project root and return its path.

    Supported categories (recommended): "sounds", "voices", "music".
    If category is not one of the recommended names, it will be created as given.
    """
    root = _project_root()
    mapping = {
        "sounds": "sounds",
        "voices": "voices",
        "music": "music",
    }
    dir_name = mapping.get(category, category)
    path = os.path.join(root, dir_name)
    os.makedirs(path, exist_ok=True)
    return path

def create_asset_file(category: str, suffix: str = "", prefix: str = "elevenlabs_") -> str:
    """
    Create a new (unique) file in the specified asset category directory and return its path.

    The file is created empty on disk (safe for Windows) and returned so callers can open it for writing.
    """
    d = ensure_asset_dir(category)
    # Use NamedTemporaryFile to create a unique file in the target directory, then close it and return its name.
    tf = tempfile.NamedTemporaryFile(delete=False, dir=d, suffix=suffix, prefix=prefix)
    path = tf.name
    try:
        tf.close()
    except Exception:
        pass
    return path