# ElevenLabs Desktop Client - Implementation Plan

## File
Document saved as [`plan.md`](plan.md:1)

## Purpose
This document records the research, design decisions, and step-by-step implementation plan to build a wxPython desktop app that interacts with the ElevenLabs API. It is intended to be the single source of truth for the initial implementation and onboarding.

## Confirmed choices
- GUI framework: wxPython 
- Secure key storage: system keyring via Python `keyring` library
- Packaging: cross-platform guidance (MSI DMG AppImage). Initial priority: Windows (MSI + portable zip)
- HTTP client: requests (synchronous) with background workers to keep the UI responsive
- Project language: Python

## Extracted ElevenLabs features (summary)
- Text to Speech (TTS) endpoints
- Speech to Text (STT) endpoints
- Dubbing (audio and video)
- Voices management and Voice Design
- Forced Alignment
- Audio Native features
- Text to Sound Effects
- Voice Changer, Sound Effects, Audio Isolation
- Pronunciation Dictionaries
- Studio / Projects / Podcasts endpoints
- Knowledge Base and ConvAI tools
- Batch Calling and Webhooks
- Streaming and signed URLs for conversations

(Documentation sources: ElevenLabs docs repository; initial fetch via context7.)

## High level UI
Main window layout:
- Top toolbar: Settings button, API key status indicator, About
- Feature selector: Combobox (left or top) to pick a feature
- Main area: Notebook (tab control). Each selected feature opens or focuses a tab containing controls for that feature
- Bottom pane: Logs and job status (expandable and pinnable)

Combobox values (initial list):
- Text to Speech
- Speech to Text
- Dubbing
- Voices
- Forced Alignment
- Audio Native
- Text to Sound Effects
- Voice Changer
- Pronunciation Dictionaries
- Studio Projects
- Knowledge Base
- Batch Calling

Behavior:
- Selecting a feature from the combobox opens/focuses its tab.
- Tabs are closable and can be re-opened via the combobox.
- Long-running tasks surface in the job status pane with progress and logs.

## Per-tab controls (examples)

Text to Speech tab:
- Large text input area
- Voice selector dropdown (loaded from API)
- Model dropdown
- Voice settings (sliders): stability, similarity_boost, speed, clarity
- Output format selector: mp3 wav opus pcm ulaw alaw
- Generate button, Play preview, Save audio

Speech to Text tab:
- File picker or cloud URL input
- Model selector
- Options: diarize, num_speakers, timestamps_granularity, tag_audio_events
- Start transcription button
- Transcript output area with timestamps and speaker tags, export SRT/VTT

Dubbing tab:
- File or URL input (support YouTube and other direct URLs)
- Target language multiselect
- Voice selector
- Output format and video options
- Start job button, job status polling, download results

Voices tab:
- List library voices with preview buttons
- Create voice / upload sample wizard
- Voice metadata and preview_url display
- Search voices and import into workspace

Forced Alignment:
- Audio file picker and raw text input
- Start alignment, show aligned timestamps

Other tabs:
- Audio Native, Voice Changer, Text to Sound Effects, Pronunciation Dictionaries, Studio, Knowledge Base — each with the minimal controls to call the relevant endpoints and display results.

## Architecture and file layout (suggested)
Project root:
- src/
  - ui/
    - main.py
    - windows.py
    - tabs/
      - tts_tab.py
      - stt_tab.py
      - dubbing_tab.py
      - voices_tab.py
      - alignment_tab.py
      - common_widgets.py
  - api/
    - client.py
    - tts.py
    - stt.py
    - dubbing.py
    - voices.py
  - config/
    - storage.py
    - settings.py
  - workers/
    - job_queue.py
    - background_worker.py
  - assets/
    - icons/
  - tests/
  - requirements.txt
  - README.md
  - plan.md

## Implementation steps (detailed)
1. Create project skeleton and virtual environment
   - python -m venv .venv
   - .venv\Scripts\activate (Windows) or source .venv/bin/activate (Unix)
   - pip install --upgrade pip
   - create directory structure per layout

2. Add minimal requirements
   - requirements.txt entries:
     - wxPython
     - keyring
     - requests
     - pydub (optional for format conversion)
     - simpleaudio or playsound (for audio preview)
     - pytest

3. Implement secure API-key flow
   - Use Python keyring to store and retrieve xi-api-key
   - Provide a Settings dialog to prompt for API key on first run or let the user edit the stored key
   - Show API key status in the UI with masked display and option to clear stored key

4. Implement API client scaffold
   - Create ElevenLabsClient that centralizes base_url, auth header ("xi-api-key"), request helper with retries and common error handling
   - Implement per-feature helper modules (tts.py, stt.py, dubbing.py, voices.py) that expose clean functions for the UI code

5. Build the wxPython skeleton app
   - main window with combobox and notebook
   - settings dialog for API key
   - hook combobox selection to open tabs
   - bottom logs pane for telemetry and errors

6. Implement first feature (Text to Speech)
   - Implement TTS tab with controls
   - Use ElevenLabsClient to call POST /v1/text-to-speech
   - Save audio to temp file and play via simpleaudio or other player
   - Provide save-to-disk functionality

7. Implement background workers and job queue
   - Use concurrent.futures.ThreadPoolExecutor or a worker thread pattern to run network and file I/O off the UI thread
   - Surface job progress to the logs pane and job list

8. Add additional features iteratively
   - STT: file upload multipart/form-data to /v1/speech-to-text
   - Dubbing: /v1/dubbing/create and status endpoints
   - Voices: GET /v1/voices/search, preview playback
   - Forced Alignment: call endpoints and display timestamps

9. Tests, docs, and packaging
   - Add pytest tests with mocked API responses
   - Write README and developer docs
   - Use PyInstaller, Briefcase, or Briefcase + MSI/DMG/AppImage instructions for packaging

## Developer examples and snippets

Keyring usage example:
[`python.declaration()`](plan.md:1)
```
import keyring

SERVICE_NAME = "elevenlabs-desktop"

def save_api_key(api_key):
    keyring.set_password(SERVICE_NAME, "xi-api-key", api_key)

def load_api_key():
    return keyring.get_password(SERVICE_NAME, "xi-api-key")
```

API client scaffold:
[`python.declaration()`](plan.md:1)
```
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

class ElevenLabsClient:
    def __init__(self, api_key, base_url="https://api.elevenlabs.io/v1"):
        self.api_key = api_key
        self.base_url = base_url
        self.session = requests.Session()
        retries = Retry(total=3, backoff_factor=0.5, status_forcelist=[429,500,502,503,504])
        self.session.mount("https://", HTTPAdapter(max_retries=retries))

    def request(self, method, path, **kwargs):
        headers = kwargs.pop("headers", {})
        headers["xi-api-key"] = self.api_key
        url = self.base_url.rstrip("/") + "/" + path.lstrip("/")
        resp = self.session.request(method, url, headers=headers, **kwargs)
        resp.raise_for_status()
        return resp.json() if resp.content else {}
```

Minimal wxPython skeleton:
[`python.declaration()`](plan.md:1)
```
import wx

class MainWindow(wx.Frame):
    def __init__(self):
        super().__init__(None, title="ElevenLabs Desktop")
        panel = wx.Panel(self)
        vbox = wx.BoxSizer(wx.VERTICAL)
        self.combo = wx.ComboBox(panel, choices=["Text to Speech","Speech to Text","Dubbing","Voices"])
        vbox.Add(self.combo, flag=wx.EXPAND|wx.ALL, border=5)
        self.notebook = wx.Notebook(panel)
        vbox.Add(self.notebook, proportion=1, flag=wx.EXPAND)
        panel.SetSizer(vbox)
        self.Show()

if __name__=="__main__":
    app = wx.App(False)
    MainWindow()
    app.MainLoop()
```

## Wireframe (textual)
- Top toolbar: [ Settings ]  API status [ok/none]
- Combobox: [ Feature selector v ]
- Main area: [ Notebook tabs ]
  - Tab: Text to Speech
    - [ Text input area ]
    - [ Voice dropdown ] [ Model dropdown ]
    - [ Generate ] [ Play ] [ Save ]
- Bottom: [ Logs / Job status ]

Mermaid diagram for high-level flow:
```mermaid
flowchart TD
  A[App Start] --> B[Load Settings]
  B --> C{Have API Key}
  C -- yes --> D[Initialize API Client]
  C -- no --> E[Open Settings Dialog]
  D --> F[User selects feature]
  F --> G[Open or focus tab]
  G --> H[User triggers action]
  H --> I[Create background job]
  I --> J[Call ElevenLabs API]
  J --> K[Store or play results]
  K --> L[Update UI and logs]
```

## Developer commands summary
- Create venv and install:
  - python -m venv .venv
  - .venv\Scripts\activate
  - pip install -r requirements.txt
- Run app:
  - python src/ui/main.py
- Run tests:
  - pytest

## Security and privacy notes
- API key never logged in plaintext by default
- Use OS keyring to store the key securely
- For webhook usage, document privacy implications and provide explicit user consent for sending data to remote webhooks

## Next steps for implementation (actionable)
1. Initialize git repository and commit skeleton
2. Implement `src/config/storage.py` with keyring helpers
3. Implement `src/api/client.py` scaffold
4. Build `src/ui/main.py` skeleton and settings dialog (API key prompt)
5. Implement TTS tab end-to-end (generate, preview, save)
6. Implement STT and Dubbing tabs with background jobs
7. Add tests and CI (GitHub Actions or equivalent)
8. Create packaging scripts and produce initial Windows build

## Appendix
- Prioritize endpoints to implement first:
  - POST /v1/text-to-speech
  - POST /v1/speech-to-text
  - POST /v1/dubbing/create
  - GET /v1/dubbing/{id}
  - GET /v1/voices/search
  - POST /v1/voices/ivc/create
- Keep the `plan.md` updated as development proceeds
- Context7 docs used to extract API features and endpoint changes

End of document