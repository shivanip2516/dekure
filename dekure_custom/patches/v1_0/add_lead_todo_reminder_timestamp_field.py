import frappe


CUSTOM_FIELD = {
    "name": "User-custom_lead_todo_reminder_last_displayed",
    "dt": "User",
    "fieldname": "custom_lead_todo_reminder_last_displayed",
    "fieldtype": "Datetime",
    "label": "Lead ToDo Reminder Last Displayed",
    "hidden": 1,
    "read_only": 1,
    "no_copy": 1,
    "module": "Dekure Custom",
}


def execute():
    """Create or reconcile the reminder field through Frappe metadata APIs."""
    if frappe.db.exists("Custom Field", CUSTOM_FIELD["name"]):
        frappe.db.set_value(
            "Custom Field",
            CUSTOM_FIELD["name"],
            CUSTOM_FIELD,
            update_modified=False,
        )
    else:
        frappe.get_doc({"doctype": "Custom Field", **CUSTOM_FIELD}).insert(
            ignore_permissions=True
        )

    frappe.clear_cache(doctype="User")
