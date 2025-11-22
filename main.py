from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from typing import List, Optional
from conf.config import BUCKET_NAME, setup_logger
from uploader import upload_fileobj, bucket_exists
from starlette.responses import JSONResponse
import zipfile
import pathlib
import time
from fastapi.responses import HTMLResponse
from fastapi.exceptions import RequestValidationError
from fastapi import Request
import traceback

# App metadata for Swagger UI
app = FastAPI(
    title="S3 Upload API",
    description="API to upload files to an S3 bucket. Use `/upload` to send files. Swagger UI is available at /docs.",
    version="0.1.0",
)
logger = setup_logger()

# start time for uptime in /health
start_time = time.time()


# Middleware to log incoming requests and responses
@app.middleware("http")
async def log_requests(request: Request, call_next):
    logger.info(f"Incoming request: {request.method} {request.url}")
    start = time.time()
    try:
        response = await call_next(request)
    except Exception as exc:
        tb = traceback.format_exc()
        logger.error(f"Unhandled exception for {request.method} {request.url}: {exc}\n{tb}")
        raise
    duration = time.time() - start
    logger.info(f"Completed {request.method} {request.url} status={response.status_code} time={duration:.3f}s")
    return response


# Exception handlers to ensure errors are logged to upload.log
@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    logger.error(f"Validation error for {request.method} {request.url}: {exc.errors()}")
    return JSONResponse(status_code=422, content={"detail": exc.errors()})


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    logger.error(f"HTTPException for {request.method} {request.url}: status={exc.status_code} detail={exc.detail}")
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    tb = traceback.format_exc()
    logger.error(f"Unhandled exception for {request.method} {request.url}: {exc}\n{tb}")
    return JSONResponse(status_code=500, content={"detail": "Internal server error"})


@app.post('/upload')
async def upload(
    files: List[UploadFile] = File(...),
    key: Optional[str] = Form(None),
    bucket: Optional[str] = Form(None),
):
    """Upload endpoint. Accepts multipart/form-data with one or more `files` parts.

    Provide `files` as repeated multipart file parts (multiple files allowed).
    Optional form fields:
      - key: override filename for single-file upload, or a prefix for multi-file uploads
      - bucket: override bucket name (defaults to config.BUCKET_NAME)
    """
    bucket_to_use = bucket or BUCKET_NAME

    files_to_upload: List[UploadFile] = files

    # Validate bucket exists
    if not bucket_exists(bucket_to_use):
        raise HTTPException(status_code=400, detail=f"Bucket '{bucket_to_use}' does not exist or is not accessible")

    results = []
    for idx, up in enumerate(files_to_upload):
        # determine object key/name in S3
        original_name = up.filename
        if key and len(files_to_upload) == 1:
            object_key = key
        elif key and len(files_to_upload) > 1:
            # treat provided key as a prefix
            prefix = key.rstrip('/')
            object_key = f"{prefix}/{original_name}"
        else:
            object_key = original_name

        try:
            success = upload_fileobj(bucket_to_use, object_key, up.file)
            if not success:
                results.append({"filename": original_name, "object_key": object_key, "status": "failed"})
            else:
                results.append({"filename": original_name, "object_key": object_key, "status": "uploaded"})
        finally:
            # ensure each UploadFile is closed
            try:
                await up.close()
            except Exception:
                pass

    return {"bucket": bucket_to_use, "results": results}


@app.get("/health")
async def health():
    """Simple liveness endpoint."""
    uptime = int(time.time() - start_time)
    return {"status": "ok", "uptime_seconds": uptime}


@app.get("/ready")
async def ready():
    """Readiness endpoint. Verifies that the configured bucket exists and is accessible.

    Returns 200 when ready, 503 when not ready.
    """
    try:
        exists = bucket_exists(BUCKET_NAME)
    except Exception as e:
        logger.error(f"Readiness check failed: {e}")
        return JSONResponse({"status": "not ready", "reason": str(e)}, status_code=503)

    if exists:
        return {"status": "ready", "bucket": BUCKET_NAME}
    else:
        return JSONResponse({"status": "not ready", "bucket": BUCKET_NAME, "reason": "bucket not found or inaccessible"}, status_code=503)


@app.post('/upload-zip')
async def upload_zip(
    zip_file: UploadFile = File(...),
    prefix: Optional[str] = Form(None),
    bucket: Optional[str] = Form(None),
):
    """Accepts a ZIP archive and uploads its files to S3.

    - `zip_file`: binary ZIP archive
    - `prefix`: optional S3 key prefix to prepend to each file path inside the archive
    - `bucket`: optional bucket override
    """
    bucket_to_use = bucket or BUCKET_NAME

    if not bucket_exists(bucket_to_use):
        raise HTTPException(status_code=400, detail=f"Bucket '{bucket_to_use}' does not exist or is not accessible")

    try:
        # Ensure we're at the start of the uploaded file
        try:
            zip_file.file.seek(0)
        except Exception:
            pass

        with zipfile.ZipFile(zip_file.file) as z:
            results = []
            for member in z.infolist():
                if member.is_dir():
                    continue
                name = member.filename
                # sanitize: avoid absolute paths and parent traversal
                p = pathlib.Path(name)
                if p.is_absolute() or '..' in p.parts:
                    logger.warning(f"Skipping unsafe path inside zip: {name}")
                    results.append({"name": name, "status": "skipped", "reason": "unsafe path"})
                    continue

                object_key = f"{prefix.rstrip('/')}/{name}" if prefix else name
                try:
                    with z.open(member) as f:
                        success = upload_fileobj(bucket_to_use, object_key, f)
                        results.append({"name": name, "object_key": object_key, "status": "uploaded" if success else "failed"})
                except Exception as e:
                    logger.error(f"Error uploading {name} from zip: {e}")
                    results.append({"name": name, "status": "failed", "reason": str(e)})

        return {"bucket": bucket_to_use, "results": results}
    except zipfile.BadZipFile:
        raise HTTPException(status_code=400, detail="Bad ZIP file")



@app.get('/upload-ui', response_class=HTMLResponse)
async def upload_ui():
        """Serve a simple HTML upload page (single/multiple file support)."""
        html = '''
        <!doctype html>
        <html>
            <head>
                <meta charset="utf-8" />
                <title>S3 Upload UI</title>
            </head>
            <body>
                <h1>S3 Upload UI</h1>
                        <form id="uploadForm">
                            <label>Files: <input type="file" id="files" name="files" multiple></label>
                            <p>Or select a directory (Chrome/Edge/Firefox with directory support):</p>
                            <label>Directory: <input type="file" id="dir" name="dir" webkitdirectory directory multiple></label>
                            <p>Or upload a ZIP archive of a directory:</p>
                            <label>ZIP file: <input type="file" id="zipfile" name="zipfile" accept=".zip"></label>
                    <br/>
                    <label>Key (optional): <input type="text" id="key" name="key"></label>
                    <br/>
                    <label>Bucket (optional): <input type="text" id="bucket" name="bucket"></label>
                    <br/>
                    <button type="button" onclick="doUpload()">Upload</button>
                </form>
                <pre id="result"></pre>
                <script>
                        async function doUpload(){
                            const form = document.getElementById('uploadForm');
                            // prefer directory input if populated
                            let files = document.getElementById('dir').files;
                            if(!files.length){ files = document.getElementById('files').files; }
                            if(!files.length){ alert('Select at least one file or a directory'); return; }
                            const fd = new FormData();
                            for(const f of files){ fd.append('files', f, f.name); }
                    const key = document.getElementById('key').value;
                    const bucket = document.getElementById('bucket').value;
                    if(key) fd.append('key', key);
                    if(bucket) fd.append('bucket', bucket);
                    const res = await fetch('/upload', { method: 'POST', body: fd });
                    const text = await res.text();
                    document.getElementById('result').textContent = `Status: ${res.status}\n${text}`;
                }
                        async function doZipUpload(){
                            const z = document.getElementById('zipfile').files;
                            if(!z.length){ alert('Choose a ZIP file first'); return; }
                            const fd = new FormData();
                            fd.append('zip_file', z[0]);
                            const key = document.getElementById('key').value;
                            const bucket = document.getElementById('bucket').value;
                            if(key) fd.append('prefix', key);
                            if(bucket) fd.append('bucket', bucket);
                            const res = await fetch('/upload-zip', { method: 'POST', body: fd });
                            const text = await res.text();
                            document.getElementById('result').textContent = `Status: ${res.status}\n${text}`;
                        }
                </script>
            </body>
        </html>
        '''
        return HTMLResponse(content=html)
