
from fastapi import APIRouter, Depends
from sqlalchemy import text

from auth import engine, get_current_user

router = APIRouter(prefix="/reports", tags=["Reports"])


# 1. File Activity Report
@router.get("/file-activity")
def file_activity_report(current_user=Depends(get_current_user)):

    with engine.begin() as conn:
        result = conn.execute(
            text("""
                SELECT
                    a.id,
                    a.action,
                    a.details,
                    a.file_id,
                    f.original_filename,
                    a.created_at
                FROM audit_logs a
                LEFT JOIN file_records f
                    ON a.file_id = f.id
                WHERE a.user_id = :user_id
                ORDER BY a.created_at DESC
            """),
            {"user_id": current_user["id"]}
        )

        return [dict(row) for row in result.mappings().all()]


# 2. Security Activity Report
@router.get("/security")
def security_report(current_user=Depends(get_current_user)):

    with engine.begin() as conn:
        result = conn.execute(
            text("""
                SELECT
                    id,
                    action,
                    details,
                    file_id,
                    status,
                    timestamp
                FROM activity_logs
                WHERE user_id = :user_id
                AND (
                    LOWER(status) IN ('failed', 'blocked', 'denied')
                    OR LOWER(details) LIKE '%failed%'
                    OR LOWER(details) LIKE '%blocked%'
                )
                ORDER BY timestamp DESC
            """),
            {"user_id": current_user["id"]}
        )

        return [dict(row) for row in result.mappings().all()]


# 3. Overall Reports Summary
@router.get("/summary")
def reports_summary(current_user=Depends(get_current_user)):

    user_id = current_user["id"]

    with engine.begin() as conn:

        uploads = conn.execute(
            text("""
                SELECT COUNT(*)
                FROM file_records
                WHERE owner_id = :user_id
            """),
            {"user_id": user_id}
        ).scalar()

        downloads = conn.execute(
            text("""
                SELECT COUNT(*)
                FROM activity_logs
                WHERE user_id = :user_id
                AND LOWER(action) LIKE '%download%'
            """),
            {"user_id": user_id}
        ).scalar()

        shares = conn.execute(
            text("""
                SELECT COUNT(*)
                FROM audit_logs
                WHERE user_id = :user_id
                AND LOWER(action) LIKE '%share%'
            """),
            {"user_id": user_id}
        ).scalar()

        successful = conn.execute(
            text("""
                SELECT COUNT(*)
                FROM activity_logs
                WHERE user_id = :user_id
                AND LOWER(status) = 'success'
            """),
            {"user_id": user_id}
        ).scalar()

        blocked = conn.execute(
            text("""
                SELECT COUNT(*)
                FROM activity_logs
                WHERE user_id = :user_id
                AND LOWER(status) IN ('failed', 'blocked', 'denied')
            """),
            {"user_id": user_id}
        ).scalar()

        return {
            "total_uploads": uploads,
            "total_downloads": downloads,
            "total_shares": shares,
            "successful_activities": successful,
            "blocked_activities": blocked
        }
