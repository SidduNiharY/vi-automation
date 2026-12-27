"""Instagram Reels Publisher: Path A (`rupload.facebook.com`) + Path B1 (Cloudflare R2 15m URL)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal, Protocol
from urllib.parse import urlsplit

import httpx

from vi_automation.schemas.publish import (
    ConfirmationTicket,
    PublishOutboxEntry,
    PublishReceipt,
)
from vi_automation.security.tamper import verify_publish_seal

GRAPH_FB_BASE = "https://graph.facebook.com/v27.0"
RUPLOAD_FB_HOST = "rupload.facebook.com"
GRAPH_IG_BASE = "https://graph.instagram.com/v27.0"
R2_PRESIGN_TTL_SECONDS = 900  # Strict 15-minute TTL (VD20)


class FunnelForbiddenError(PermissionError):
    """Raised on any attempt to configure Tailscale Funnel for Instagram staging (VSEC-01)."""


class R2PresignedStager(Protocol):
    """Protocol for private Cloudflare R2 ephemeral staging (`<acct>.r2.cloudflarestorage.com`)."""

    async def put_and_presign(
        self,
        *,
        object_key: str,
        payload: bytes,
        ttl_seconds: int = R2_PRESIGN_TTL_SECONDS,
    ) -> str: ...

    async def delete_object(self, *, object_key: str) -> None: ...


def _assert_not_tailscale_funnel(url_or_mode: str) -> None:
    lowered = url_or_mode.strip().lower()
    if "funnel" in lowered or ".ts.net" in lowered:
        raise FunnelForbiddenError(
            "VSEC-01 VIOLATION: Tailscale Funnel / public .ts.net exposure is permanently "
            "forbidden for Instagram Reels ingestion. Use Path A (rupload.facebook.com) "
            "or Path B1 (private Cloudflare R2 15-minute presigned URL)."
        )


class InstagramPathAResumablePublisher:
    """Primary zero-bucket Instagram Reels uploader via `rupload.facebook.com`."""

    def __init__(
        self,
        *,
        ig_user_id: str,
        access_token: str,
        proxy_url: str | None = "http://10.250.20.2:3128",
        http_client: httpx.AsyncClient | None = None,
        thumb_offset_ms: int = 0,
        max_poll_attempts: int = 20,
        chunk_size_bytes: int = 16 * 1024 * 1024,
    ) -> None:
        self.ig_user_id = ig_user_id
        self._access_token = access_token
        self._proxy_url = proxy_url
        self._external_client = http_client
        self.thumb_offset_ms = thumb_offset_ms
        self.max_poll_attempts = max_poll_attempts
        self.chunk_size_bytes = chunk_size_bytes

    async def publish(
        self,
        entry: PublishOutboxEntry,
        ticket: ConfirmationTicket,
        artifact_path: Path,
    ) -> PublishReceipt:
        """Stream binary MP4 outbound via `rupload.facebook.com` with zero public storage."""
        verified_sha = verify_publish_seal(
            artifact_path,
            expected_artifact_sha256=entry.artifact_sha256,
            ticket_artifact_sha256=ticket.artifact_sha256,
        )
        total_bytes = artifact_path.stat().st_size
        caption = entry.description.strip() or entry.title

        owns_client = self._external_client is None
        client = self._external_client or httpx.AsyncClient(
            proxy=self._proxy_url,
            follow_redirects=False,
            timeout=120.0,
        )

        try:
            # 1. Initialize resumable Reels container on graph.facebook.com
            init_resp = await client.post(
                f"{GRAPH_FB_BASE}/{self.ig_user_id}/media",
                data={
                    "media_type": "REELS",
                    "upload_type": "resumable",
                    "caption": caption,
                    "share_to_feed": "true",
                    "thumb_offset": str(self.thumb_offset_ms),
                    "is_ai_generated": "true" if entry.contains_synthetic_media else "false",
                    "access_token": self._access_token,
                },
            )
            init_resp.raise_for_status()
            init_json = init_resp.json()
            container_id = str(init_json.get("id", ""))
            if not container_id:
                raise RuntimeError("Instagram Path A session init missing container id.")

            upload_uri = str(
                init_json.get(
                    "uri",
                    f"https://{RUPLOAD_FB_HOST}/ig-api-upload/v27.0/{container_id}",
                )
            )
            parsed_upload = urlsplit(upload_uri)
            if (
                parsed_upload.scheme.lower() != "https"
                or (parsed_upload.hostname or "").lower() != RUPLOAD_FB_HOST
            ):
                raise PermissionError(
                    f"VSEC-05: Refusing Instagram binary upload to non-rupload host: {upload_uri!r}"
                )

            # 2. Streamed chunked binary upload to rupload.facebook.com (O(chunk) RAM)
            offset = 0
            with artifact_path.open("rb") as mp4_handle:
                while offset < total_bytes or total_bytes == 0:
                    chunk = mp4_handle.read(self.chunk_size_bytes)
                    bin_resp = await client.post(
                        upload_uri,
                        headers={
                            "Authorization": f"OAuth {self._access_token}",
                            "offset": str(offset),
                            "file_size": str(total_bytes),
                            "Content-Type": "video/mp4",
                        },
                        content=chunk,
                    )
                    bin_resp.raise_for_status()
                    if not chunk:
                        break
                    offset += len(chunk)

            # 3. Poll status_code until FINISHED
            await _poll_ig_container_ready(
                client=client,
                base_url=GRAPH_FB_BASE,
                container_id=container_id,
                access_token=self._access_token,
                max_attempts=self.max_poll_attempts,
            )

            # 4. Publish container
            pub_resp = await client.post(
                f"{GRAPH_FB_BASE}/{self.ig_user_id}/media_publish",
                data={
                    "creation_id": container_id,
                    "access_token": self._access_token,
                },
            )
            pub_resp.raise_for_status()
            media_id = str(pub_resp.json().get("id", ""))
            if not media_id:
                raise RuntimeError("Instagram media_publish response missing id.")

            return PublishReceipt(
                receipt_id=f"ig-{uuid.uuid4().hex[:12]}",
                outbox_id=entry.outbox_id,
                episode_id=entry.episode_id,
                platform=entry.platform,
                artifact_sha256=verified_sha,
                idempotency_key=entry.idempotency_key,
                remote_id=media_id,
                remote_url=f"https://www.instagram.com/reel/{media_id}/",
                privacy_status=ticket.privacy_status,
                contains_synthetic_media=entry.contains_synthetic_media,
                published_at=datetime.now(UTC),
            )
        finally:
            if owns_client:
                await client.aclose()


class InstagramPathB1R2Publisher:
    """Fallback Instagram Login uploader using private R2 15-min SigV4 URL + immediate delete."""

    def __init__(
        self,
        *,
        ig_user_id: str,
        access_token: str,
        r2_stager: R2PresignedStager,
        proxy_url: str | None = "http://10.250.20.2:3128",
        http_client: httpx.AsyncClient | None = None,
        max_poll_attempts: int = 20,
    ) -> None:
        self.ig_user_id = ig_user_id
        self._access_token = access_token
        self._r2_stager = r2_stager
        self._proxy_url = proxy_url
        self._external_client = http_client
        self.max_poll_attempts = max_poll_attempts

    async def publish(
        self,
        entry: PublishOutboxEntry,
        ticket: ConfirmationTicket,
        artifact_path: Path,
    ) -> PublishReceipt:
        """Stage MP4 to private R2 (900s SigV4 URL), publish, and ALWAYS DeleteObject in finally."""
        verified_sha = verify_publish_seal(
            artifact_path,
            expected_artifact_sha256=entry.artifact_sha256,
            ticket_artifact_sha256=ticket.artifact_sha256,
        )
        mp4_bytes = artifact_path.read_bytes()
        object_key = f"staging/{uuid.uuid4().hex}.mp4"
        caption = entry.description.strip() or entry.title

        owns_client = self._external_client is None
        client = self._external_client or httpx.AsyncClient(
            proxy=self._proxy_url,
            follow_redirects=False,
            timeout=120.0,
        )

        presigned_url = await self._r2_stager.put_and_presign(
            object_key=object_key,
            payload=mp4_bytes,
            ttl_seconds=R2_PRESIGN_TTL_SECONDS,
        )
        _assert_not_tailscale_funnel(presigned_url)
        parsed_r2 = urlsplit(presigned_url)
        if parsed_r2.scheme.lower() != "https" or not (parsed_r2.hostname or "").lower().endswith(
            ".r2.cloudflarestorage.com"
        ):
            raise PermissionError(
                f"VSEC-05: Path B1 presigned URL must use exact <acct>.r2.cloudflarestorage.com: "
                f"{presigned_url!r}"
            )

        try:
            init_resp = await client.post(
                f"{GRAPH_IG_BASE}/{self.ig_user_id}/media",
                data={
                    "media_type": "REELS",
                    "video_url": presigned_url,
                    "caption": caption,
                    "is_ai_generated": "true" if entry.contains_synthetic_media else "false",
                    "access_token": self._access_token,
                },
            )
            init_resp.raise_for_status()
            container_id = str(init_resp.json().get("id", ""))
            if not container_id:
                raise RuntimeError("Instagram Path B1 container creation missing id.")

            await _poll_ig_container_ready(
                client=client,
                base_url=GRAPH_IG_BASE,
                container_id=container_id,
                access_token=self._access_token,
                max_attempts=self.max_poll_attempts,
            )

            pub_resp = await client.post(
                f"{GRAPH_IG_BASE}/{self.ig_user_id}/media_publish",
                data={
                    "creation_id": container_id,
                    "access_token": self._access_token,
                },
            )
            pub_resp.raise_for_status()
            media_id = str(pub_resp.json().get("id", ""))
            if not media_id:
                raise RuntimeError("Instagram Path B1 media_publish missing id.")

            return PublishReceipt(
                receipt_id=f"ig-{uuid.uuid4().hex[:12]}",
                outbox_id=entry.outbox_id,
                episode_id=entry.episode_id,
                platform=entry.platform,
                artifact_sha256=verified_sha,
                idempotency_key=entry.idempotency_key,
                remote_id=media_id,
                remote_url=f"https://www.instagram.com/reel/{media_id}/",
                privacy_status=ticket.privacy_status,
                contains_synthetic_media=entry.contains_synthetic_media,
                published_at=datetime.now(UTC),
            )
        finally:
            try:
                await self._r2_stager.delete_object(object_key=object_key)
            finally:
                if owns_client:
                    await client.aclose()


class InstagramReelsPublisher:
    """Mode-switching Instagram Reels facade (`rupload` default vs `r2` fallback; Funnel banned)."""

    def __init__(
        self,
        *,
        mode: Literal["rupload", "r2"] | str = "rupload",
        path_a: InstagramPathAResumablePublisher | None = None,
        path_b1: InstagramPathB1R2Publisher | None = None,
    ) -> None:
        _assert_not_tailscale_funnel(mode)
        normalized = mode.strip().lower()
        if normalized not in ("rupload", "r2"):
            raise ValueError(
                f"Unsupported VI_IG_UPLOAD_MODE: {mode!r} (expected 'rupload' or 'r2')"
            )
        if normalized == "rupload" and path_a is None:
            raise ValueError("InstagramReelsPublisher(mode='rupload') requires path_a publisher.")
        if normalized == "r2" and path_b1 is None:
            raise ValueError("InstagramReelsPublisher(mode='r2') requires path_b1 publisher.")
        self.mode = normalized
        self._path_a = path_a
        self._path_b1 = path_b1

    async def publish(
        self,
        entry: PublishOutboxEntry,
        ticket: ConfirmationTicket,
        artifact_path: Path,
    ) -> PublishReceipt:
        if self.mode == "r2":
            assert self._path_b1 is not None
            return await self._path_b1.publish(entry, ticket, artifact_path)
        assert self._path_a is not None
        return await self._path_a.publish(entry, ticket, artifact_path)


async def _poll_ig_container_ready(
    *,
    client: httpx.AsyncClient,
    base_url: str,
    container_id: str,
    access_token: str,
    max_attempts: int,
) -> None:
    for _ in range(max_attempts):
        resp = await client.get(
            f"{base_url}/{container_id}",
            params={
                "fields": "status_code,status",
                "access_token": access_token,
            },
        )
        resp.raise_for_status()
        data = resp.json()
        code = str(data.get("status_code", "")).upper()
        if code == "FINISHED":
            return
        if code in ("ERROR", "EXPIRED"):
            raise RuntimeError(
                f"Instagram container {container_id} failed processing with status_code={code}: "
                f"{data.get('status', '')}"
            )
    raise TimeoutError(f"Instagram container {container_id} did not reach FINISHED.")
