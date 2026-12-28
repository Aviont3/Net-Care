# Signed Media Endpoint (#28)
# ============================================
# Public on purpose: the signed, expiring token in the URL is the credential,
# because <img> tags can't send an Authorization header.

import mimetypes

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse, Response
from starlette.concurrency import run_in_threadpool

from app.services import media
from app.services.storage import get_storage

router = APIRouter()

_HEADERS = {
    "Cache-Control": "private, max-age=300, no-transform",
    "Content-Disposition": "inline",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
}


@router.get("/{token}")
async def get_media(token: str):
    try:
        key, viewer = media.resolve(token)
    except media.MediaError as e:
        raise HTTPException(status_code=e.status, detail=e.detail)
    storage = get_storage()
    if viewer:
        data = await run_in_threadpool(storage.read, key)
        if data is None:
            raise HTTPException(status_code=404, detail="Not found")
        try:
            data = await run_in_threadpool(media.watermark, data, viewer)
        except Exception:
            # Never fall back to the unwatermarked original for a parent link.
            raise HTTPException(status_code=415, detail="This photo can't be shown here.")
        return Response(content=data, media_type="image/jpeg", headers=_HEADERS)
    path = storage.local_path(key)
    if path:
        return FileResponse(path, headers=_HEADERS)
    data = await run_in_threadpool(storage.read, key)
    if data is None:
        raise HTTPException(status_code=404, detail="Not found")
    media_type = mimetypes.guess_type(key)[0] or "application/octet-stream"
    return Response(content=data, media_type=media_type, headers=_HEADERS)
