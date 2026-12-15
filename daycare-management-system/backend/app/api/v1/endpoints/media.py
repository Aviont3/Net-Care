# Signed Media Endpoint (#28)
# ============================================
# Public on purpose: the signed, expiring token in the URL is the credential,
# because <img> tags can't send an Authorization header.

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse, Response

from app.services import media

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
        path, viewer = media.resolve(token)
    except media.MediaError as e:
        raise HTTPException(status_code=e.status, detail=e.detail)
    if viewer:
        try:
            data = media.watermark(path, viewer)
        except Exception:
            # Never fall back to the unwatermarked original for a parent link.
            raise HTTPException(status_code=415, detail="This photo can't be shown here.")
        return Response(content=data, media_type="image/jpeg", headers=_HEADERS)
    return FileResponse(path, headers=_HEADERS)
