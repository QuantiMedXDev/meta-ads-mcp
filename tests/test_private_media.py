"""Media links are private: they must work for Meta and never reach a log."""

import logging
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from meta_ads_mcp.core import video
from meta_ads_mcp.core.utils import HideSignatures, download_image

THUMBNAIL = f"https://storage.googleapis.com/{video.GCS_BUCKET_NAME}/{video.GCS_FOLDER}/a.jpg"


@pytest.mark.parametrize("args", [
    ("fetching https://media.example/a.mp4?Expires=1&Signature=se-cr_et=",),
    ('HTTP Request: GET %s "200"', "https://x/a?X-Goog-Signature=secret&b=1"),
    ('{"file_url": "https://x/a?Signature=secret"}',),
])
def test_signatures_are_hidden_in_logs(args):
    record = logging.LogRecord("x", logging.INFO, "", 0, args[0], args[1:], None)
    assert HideSignatures().filter(record)
    text = record.getMessage()
    assert "secret" not in text and "se-cr_et" not in text and "Signature=[hidden]" in text


def test_every_log_handler_hides_signatures():
    ours = [h for h in logging.getLogger().handlers if getattr(h, "baseFilename", "").endswith("meta_ads_debug.log")]
    assert all(any(isinstance(f, HideSignatures) for f in h.filters) for h in ours)


def _bucket():
    bucket = MagicMock()
    bucket.blob.side_effect = lambda path: MagicMock(
        generate_signed_url=lambda **_: f"signed:{path}")
    return bucket


def test_only_our_plain_thumbnails_get_a_link(monkeypatch):
    with patch.object(video, "_get_gcs_bucket", return_value=_bucket()):
        assert video._readable_by_meta(THUMBNAIL) == THUMBNAIL
        monkeypatch.setenv("MEDIA_AUTH_MODE", "enforce")
        assert video._readable_by_meta(THUMBNAIL) == f"signed:{video.GCS_FOLDER}/a.jpg"
        for other in (f"{THUMBNAIL}?Signature=x", "https://example.com/a.jpg",
                      THUMBNAIL.replace(video.GCS_FOLDER, "assets/someone")):
            assert video._readable_by_meta(other) == other


@pytest.mark.asyncio
async def test_meta_receives_the_link(monkeypatch):
    monkeypatch.setenv("MEDIA_AUTH_MODE", "enforce")
    api = AsyncMock(return_value={"id": "1"})
    with patch.object(video, "_get_gcs_bucket", return_value=_bucket()), patch.object(video, "make_api_request", api):
        await video.create_video_ad_creative(account_id="1", video_id="2", page_id="3", access_token="t", thumbnail_url=THUMBNAIL)
    story = api.call_args_list[0].args[2]["object_story_spec"]
    assert story["video_data"]["image_url"] == f"signed:{video.GCS_FOLDER}/a.jpg"


@pytest.mark.asyncio
async def test_downloads_do_not_print_the_signature(capsys):
    link = "https://media.example/a.png?Expires=1&Signature=secret="
    with patch("meta_ads_mcp.core.utils.httpx.AsyncClient", side_effect=RuntimeError(f"failed for {link}")), \
            patch("meta_ads_mcp.core.utils.validate_public_url", create=True):
        await download_image(link)
    printed = capsys.readouterr().out
    assert "Signature=[hidden]" in printed and "secret" not in printed
