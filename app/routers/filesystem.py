from __future__ import annotations

import os
import shutil
import string
import uuid
from pathlib import Path
from pathlib import PurePosixPath
from typing import Optional

from fastapi import APIRouter, File, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field


router = APIRouter(prefix="/filesystem", tags=["filesystem"])


class DirectoryEntry(BaseModel):
    name: str
    path: str


class DirectoryListingResponse(BaseModel):
    current_path: str
    directories: list[DirectoryEntry] = Field(default_factory=list)
    parent_path: Optional[str] = None
    roots: list[DirectoryEntry] = Field(default_factory=list)


class DirectoryUploadResponse(BaseModel):
    display_path: str
    file_count: int
    source_path: str
    total_bytes: int
    upload_id: str


@router.get("/directories", response_model=DirectoryListingResponse)
def list_directories(path: Optional[str] = Query(None, min_length=1)) -> DirectoryListingResponse:
    current_path = _browse_path(path)

    if not current_path.exists():
        raise HTTPException(status_code=404, detail=f"Directory does not exist: {current_path}")

    if not current_path.is_dir():
        raise HTTPException(status_code=400, detail=f"Path is not a directory: {current_path}")

    try:
        directories = sorted(
            (
                DirectoryEntry(name=child.name, path=str(child.resolve()))
                for child in current_path.iterdir()
                if _is_readable_directory(child)
            ),
            key=lambda item: item.name.lower(),
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=f"Permission denied: {current_path}") from exc
    except OSError as exc:
        raise HTTPException(status_code=400, detail=f"Unable to read directory: {current_path}") from exc

    return DirectoryListingResponse(
        current_path=str(current_path.resolve()),
        directories=directories,
        parent_path=_parent_path(current_path),
        roots=_directory_roots(),
    )


@router.post("/uploads/directory", response_model=DirectoryUploadResponse)
async def upload_directory(files: list[UploadFile] = File(...)) -> DirectoryUploadResponse:
    if not files:
        raise HTTPException(status_code=400, detail="No files were uploaded.")

    upload_id = uuid.uuid4().hex[:12]
    upload_root = _upload_root(upload_id)
    relative_paths: list[Path] = []
    file_count = 0
    total_bytes = 0

    try:
        upload_root.mkdir(parents=True, exist_ok=False)

        for uploaded_file in files:
            relative_path = _safe_upload_relative_path(uploaded_file.filename)
            destination = upload_root / relative_path
            destination.parent.mkdir(parents=True, exist_ok=True)

            try:
                with destination.open("wb") as handle:
                    while chunk := await uploaded_file.read(1024 * 1024):
                        total_bytes += len(chunk)
                        handle.write(chunk)
            finally:
                await uploaded_file.close()

            relative_paths.append(relative_path)
            file_count += 1
    except HTTPException:
        shutil.rmtree(upload_root, ignore_errors=True)
        raise
    except OSError as exc:
        shutil.rmtree(upload_root, ignore_errors=True)
        raise HTTPException(status_code=400, detail=f"Unable to save uploaded folder: {exc}") from exc

    if file_count == 0:
        shutil.rmtree(upload_root, ignore_errors=True)
        raise HTTPException(status_code=400, detail="No files were uploaded.")

    source_path = _uploaded_source_path(upload_root, relative_paths)

    return DirectoryUploadResponse(
        display_path=_display_upload_path(relative_paths),
        file_count=file_count,
        source_path=str(source_path.resolve()),
        total_bytes=total_bytes,
        upload_id=upload_id,
    )


def _browse_path(path: Optional[str]) -> Path:
    if path:
        return Path(path).expanduser().resolve()

    roots = _directory_roots()
    if roots:
        return Path(roots[0].path).resolve()

    return Path.cwd().resolve()


def _parent_path(path: Path) -> Optional[str]:
    resolved = path.resolve()
    parent = resolved.parent

    if parent == resolved:
        return None

    return str(parent)


def _directory_roots() -> list[DirectoryEntry]:
    configured_roots = os.getenv("MMIS_BROWSE_ROOTS", "")
    configured_candidates = [Path(raw.strip()).expanduser() for raw in configured_roots.split(",") if raw.strip()]

    if configured_candidates:
        candidates = configured_candidates
    else:
        candidates: list[Path] = [Path.cwd(), Path.home()]

        if os.name == "nt":
            candidates.extend(Path(f"{drive}:\\") for drive in string.ascii_uppercase if Path(f"{drive}:\\").exists())
        else:
            candidates.append(Path("/"))

    roots: list[DirectoryEntry] = []
    seen: set[str] = set()

    for candidate in candidates:
        try:
            resolved = candidate.resolve()
        except OSError:
            continue

        key = str(resolved).casefold()
        if key in seen or not resolved.exists() or not resolved.is_dir():
            continue

        seen.add(key)
        roots.append(DirectoryEntry(name=_root_name(resolved), path=str(resolved)))

    return roots


def _root_name(path: Path) -> str:
    if str(path).replace("\\", "/").rstrip("/") == "/sources":
        return "Local legacy code"

    if path == Path.cwd().resolve():
        return "Backend app"

    if path == Path.home().resolve():
        return "Home"

    return str(path)


def _is_readable_directory(path: Path) -> bool:
    try:
        return path.is_dir()
    except OSError:
        return False


def _upload_root(upload_id: str) -> Path:
    workspace_root = Path(os.getenv("MMIS_WORKSPACE_ROOT", "workspace"))

    if not workspace_root.is_absolute():
        workspace_root = Path.cwd() / workspace_root

    return workspace_root / "local_uploads" / upload_id


def _safe_upload_relative_path(filename: Optional[str]) -> Path:
    raw = (filename or "uploaded_file").replace("\\", "/")
    posix_path = PurePosixPath(raw)

    if posix_path.is_absolute():
        raise HTTPException(status_code=400, detail=f"Absolute upload paths are not allowed: {filename}")

    parts = [part for part in posix_path.parts if part not in {"", "."}]

    if not parts or any(part == ".." for part in parts):
        raise HTTPException(status_code=400, detail=f"Unsafe upload path: {filename}")

    return Path(*parts)


def _uploaded_source_path(upload_root: Path, relative_paths: list[Path]) -> Path:
    first_parts = {path.parts[0] for path in relative_paths if path.parts}

    if len(first_parts) == 1:
        candidate = upload_root / next(iter(first_parts))
        if candidate.is_dir():
            return candidate

    return upload_root


def _display_upload_path(relative_paths: list[Path]) -> str:
    first_parts = {path.parts[0] for path in relative_paths if path.parts}

    if len(first_parts) == 1:
        return next(iter(first_parts))

    return "uploaded folder"
