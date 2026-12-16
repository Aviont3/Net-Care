"""
Copy files from the local uploads folder into the configured bucket.

Run once when switching STORAGE_BACKEND from local to s3, from a machine
(or Railway shell) that still has the old files:

    STORAGE_BACKEND=s3 S3_BUCKET=... python -m scripts.copy_uploads_to_bucket
    ... --dry-run    # list what would be copied

Files already in the bucket are skipped. photo_url values in the database
don't change ('/uploads/<key>' maps to the same key in the bucket).
"""
import json
import mimetypes
import os
import sys

from app.services.storage import LOCAL_ROOT, S3Storage, get_storage


def main() -> None:
    dry_run = "--dry-run" in sys.argv
    target = get_storage()
    if not isinstance(target, S3Storage):
        sys.exit("Set STORAGE_BACKEND=s3 and the S3_* variables first.")
    copied = skipped = 0
    for dirpath, _, files in os.walk(LOCAL_ROOT):
        for name in files:
            path = os.path.join(dirpath, name)
            key = os.path.relpath(path, LOCAL_ROOT).replace(os.sep, "/")
            if target.exists(key):
                skipped += 1
                continue
            if not dry_run:
                with open(path, "rb") as f:
                    target.save(key, f.read(), content_type=mimetypes.guess_type(name)[0])
            copied += 1
    print(json.dumps({"copied": copied, "skipped": skipped, "dry_run": dry_run}))


if __name__ == "__main__":
    main()
