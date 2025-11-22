"""Small helper to upload all files from a directory to the API.

This script posts files as multipart/form-data using the `files` field name.
By default it uploads files from `files/` in the repo root but you can override
the directory, server URL, prefix/bucket and recursion via command-line flags.

Examples:
  python upload_dir.py --dir ./files
  python upload_dir.py -d /path/to/dir -u http://api.example.com/upload -p my-prefix
  python upload_dir.py -d /path/to/dir --no-recursive  # top-level only
"""
from pathlib import Path
import requests
import argparse
import sys


def build_parser():
    p = argparse.ArgumentParser(description="Upload all files from a directory to the upload API")
    p.add_argument("-d", "--dir", default="files", help="Directory to upload (default: files)")
    p.add_argument("-u", "--url", default="http://localhost:8000/upload", help="Upload endpoint URL")
    p.add_argument("-p", "--prefix", default=None, help="Optional prefix to prepend to object names (preserves directory structure)")
    p.add_argument("-b", "--bucket", default=None, help="Optional bucket override sent as form field")
    p.add_argument("--no-recursive", dest="recursive", action="store_false", help="Do not recurse into subdirectories")
    p.add_argument("--dry-run", action="store_true", help="Print what would be uploaded without sending")
    return p


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    base = Path(args.dir)
    if not base.exists() or not base.is_dir():
        print(f"Directory {base} does not exist or is not a directory", file=sys.stderr)
        return 2

    # Collect files
    if args.recursive:
        candidates = sorted(base.rglob("*"))
    else:
        candidates = sorted(base.iterdir())

    file_entries = []  # tuples for requests
    opened = []
    for p in candidates:
        if not p.is_file():
            continue
        # preserve relative path inside the provided directory
        try:
            rel = p.relative_to(base)
            name_in_form = rel.as_posix()
        except Exception:
            name_in_form = p.name
        f = p.open("rb")
        opened.append(f)
        file_entries.append(("files", (name_in_form, f)))

    if not file_entries:
        print("No files to upload")
        return 0

    # Build form data (prefix and bucket as form fields)
    if args.dry_run:
        print("Dry run: would upload the following files to", args.url)
        for _, (name, _) in file_entries:
            key = f"{args.prefix.rstrip('/')}/{name}" if args.prefix else name
            print("-", name, "-> object key:", key)
        for f in opened:
            try:
                f.close()
            except Exception:
                pass
        return 0

    try:
        # If bucket or prefix should be sent as form fields, use `data`
        data = {}
        if args.prefix:
            data["key"] = args.prefix
        if args.bucket:
            data["bucket"] = args.bucket

        resp = requests.post(args.url, files=file_entries, data=data)
        print(resp.status_code)
        print(resp.text)
        return 0 if resp.ok else 3
    finally:
        for f in opened:
            try:
                f.close()
            except Exception:
                pass


if __name__ == "__main__":
    raise SystemExit(main())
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
