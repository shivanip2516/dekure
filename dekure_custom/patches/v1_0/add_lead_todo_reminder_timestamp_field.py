import frappe


CUSTOM_FIELDS = (
    {
        "name": "User-custom_lead_todo_reminder_last_displayed",
        "dt": "User",
        "fieldname": "custom_lead_todo_reminder_last_displayed",
        "fieldtype": "Datetime",
        "label": "Lead ToDo Reminder Last Displayed",
        "hidden": 1,
        "read_only": 1,
        "no_copy": 1,
        "module": "Dekure Custom",
    },
    {
        "name": "User-custom_lead_todo_reminder_claim_token",
        "dt": "User",
        "fieldname": "custom_lead_todo_reminder_claim_token",
        "fieldtype": "Data",
        "label": "Lead ToDo Reminder Claim Token",
        "hidden": 1,
        "read_only": 1,
        "no_copy": 1,
        "module": "Dekure Custom",
    },
    {
        "name": "User-custom_lead_todo_reminder_claim_expires",
        "dt": "User",
        "fieldname": "custom_lead_todo_reminder_claim_expires",
        "fieldtype": "Datetime",
        "label": "Lead ToDo Reminder Claim Expires",
        "hidden": 1,
        "read_only": 1,
        "no_copy": 1,
        "module": "Dekure Custom",
    },
)


def execute():
    """Create or reconcile the reminder field through Frappe metadata APIs."""
    for custom_field in CUSTOM_FIELDS:
        if frappe.db.exists("Custom Field", custom_field["name"]):
            frappe.db.set_value(
                "Custom Field",
                custom_field["name"],
                custom_field,
                update_modified=False,
            )
        else:
            frappe.get_doc({"doctype": "Custom Field", **custom_field}).insert(
                ignore_permissions=True
            )

    frappe.clear_cache(doctype="User")
