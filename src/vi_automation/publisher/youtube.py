"""YouTube Data API v3 Resumable Uploader via vi-squid (`oauth2`/`www.googleapis.com`)."""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit

import httpx

from vi_automation.schemas.publish import (
    ConfirmationTicket,
    Platform,
    PublishOutboxEntry,
    PublishReceipt,
)
from vi_automation.schemas.story_spec import SHORTS_MAX_DURATION_S
from vi_automation.security.tamper import verify_publish_seal

YOUTUBE_OAUTH_TOKEN_URL = "https://oauth2.googleapis.com/token"  # noqa: S105
YOUTUBE_VIDEOS_UPLOAD_URL = (
    "https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status"
)
YOUTUBE_THUMBNAILS_UPLOAD_URL = "https://www.googleapis.com/upload/youtube/v3/thumbnails/set"
YOUTUBE_CAPTIONS_UPLOAD_URL = (
    "https://www.googleapis.com/upload/youtube/v3/captions?uploadType=multipart&part=snippet"
)
ALLOWED_YOUTUBE_HOSTS: frozenset[str] = frozenset({"oauth2.googleapis.com", "www.googleapis.com"})


def _assert_allowed_youtube_url(url: str) -> None:
    parsed = urlsplit(url)
    host = (parsed.hostname or "").lower()
    if parsed.scheme.lower() != "https" or host not in ALLOWED_YOUTUBE_HOSTS:
        raise PermissionError(
            f"VSEC-05: Refusing YouTube upload redirect outside allow_publish.txt: {url!r}"
        )


def is_youtube_short_format(*, width: int, height: int, duration_s: float) -> bool:
    """Return True if video dimensions/duration auto-classify as a YouTube Short (VD21)."""
    return height > width and duration_s <= SHORTS_MAX_DURATION_S


class YouTubeResumablePublisher:
    """Isolated Z3-Pub YouTube v3 connector supporting resumable MP4, thumbnails, and `.srt`."""

    def __init__(
        self,
        *,
        client_id: str,
        client_secret: str,
        refresh_token: str,
        proxy_url: str | None = "http://10.250.20.2:3128",
        http_client: httpx.AsyncClient | None = None,
        oauth_audit_verified: bool = False,
        chunk_size_bytes: int = 8 * 1024 * 1024,
        category_id: str = "28",
    ) -> None:
        self._client_id = client_id
        self._client_secret = client_secret
        self._refresh_token = refresh_token
        self._proxy_url = proxy_url
        self._external_client = http_client
        self.oauth_audit_verified = oauth_audit_verified
        self.chunk_size_bytes = chunk_size_bytes
        self.category_id = category_id

    def _resolve_privacy_status(
        self,
        ticket: ConfirmationTicket,
        entry: PublishOutboxEntry,
    ) -> tuple[str, str | None]:
        """Default to `private` until Google Cloud OAuth & YouTube API Audit complete (VD21)."""
        if not self.oauth_audit_verified:
            return "private", None

        if ticket.privacy_status == "scheduled" and entry.scheduled_for is not None:
            publish_at = entry.scheduled_for.astimezone(UTC).isoformat().replace("+00:00", "Z")
            return "private", publish_at

        if ticket.privacy_status in ("private", "unlisted", "public"):
            return ticket.privacy_status, None
        return "private", None

    async def _exchange_refresh_token(self, client: httpx.AsyncClient) -> str:
        _assert_allowed_youtube_url(YOUTUBE_OAUTH_TOKEN_URL)
        resp = await client.post(
            YOUTUBE_OAUTH_TOKEN_URL,
            data={
                "client_id": self._client_id,
                "client_secret": self._client_secret,
                "refresh_token": self._refresh_token,
                "grant_type": "refresh_token",
            },
        )
        resp.raise_for_status()
        payload = resp.json()
        access_token = payload.get("access_token")
        if not isinstance(access_token, str) or not access_token:
            raise RuntimeError("YouTube OAuth token response missing access_token.")
        return access_token

    async def publish(
        self,
        entry: PublishOutboxEntry,
        ticket: ConfirmationTicket,
        artifact_path: Path,
        *,
        thumbnail_path: Path | None = None,
        caption_srt_by_lang: dict[str, Path] | None = None,
    ) -> PublishReceipt:
        """Execute SHA-256 verified YouTube resumable upload, thumbnail set, and `.srt` upload."""
        verified_sha = verify_publish_seal(
            artifact_path,
            expected_artifact_sha256=entry.artifact_sha256,
            ticket_artifact_sha256=ticket.artifact_sha256,
        )

        total_size = artifact_path.stat().st_size
        privacy_status, publish_at = self._resolve_privacy_status(ticket, entry)

        description = entry.description
        if entry.platform == Platform.YOUTUBE_SHORT and "#Shorts" not in description:
            description = (description.rstrip() + "\n\n#Shorts").strip()

        status_body: dict[str, object] = {
            "privacyStatus": privacy_status,
            "selfDeclaredMadeForKids": False,
            "containsSyntheticMedia": bool(entry.contains_synthetic_media),
        }
        if publish_at is not None:
            status_body["publishAt"] = publish_at

        metadata_body: dict[str, object] = {
            "snippet": {
                "title": entry.title[:100],
                "description": description,
                "tags": entry.tags,
                "categoryId": self.category_id,
            },
            "status": status_body,
        }

        owns_client = self._external_client is None
        client = self._external_client or httpx.AsyncClient(
            proxy=self._proxy_url,
            follow_redirects=False,
            timeout=120.0,
        )

        try:
            access_token = await self._exchange_refresh_token(client)
            auth_headers = {"Authorization": f"Bearer {access_token}"}

            _assert_allowed_youtube_url(YOUTUBE_VIDEOS_UPLOAD_URL)
            init_resp = await client.post(
                YOUTUBE_VIDEOS_UPLOAD_URL,
                headers={
                    **auth_headers,
                    "X-Upload-Content-Length": str(total_size),
                    "X-Upload-Content-Type": "video/mp4",
                },
                json=metadata_body,
            )
            init_resp.raise_for_status()
            session_uri = init_resp.headers.get("Location") or init_resp.headers.get("location")
            if not session_uri:
                raise RuntimeError("YouTube resumable init missing Location header.")
            _assert_allowed_youtube_url(session_uri)

            video_id = ""
            offset = 0
            with artifact_path.open("rb") as mp4_handle:
                while offset < total_size or total_size == 0:
                    chunk = mp4_handle.read(self.chunk_size_bytes)
                    end = offset + len(chunk)
                    content_range = (
                        f"bytes {offset}-{end - 1}/{total_size}" if total_size > 0 else "bytes */0"
                    )
                    put_resp = await client.put(
                        session_uri,
                        headers={
                            **auth_headers,
                            "Content-Type": "video/mp4",
                            "Content-Length": str(len(chunk)),
                            "Content-Range": content_range,
                        },
                        content=chunk,
                    )
                    if put_resp.status_code in (200, 201):
                        body_json = put_resp.json()
                        video_id = str(body_json.get("id", ""))
                        break
                    if put_resp.status_code != 308:
                        put_resp.raise_for_status()
                    if not chunk:
                        break
                    offset = end

            if not video_id:
                raise RuntimeError("YouTube resumable upload completed without video id.")

            if thumbnail_path is not None and thumbnail_path.exists():
                await self.upload_thumbnail(
                    client=client,
                    access_token=access_token,
                    video_id=video_id,
                    thumbnail_path=thumbnail_path,
                )

            if caption_srt_by_lang:
                for lang_code, srt_path in caption_srt_by_lang.items():
                    await self.upload_caption_srt(
                        client=client,
                        access_token=access_token,
                        video_id=video_id,
                        language_code=lang_code,
                        srt_path=srt_path,
                    )

            remote_url = (
                f"https://www.youtube.com/shorts/{video_id}"
                if entry.platform == Platform.YOUTUBE_SHORT
                else f"https://www.youtube.com/watch?v={video_id}"
            )
            return PublishReceipt(
                receipt_id=f"yt-{uuid.uuid4().hex[:12]}",
                outbox_id=entry.outbox_id,
                episode_id=entry.episode_id,
                platform=entry.platform,
                artifact_sha256=verified_sha,
                idempotency_key=entry.idempotency_key,
                remote_id=video_id,
                remote_url=remote_url,
                privacy_status="scheduled" if publish_at else privacy_status,
                contains_synthetic_media=entry.contains_synthetic_media,
                published_at=datetime.now(UTC),
            )
        finally:
            if owns_client:
                await client.aclose()

    async def upload_thumbnail(
        self,
        *,
        client: httpx.AsyncClient,
        access_token: str,
        video_id: str,
        thumbnail_path: Path,
    ) -> None:
        """Upload <= 2 MB PNG/JPEG thumbnail via `thumbnails.set`."""
        thumb_bytes = thumbnail_path.read_bytes()
        if len(thumb_bytes) > 2 * 1024 * 1024:
            raise ValueError("YouTube thumbnail exceeds 2 MB API limit.")
        mime = "image/png" if thumbnail_path.suffix.lower() == ".png" else "image/jpeg"
        url = f"{YOUTUBE_THUMBNAILS_UPLOAD_URL}?videoId={video_id}"
        _assert_allowed_youtube_url(url)
        resp = await client.post(
            url,
            headers={
                "Authorization": f"Bearer {access_token}",
                "Content-Type": mime,
            },
            content=thumb_bytes,
        )
        resp.raise_for_status()

    async def upload_caption_srt(
        self,
        *,
        client: httpx.AsyncClient,
        access_token: str,
        video_id: str,
        language_code: str,
        srt_path: Path,
    ) -> None:
        """Upload offline-translated `.srt` caption track via YouTube Captions API (U10)."""
        _assert_allowed_youtube_url(YOUTUBE_CAPTIONS_UPLOAD_URL)
        boundary = f"vi_srt_{uuid.uuid4().hex}"
        snippet_json = json.dumps(
            {
                "snippet": {
                    "videoId": video_id,
                    "language": language_code,
                    "name": language_code.upper(),
                    "isDraft": False,
                }
            },
            separators=(",", ":"),
        )
        srt_text = srt_path.read_text(encoding="utf-8")
        multipart_body = (
            f"--{boundary}\r\n"
            "Content-Type: application/json; charset=UTF-8\r\n\r\n"
            f"{snippet_json}\r\n"
            f"--{boundary}\r\n"
            "Content-Type: application/x-subrip; charset=UTF-8\r\n\r\n"
            f"{srt_text}\r\n"
            f"--{boundary}--\r\n"
        ).encode()

        resp = await client.post(
            YOUTUBE_CAPTIONS_UPLOAD_URL,
            headers={
                "Authorization": f"Bearer {access_token}",
                "Content-Type": f"multipart/related; boundary={boundary}",
            },
            content=multipart_body,
        )
        resp.raise_for_status()
