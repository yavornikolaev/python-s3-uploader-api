"""Small helper to upload all files from the `files/` directory to the API.

Usage:
    python upload_dir.py

This script sends a single multipart request containing multiple files (field name `files`).
"""
from pathlib import Path
import requests

URL = "http://localhost:8000/upload"
DIR = Path("files")


def main():
    if not DIR.exists() or not DIR.is_dir():
        print(f"Directory {DIR} does not exist")
        return

    files = []
    opened = []
    for p in sorted(DIR.iterdir()):
        if p.is_file():
            f = p.open("rb")
            opened.append(f)
            # tuple format: (fieldname, (filename, fileobj))
            files.append(("files", (p.name, f)))

    if not files:
        print("No files to upload")
        return

    try:
        resp = requests.post(URL, files=files)
        print(resp.status_code)
        print(resp.text)
    finally:
        for f in opened:
            try:
                f.close()
            except Exception:
                pass


if __name__ == "__main__":
    main()
