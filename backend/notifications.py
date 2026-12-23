
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text

from auth import engine, get_current_user

router = APIRouter(
    prefix="/notifications",
    tags=["Notifications"]
)


# ==========================================
# CREATE NOTIFICATION FUNCTION
# ==========================================

def create_notification(
    conn,
    user_id,
    message,
    notification_type="info",
    actor_id=None,
    file_id=None
):

    conn.execute(
        text("""
            INSERT INTO notifications (
                user_id,
                actor_id,
                file_id,
                message,
                notification_type,
                is_read
            )
            VALUES (
                :user_id,
                :actor_id,
                :file_id,
                :message,
                :notification_type,
                FALSE
            )
        """),
        {
            "user_id": user_id,
            "actor_id": actor_id,
            "file_id": file_id,
            "message": message,
            "notification_type": notification_type
        }
    )


# ==========================================
# GET ALL NOTIFICATIONS
# ==========================================

@router.get("/")
def get_notifications(
    user=Depends(get_current_user)
):

    with engine.connect() as conn:

        result = conn.execute(
            text("""
                SELECT
                    id,
                    actor_id,
                    file_id,
                    message,
                    notification_type,
                    is_read,
                    created_at
                FROM notifications
                WHERE user_id = :user_id
                ORDER BY created_at DESC
            """),
            {
                "user_id": user["id"]
            }
        )

        notifications = [
            dict(row)
            for row in result.mappings().all()
        ]

    return notifications


# ==========================================
# GET UNREAD NOTIFICATION COUNT
# ==========================================

@router.get("/unread-count")
def unread_count(
    user=Depends(get_current_user)
):

    with engine.connect() as conn:

        count = conn.execute(
            text("""
                SELECT COUNT(*)
                FROM notifications
                WHERE user_id = :user_id
                AND is_read = FALSE
            """),
            {
                "user_id": user["id"]
            }
        ).scalar_one()

    return {
        "unread_count": count
    }


# ==========================================
# MARK NOTIFICATION AS READ
# ==========================================

@router.patch("/{notification_id}/read")
def mark_notification_read(
    notification_id: int,
    user=Depends(get_current_user)
):

    with engine.begin() as conn:

        result = conn.execute(
            text("""
                UPDATE notifications
                SET is_read = TRUE
                WHERE id = :notification_id
                AND user_id = :user_id
                RETURNING id
            """),
            {
                "notification_id": notification_id,
                "user_id": user["id"]
            }
        )

        notification = result.fetchone()

        if notification is None:

            raise HTTPException(
                status_code=404,
                detail="Notification not found"
            )

    return {
        "message": "Notification marked as read",
        "notification_id": notification_id
    }


# ==========================================
# MARK ALL NOTIFICATIONS AS READ
# ==========================================

@router.patch("/read-all")
def mark_all_read(
    user=Depends(get_current_user)
):

    with engine.begin() as conn:

        result = conn.execute(
            text("""
                UPDATE notifications
                SET is_read = TRUE
                WHERE user_id = :user_id
                AND is_read = FALSE
            """),
            {
                "user_id": user["id"]
            }
        )

        updated_count = result.rowcount

    return {
        "message": "All notifications marked as read",
        "updated_count": updated_count
    }


print("TrustShare Notifications API loaded!")
