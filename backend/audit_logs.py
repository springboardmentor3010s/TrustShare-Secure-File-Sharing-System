
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import text

from auth import engine, get_current_user, require_roles

router = APIRouter(tags=["Audit Logs"])


def _build_log_filters(
    user_id,
    action,
    start_date,
    end_date,
    user_column,
    action_column,
    date_column
):
    conditions = ["1 = 1"]
    params = {}

    if user_id is not None:
        conditions.append(f"{user_column} = :user_id")
        params["user_id"] = user_id

    if action:
        conditions.append(f"{action_column} ILIKE :action")
        params["action"] = f"%{action.strip()}%"

    if start_date is not None:
        conditions.append(f"CAST({date_column} AS DATE) >= :start_date")
        params["start_date"] = start_date

    if end_date is not None:
        conditions.append(f"CAST({date_column} AS DATE) <= :end_date")
        params["end_date"] = end_date

    return " AND ".join(conditions), params


def _validate_date_range(start_date, end_date):
    if start_date and end_date and start_date > end_date:
        raise HTTPException(
            status_code=400,
            detail="start_date must be on or before end_date"
        )


def create_audit_log(
    conn,
    user_id,
    action,
    details=None,
    file_id=None
):
    conn.execute(
        text("""
            INSERT INTO audit_logs
            (user_id, action, details, file_id, created_at)
            VALUES
            (:user_id, :action, :details, :file_id, CURRENT_TIMESTAMP)
        """),
        {
            "user_id": user_id,
            "action": action,
            "details": details,
            "file_id": file_id
        }
    )


@router.get("/audit-logs")
def get_audit_logs(current_user=Depends(get_current_user)):

    with engine.begin() as conn:
        result = conn.execute(
            text("""
                SELECT id, user_id, action, details,
                       file_id, created_at
                FROM audit_logs
                WHERE user_id = :user_id
                ORDER BY created_at DESC
            """),
            {"user_id": current_user["id"]}
        )

        return [dict(row) for row in result.mappings().all()]


@router.get("/admin/audit-logs")
def get_global_audit_logs(
    user_id: int | None = Query(default=None, ge=1),
    action: str | None = Query(default=None, max_length=100),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user=Depends(require_roles("admin"))
):
    _validate_date_range(start_date, end_date)
    if action is not None:
        action = action.strip()
        if not action:
            action = None

    where, params = _build_log_filters(
        user_id,
        action,
        start_date,
        end_date,
        "a.user_id",
        "a.action",
        "a.created_at"
    )
    query_params = {**params, "limit": limit, "offset": offset}

    with engine.connect() as conn:
        total = conn.execute(
            text(f"""
                SELECT COUNT(*)
                FROM audit_logs a
                WHERE {where}
            """),
            params
        ).scalar_one()

        records = conn.execute(
            text(f"""
                SELECT
                    a.id,
                    a.user_id,
                    u.name AS user_name,
                    u.email AS user_email,
                    a.action,
                    a.created_at AS timestamp,
                    a.details,
                    a.file_id,
                    CASE
                        WHEN a.action ILIKE 'SUSPICIOUS_%' THEN 'alert'
                        WHEN a.details ILIKE '%status: failed%'
                            OR a.details ILIKE '%status: blocked%'
                            OR a.details ILIKE '%status: denied%'
                            THEN 'failed'
                        WHEN a.details ILIKE '%status: success%' THEN 'success'
                        ELSE 'recorded'
                    END AS status
                FROM audit_logs a
                LEFT JOIN users u ON u.id = a.user_id
                WHERE {where}
                ORDER BY a.created_at DESC, a.id DESC
                LIMIT :limit OFFSET :offset
            """),
            query_params
        ).mappings().all()

    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "logs": [dict(record) for record in records]
    }


@router.get("/admin/security-alerts")
def get_global_security_alerts(
    user_id: int | None = Query(default=None, ge=1),
    action: str | None = Query(default=None, max_length=100),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user=Depends(require_roles("admin"))
):
    _validate_date_range(start_date, end_date)
    if action is not None:
        action = action.strip()
        if not action:
            action = None

    alert_where, alert_params = _build_log_filters(
        user_id,
        action,
        start_date,
        end_date,
        "a.user_id",
        "a.action",
        "a.created_at"
    )
    event_where, event_params = _build_log_filters(
        user_id,
        action,
        start_date,
        end_date,
        "l.user_id",
        "l.action",
        "l.timestamp"
    )
    notification_where, notification_params = _build_log_filters(
        user_id,
        None,
        start_date,
        end_date,
        "n.user_id",
        "n.notification_type",
        "n.created_at"
    )

    with engine.connect() as conn:
        alerts = conn.execute(
            text(f"""
                SELECT
                    a.id,
                    a.user_id,
                    u.name AS user_name,
                    u.email AS user_email,
                    a.action,
                    a.created_at AS timestamp,
                    a.details,
                    'alert' AS status
                FROM audit_logs a
                LEFT JOIN users u ON u.id = a.user_id
                WHERE a.action ILIKE 'SUSPICIOUS_%'
                AND {alert_where}
                ORDER BY a.created_at DESC, a.id DESC
                LIMIT :limit OFFSET :offset
            """),
            {**alert_params, "limit": limit, "offset": offset}
        ).mappings().all()

        events = conn.execute(
            text(f"""
                SELECT
                    l.id,
                    l.user_id,
                    u.name AS user_name,
                    u.email AS user_email,
                    l.action,
                    l.timestamp,
                    l.details,
                    l.status,
                    l.file_id
                FROM activity_logs l
                LEFT JOIN users u ON u.id = l.user_id
                WHERE (
                    LOWER(COALESCE(l.status, '')) IN ('failed', 'blocked', 'denied')
                    OR LOWER(COALESCE(l.action, '')) LIKE '%unauthorized%'
                )
                AND LOWER(COALESCE(l.action, '')) NOT LIKE 'suspicious_%'
                AND {event_where}
                ORDER BY l.timestamp DESC, l.id DESC
                LIMIT :limit OFFSET :offset
            """),
            {**event_params, "limit": limit, "offset": offset}
        ).mappings().all()

        notifications = conn.execute(
            text(f"""
                SELECT
                    n.id,
                    n.user_id,
                    u.name AS user_name,
                    u.email AS user_email,
                    n.message,
                    n.is_read,
                    n.created_at AS timestamp,
                    CASE WHEN n.is_read THEN 'read' ELSE 'unread' END AS status
                FROM notifications n
                LEFT JOIN users u ON u.id = n.user_id
                WHERE n.notification_type = 'security_alert'
                AND {notification_where}
                ORDER BY n.created_at DESC, n.id DESC
                LIMIT :limit OFFSET :offset
            """),
            {**notification_params, "limit": limit, "offset": offset}
        ).mappings().all()

    return {
        "alerts": [dict(record) for record in alerts],
        "events": [dict(record) for record in events],
        "notifications": [dict(record) for record in notifications]
    }
