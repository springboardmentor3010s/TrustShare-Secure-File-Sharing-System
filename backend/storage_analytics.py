
from fastapi import APIRouter, Depends
from sqlalchemy import text

from auth import engine, get_current_user

router = APIRouter(
    prefix="/storage-analytics",
    tags=["Storage Analytics"]
)

# 1. STORAGE SUMMARY
@router.get("/summary")
def storage_summary(user=Depends(get_current_user)):

    with engine.connect() as conn:
        result = conn.execute(
            text("""
                SELECT
                    COUNT(*) AS total_files,
                    COALESCE(SUM(file_size), 0) AS total_storage
                FROM file_records
                WHERE owner_id = :user_id
            """),
            {"user_id": user["id"]}
        ).mappings().first()

    total_files = result["total_files"]
    total_storage = int(result["total_storage"])

    return {
        "total_files": total_files,
        "total_storage_bytes": total_storage,
        "total_storage_mb": round(total_storage / (1024 * 1024), 2),
        "total_storage_gb": round(total_storage / (1024 ** 3), 4)
    }

# 2. STORAGE BY FILE TYPE
@router.get("/by-type")
def storage_by_type(user=Depends(get_current_user)):

    with engine.connect() as conn:
        result = conn.execute(
            text("""
                SELECT
                    content_type,
                    COUNT(*) AS file_count,
                    COALESCE(SUM(file_size), 0) AS total_size
                FROM file_records
                WHERE owner_id = :user_id
                GROUP BY content_type
                ORDER BY total_size DESC
            """),
            {"user_id": user["id"]}
        ).mappings().all()

    return [
        {
            "file_type": row["content_type"],
            "file_count": row["file_count"],
            "total_size_bytes": int(row["total_size"]),
            "total_size_mb": round(
                int(row["total_size"]) / (1024 * 1024), 2
            )
        }
        for row in result
    ]

# 3. INDIVIDUAL FILE STORAGE DETAILS
@router.get("/files")
def storage_files(user=Depends(get_current_user)):

    with engine.connect() as conn:
        result = conn.execute(
            text("""
                SELECT
                    id,
                    original_filename,
                    content_type,
                    file_size,
                    uploaded_at
                FROM file_records
                WHERE owner_id = :user_id
                ORDER BY uploaded_at DESC
            """),
            {"user_id": user["id"]}
        ).mappings().all()

    return [
        {
            "file_id": row["id"],
            "filename": row["original_filename"],
            "file_type": row["content_type"],
            "size_bytes": row["file_size"],
            "size_mb": round(
                (row["file_size"] or 0) / (1024 * 1024), 2
            ),
            "uploaded_at": row["uploaded_at"]
        }
        for row in result
    ]