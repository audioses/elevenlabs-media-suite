import typing
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry


class APIError(Exception):
    """Generic API error with status code and optional body."""
    def __init__(self, status_code: int, message: str, body: typing.Optional[typing.Any] = None):
        super().__init__(f"APIError {status_code}: {message}")
        self.status_code = status_code
        self.body = body


class ElevenLabsClient:
    """
    Lightweight ElevenLabs API client.
    Usage:
        client = ElevenLabsClient(api_key)
        data = client.request("POST", "/v1/text-to-speech/VOICE_ID", json=payload, stream=True)
    """

    def __init__(self, api_key: str, base_url: str = "https://api.elevenlabs.io/v1", timeout: int = 30):
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.session = requests.Session()
        retries = Retry(total=3, backoff_factor=0.6, status_forcelist=[429, 500, 502, 503, 504])
        adapter = HTTPAdapter(max_retries=retries)
        self.session.mount("https://", adapter)
        self.session.mount("http://", adapter)

    def _headers(self, extra: typing.Optional[dict] = None) -> dict:
        headers = {"xi-api-key": self.api_key, "User-Agent": "elevenlabs-desktop/0.1"}
        if extra:
            headers.update(extra)
        return headers

    def request(self, method: str, path: str, stream: bool = False, **kwargs) -> typing.Any:
        """
        Make a request to the ElevenLabs API.

        - method: HTTP method string
        - path: path relative to base_url. May start with / or without.
        - stream: if True, return the raw requests.Response object for streaming/binary access.
        - kwargs: passed to requests (json=..., data=..., files=..., params=..., headers=..., timeout=...)
        """
        url = self.base_url + ("/" + path.lstrip("/"))
        headers = kwargs.pop("headers", {})
        headers = self._headers(headers)
        timeout = kwargs.pop("timeout", self.timeout)

        resp = self.session.request(method, url, headers=headers, timeout=timeout, stream=stream, **kwargs)

        # If streaming requested, return the Response to let caller handle iter_content
        if stream:
            if resp.status_code >= 400:
                # try to read small body for error
                try:
                    body = resp.json()
                except Exception:
                    body = resp.text
                resp.close()
                raise APIError(resp.status_code, "Request failed", body)
            return resp

        # Non-streaming: check status and parse JSON if present
        if resp.status_code >= 400:
            try:
                body = resp.json()
            except Exception:
                body = resp.text
            raise APIError(resp.status_code, "Request failed", body)

        # Try to parse JSON, otherwise return raw content
        content_type = resp.headers.get("Content-Type", "")
        if "application/json" in content_type:
            return resp.json()
        return resp.content

    def get(self, path: str, **kwargs) -> typing.Any:
        return self.request("GET", path, **kwargs)

    def post(self, path: str, **kwargs) -> typing.Any:
        return self.request("POST", path, **kwargs)

    def post_stream(self, path: str, **kwargs) -> requests.Response:
        """POST and return streaming Response (caller must close/consume)."""
        return self.request("POST", path, stream=True, **kwargs)