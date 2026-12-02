import frappe
from frappe.utils import add_to_date, get_datetime, getdate, now_datetime, nowdate


REMINDER_DATE_FIELD = "custom_lead_todo_reminder_date"
REMINDER_LAST_DISPLAYED_FIELD = "custom_lead_todo_reminder_last_displayed"
REMINDER_INTERVAL_MINUTES = 180


@frappe.whitelist()
def get_due_lead_todo_reminders():
    """Return pending Lead ToDos when the rolling reminder interval has elapsed."""
    user = frappe.session.user
    if user == "Guest":
        return []

    today = getdate(nowdate())
    current_time = now_datetime()
    threshold = add_to_date(current_time, minutes=-REMINDER_INTERVAL_MINUTES)
    last_displayed_date = frappe.db.get_value("User", user, REMINDER_DATE_FIELD)
    last_displayed_date = getdate(last_displayed_date) if last_displayed_date else None
    last_displayed = frappe.db.get_value("User", user, REMINDER_LAST_DISPLAYED_FIELD)
    if (
        last_displayed_date == today
        and last_displayed
        and get_datetime(last_displayed) > threshold
    ):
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

    # Claim the display interval atomically so simultaneous browser tabs cannot
    # both receive the same reminder before either request commits.
    frappe.db.sql(
        """
        UPDATE `tabUser`
        SET `custom_lead_todo_reminder_last_displayed` = %s,
            `custom_lead_todo_reminder_date` = %s
        WHERE `name` = %s
          AND (
              `custom_lead_todo_reminder_last_displayed` IS NULL
              OR `custom_lead_todo_reminder_last_displayed` <= %s
              OR `custom_lead_todo_reminder_date` IS NULL
              OR `custom_lead_todo_reminder_date` <> %s
          )
        """,
        (current_time, today, user, threshold, today),
    )
    claimed = frappe.db.sql("SELECT ROW_COUNT()", as_dict=False)[0][0]
    if claimed != 1:
        return []

    return reminders
