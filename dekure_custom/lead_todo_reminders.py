import frappe
from uuid import uuid4

from frappe.utils import add_to_date, get_datetime, getdate, now_datetime, nowdate


REMINDER_DATE_FIELD = "custom_lead_todo_reminder_date"
REMINDER_LAST_DISPLAYED_FIELD = "custom_lead_todo_reminder_last_displayed"
REMINDER_CLAIM_TOKEN_FIELD = "custom_lead_todo_reminder_claim_token"
REMINDER_CLAIM_EXPIRES_FIELD = "custom_lead_todo_reminder_claim_expires"
REMINDER_INTERVAL_MINUTES = 180
REMINDER_CLAIM_MINUTES = 2


def _reminder_is_due(last_displayed_date, last_displayed, today, current_time):
    """Return whether the rolling reminder interval has elapsed."""
    return not (
        last_displayed_date == today
        and last_displayed
        and get_datetime(last_displayed) > add_to_date(current_time, minutes=-REMINDER_INTERVAL_MINUTES)
    )


def _reminder_schema_available():
    """Verify reminder fields are both in User metadata and in tabUser."""
    required_fields = (
        REMINDER_DATE_FIELD,
        REMINDER_LAST_DISPLAYED_FIELD,
        REMINDER_CLAIM_TOKEN_FIELD,
        REMINDER_CLAIM_EXPIRES_FIELD,
    )
    try:
        meta = frappe.get_meta("User", cached=False)
        missing_metadata = [field for field in required_fields if not meta.get_field(field)]
        missing_columns = [field for field in required_fields if not frappe.db.has_column("User", field)]
    except Exception:
        # Connection and other unexpected database errors must remain visible.
        frappe.log_error(
            frappe.get_traceback(),
            "Lead reminder schema check failed",
        )
        raise

    if missing_metadata or missing_columns:
        frappe.log_error(
            "Lead reminder schema is incomplete. "
            f"Missing User metadata fields: {', '.join(missing_metadata) or 'none'}. "
            f"Missing tabUser columns: {', '.join(missing_columns) or 'none'}. "
            "Run the dekure_custom migration to synchronize the Custom Field fixture.",
            "Lead reminder schema missing",
        )
        return False

    return True


@frappe.whitelist()
def get_due_lead_todo_reminders():
    """Return pending Lead ToDos when the rolling reminder interval has elapsed."""
    user = frappe.session.user
    if user == "Guest":
        return []
    if not _reminder_schema_available():
        return []

    today = getdate(nowdate())
    current_time = now_datetime()
    threshold = add_to_date(current_time, minutes=-REMINDER_INTERVAL_MINUTES)
    last_displayed_date = frappe.db.get_value("User", user, REMINDER_DATE_FIELD)
    last_displayed_date = getdate(last_displayed_date) if last_displayed_date else None
    last_displayed = frappe.db.get_value("User", user, REMINDER_LAST_DISPLAYED_FIELD)
    if not _reminder_is_due(last_displayed_date, last_displayed, today, current_time):
        return []

    todos = frappe.get_list(
        "ToDo",
        filters={
            "allocated_to": user,
            "reference_type": "Lead",
            "status": "Open",
            "date": ["<=", today],
        },
        fields=["name", "description", "date", "status", "allocated_to", "reference_name"],
        order_by="date asc, creation asc",
    )
    if not todos:
        return []

    lead_names = list({todo.reference_name for todo in todos if todo.reference_name})
    leads = frappe.get_list(
        "Lead",
        filters={"name": ["in", lead_names]},
        fields=["name", "lead_name", "company_name"],
    )
    lead_by_name = {lead.name: lead for lead in leads}

    reminders = []
    for todo in todos:
        lead = lead_by_name.get(todo.reference_name)
        if not lead or not frappe.has_permission("Lead", "read", lead.name):
            continue

        reminders.append(
            {
                "todo": todo.name,
                "lead_id": lead.name,
                "lead_name": lead.lead_name or lead.company_name or lead.name,
                "description": todo.description or "",
                "due_date": todo.date,
                "status": todo.status,
                "allocated_to": todo.allocated_to,
            }
        )

    if not reminders:
        return []

    claim_token = str(uuid4())
    claim_expires = add_to_date(current_time, minutes=REMINDER_CLAIM_MINUTES)

    # Reserve the response briefly so simultaneous browser tabs cannot both
    # receive it. This is not the display timestamp; the client acknowledges
    # the popup after it has actually been shown.
    frappe.db.sql(
        """
        UPDATE `tabUser`
        SET `custom_lead_todo_reminder_claim_token` = %s,
            `custom_lead_todo_reminder_claim_expires` = %s
        WHERE `name` = %s
          AND (
              `custom_lead_todo_reminder_claim_expires` IS NULL
              OR `custom_lead_todo_reminder_claim_expires` <= %s
          )
          AND (
              `custom_lead_todo_reminder_last_displayed` IS NULL
              OR `custom_lead_todo_reminder_date` IS NULL
              OR `custom_lead_todo_reminder_date` <> %s
              OR `custom_lead_todo_reminder_last_displayed` <= %s
          )
        """,
        (claim_token, claim_expires, user, current_time, today, threshold),
    )
    claimed = frappe.db.sql("SELECT ROW_COUNT()", as_dict=False)[0][0]
    if claimed != 1:
        return []

    for reminder in reminders:
        reminder["claim_token"] = claim_token

    return reminders


@frappe.whitelist()
def record_lead_todo_reminder_displayed(claim_token=None):
    """Persist the timestamp only after a valid claimed dialog is displayed."""
    user = frappe.session.user
    if user == "Guest" or not claim_token:
        return False
    if not _reminder_schema_available():
        return False

    current_time = now_datetime()
    today = getdate(nowdate())
    frappe.db.sql(
        """
        UPDATE `tabUser`
        SET `custom_lead_todo_reminder_last_displayed` = %s,
            `custom_lead_todo_reminder_date` = %s,
            `custom_lead_todo_reminder_claim_token` = NULL,
            `custom_lead_todo_reminder_claim_expires` = NULL
        WHERE `name` = %s
          AND `custom_lead_todo_reminder_claim_token` = %s
          AND `custom_lead_todo_reminder_claim_expires` > %s
        """,
        (current_time, today, user, claim_token, current_time),
    )
    return frappe.db.sql("SELECT ROW_COUNT()", as_dict=False)[0][0] == 1
