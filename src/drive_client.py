from __future__ import annotations

import os
from pathlib import Path

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseDownload
import io

SCOPES = ["https://www.googleapis.com/auth/drive.readonly"]

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
TOKEN_PATH = DATA_DIR / "token.json"
CACHE_DIR = DATA_DIR / "cache"

EXPORT_MIME = {
    "application/vnd.google-apps.document": (
        "text/plain", ".txt"),
    "application/vnd.google-apps.spreadsheet": (
        "text/csv", ".csv"),
    "application/vnd.google-apps.presentation": (
        "application/vnd.openxmlformats-officedocument.presentationml.presentation", ".pptx"),
}


def get_credentials() -> Credentials:
    client_secret = os.environ.get("GOOGLE_OAUTH_CLIENT_SECRET", "credentials.json")
    creds = None
    if TOKEN_PATH.exists():
        creds = Credentials.from_authorized_user_file(str(TOKEN_PATH), SCOPES)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            if not Path(client_secret).exists():
                raise FileNotFoundError(
                    f"No Google OAuth client secret at '{client_secret}'. "
                    "Create one at console.cloud.google.com > APIs & Services > "
                    "Credentials > Create OAuth client ID > Desktop app, download "
                    "the JSON, and point GOOGLE_OAUTH_CLIENT_SECRET at it."
                )
            flow = InstalledAppFlow.from_client_secrets_file(client_secret, SCOPES)
            creds = flow.run_local_server(port=0)
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        TOKEN_PATH.write_text(creds.to_json())
        TOKEN_PATH.chmod(0o600)
    return creds


def _service():
    return build("drive", "v3", credentials=get_credentials())


def list_files(query: str | None = None, page_size: int = 1000) -> list[dict]:
    service = _service()
    result = service.files().list(
        q=query,
        pageSize=page_size,
        fields="files(id, name, mimeType, modifiedTime, size)",
    ).execute()
    return result.get("files", [])


def download_file(file_id: str, name: str, mime_type: str) -> Path:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    service = _service()

    if mime_type in EXPORT_MIME:
        export_mime, suffix = EXPORT_MIME[mime_type]
        request = service.files().export_media(fileId=file_id, mimeType=export_mime)
    else:
        suffix = Path(name).suffix or ""
        request = service.files().get_media(fileId=file_id)

    dest = CACHE_DIR / f"{file_id}{suffix}"
    if dest.exists():
        return dest

    buf = io.BytesIO()
    downloader = MediaIoBaseDownload(buf, request)
    done = False
    while not done:
        _, done = downloader.next_chunk()
    dest.write_bytes(buf.getvalue())
    return dest
