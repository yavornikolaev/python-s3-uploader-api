# S3 Upload API

This repository contains a small FastAPI application to upload files to an Amazon S3 bucket.

Files added:

- `main.py` - FastAPI app with POST `/upload` endpoint (multipart/form-data).
- `uploader.py` - helper module that implements `bucket_exists` and `upload_fileobj` using boto3.
- `requirements.txt` - minimal Python dependencies.
- `Dockerfile` - containerize the app and serve with `uvicorn`.
- `.dockerignore` - files to exclude from Docker build.

Usage (local):

1. Create and activate a virtual environment, then install dependencies.

On many Linux distributions the `python` command may not be available; use `python3` instead. Examples:

Unix / macOS (recommended):

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Windows (PowerShell):

```powershell
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

2. Ensure AWS credentials are available (environment variables, `~/.aws/credentials` or instance role). Also set `BUCKET_NAME` if you want to override the default in `conf/config.py`.

3. Run the app with uvicorn:

```
uvicorn main:app --host 0.0.0.0 --port 8000
```

4. Upload files

Single file (keep backward compatibility):

```
curl -F "file=@/path/to/localfile" http://localhost:8000/upload
```

Multiple files in a single request (recommended) — safe bash array method:

```bash
cd /home/b5zerk/devops/Python
args=()
for f in files/*; do
	[ -f "$f" ] || continue
	args+=( -F "files=@$f" )
done
curl "${args[@]}" http://localhost:8000/upload
```

Sequential uploads (one request per file):

```bash
for f in files/*; do
	[ -f "$f" ] || continue
	curl -F "file=@$f" http://localhost:8000/upload
done
```

If you'd rather use Python, there's a small helper `upload_dir.py` that sends all files in `files/` in one multipart request. Install dependencies and run:

```bash
pip install -r requirements.txt
python upload_dir.py
```

Python client details

The helper script is `upload_dir.py` located at the repository root. It posts all regular files from the `files/` folder (relative to the repository root or the directory you specify with --dir) as a single multipart/form-data request using the `files` field name.

Usage (run from the repository root):

```bash
python upload_dir.py
```

You can also edit `upload_dir.py` or pass command-line flags to change the target URL (default is `http://localhost:8000/upload`), prefix, bucket, recursion behavior or add AWS credentials handling if you want the script to run remotely.

Directory upload (browser)

1. Start the server and open the Upload UI:

```
uvicorn main:app --host 0.0.0.0 --port 8000
```

2. Visit http://localhost:8000/upload-ui and either:
	- Use the "Directory" selector (supported in Chromium-based browsers) to pick a folder — the browser will include all files inside the folder and subfolders.
	- Or use the Files selector and choose multiple files.

ZIP upload (server-side extraction)

You can create a ZIP archive of a directory and upload it to the server; the server will extract the archive and upload each file inside to S3 while preserving the relative paths.

Example curl upload of a ZIP:

```bash
curl -F "zip_file=@/path/to/archive.zip" -F "prefix=my-prefix" http://localhost:8000/upload-zip
```

Fields:
- `zip_file` — the ZIP archive to upload
- `prefix` — optional prefix to prepend to each object key inside the archive
- `bucket` — optional bucket override

Notes and recommendations
- Use the browser `upload-ui` or the Python helper (`upload_dir.py`) when you need to upload directories frequently — they're simplest for repeated use.
- The `/upload-zip` endpoint is handy if you prefer to compress the folder locally first; it's efficient for many small files.
- For production, protect the upload endpoints with auth (API key / IAM / OAuth) and consider rate limiting or virus scanning for uploaded archives.

Docker build & run:

```
docker build -t s3-upload-api .
docker run -e AWS_ACCESS_KEY_ID -e AWS_SECRET_ACCESS_KEY -e BUCKET_NAME=your-bucket -p 8000:8000 s3-upload-api
```

Mounting a host `files/` directory (recommended)

The image no longer copies your local `files/` folder into the image. If you need the container to access a host directory at runtime (for example to use `upload_dir.py` from inside the container or let the container read files), mount it when running the container:

```bash
docker run \
	-e AWS_ACCESS_KEY_ID -e AWS_SECRET_ACCESS_KEY -e BUCKET_NAME=your-bucket \
	-v "$(pwd)/files:/app/files:ro" \
	-p 8000:8000 s3-upload-api
```

Use `:ro` to mount read-only; omit it if the container must write to the folder.

Notes:
- I intentionally did not modify the original `s3_upload.py`. The API uses a new `uploader.py` module to avoid running uploads on import.
- The API checks that the target bucket exists before trying to upload.
 - Liveness and readiness endpoints:
	 - `GET /health` — basic liveness with uptime_seconds.
	 - `GET /ready` — readiness check that verifies the configured S3 bucket is accessible (returns 503 if not ready).
 - Swagger UI (OpenAPI) is available at `/docs`. Redoc is available at `/redoc`.
