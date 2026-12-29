app_name = "dekure_custom"
app_title = "Dekure Custom"
app_publisher = "vigisolvo"
app_description = "Customizations for Dekure"
app_email = "shivani.panwar@vigisolvo.com"
app_license = "mit"

fixtures = [
    {"dt": "Custom Field", "filters": [["module", "=", "Dekure Custom"]]},
    {"dt": "Property Setter", "filters": [["module", "=", "Dekure Custom"]]},
    {"dt": "Custom Field", "filters": [["dt", "in", ["Quotation", "Delivery Note", "Sales Invoice", "Sales Order"]]]},
    {"dt": "Custom Field", "filters": [["name", "in", ["Brand-b_abbreviation", "Expense Claim-custom_pwa_expense_claim", "Expense Claim Detail-custom_attachment", "Compensatory Leave Request-custom_status", "Compensatory Leave Request-custom_leave_approver", "Compensatory Leave Request-custom_pwa_comp_off", "PWA Notification-custom_action_type", "PWA Notification-custom_resolved"]]]},
    {
        "dt": "Custom Field",
        "filters": [
            ["dt", "=", "Salary Slip"],
            ["fieldname", "in", ["custom_comp_off_days", "custom_paid_leave_days", "custom_weekoff_days", "custom_holiday_days"]]
        ]
    },
    {
        "dt": "Custom Field",
        "filters": [
            ["dt", "=", "Employee"],
            ["fieldname", "=", "attendance_approver"]
        ]
    },
    {
    "dt": "Custom Field",
    "filters": [
        ["dt", "=", "Employee Checkin"],
        ["fieldname", "=", "custom_selfie"]
    ]
    },
]
 

doc_events = {
    "Prospect": {
        "on_update": "dekure_custom.overrides.lead.update_prospect_lead_status",
    },
    "Opportunity": {
        "on_update": "dekure_custom.overrides.lead.update_prospect_opportunity_leads",
    },
    "Lead": {
        "before_insert": "dekure_custom.lead_customer.sanitize_existing_customer_links",
    },
    "*": {
        "on_update": "dekure_custom.notifications.resolve_actionable_notifications",
    },
    "Expense Claim": {
        "validate": "dekure_custom.api.validate_pwa_expense_claim_dates",
        "before_submit": "dekure_custom.api.prevent_pwa_employee_expense_claim_submission",
        "after_insert": "dekure_custom.api.link_pwa_expense_row_attachments",
        "on_update": "dekure_custom.api.link_pwa_expense_row_attachments",
    },
    "Quotation": {
        "validate": [
            "dekure_custom.bank_account.validate_print_bank_account",
            "dekure_custom.quotation_id.update_quotation_id_with_suffix",
        ],
        "on_update": "dekure_custom.events.quotation.update_lead_on_creation"
    },
    "Sales Order": {
        "validate": "dekure_custom.bank_account.validate_print_bank_account",
    },
    "Delivery Note": {
        "validate": "dekure_custom.bank_account.validate_print_bank_account",
		"on_submit": "dekure_custom.maintenance_lifecycle.on_delivery_note_submit",
		"on_cancel": "dekure_custom.maintenance_lifecycle.on_delivery_note_cancel",
    },
    "Sales Invoice": {
        "before_validate": "dekure_custom.serial_traceability.populate_sales_invoice_serials",
        "validate": [
            "dekure_custom.bank_account.validate_print_bank_account",
            "dekure_custom.maintenance_lifecycle.validate_replacement_invoice",
        ],
        "on_submit": "dekure_custom.maintenance_lifecycle.on_sales_invoice_submit",
        "on_cancel": "dekure_custom.maintenance_lifecycle.on_sales_invoice_cancel",
    },
    "Maintenance Schedule": {
        "before_validate": "dekure_custom.service_items.validate_service_fields",
    },
    "Maintenance Visit": {
        "before_validate": "dekure_custom.service_items.validate_service_fields",
    },
    "Purchase Order": {
        "validate": "dekure_custom.bank_account.validate_print_bank_account",
    },
    "Purchase Receipt": {
        "validate": "dekure_custom.purchase_references.validate_purchase_document",
    },
    "Purchase Invoice": {
        "validate": "dekure_custom.purchase_references.validate_purchase_document",
    },
    "Employee Checkin": {
        "validate": "dekure_custom.api.validate_checkin",
        "after_insert": "dekure_custom.attendance.process_pwa_punch_attendance",
    },
    "PWA Notification": {
        "before_insert": "dekure_custom.notifications.classify_pwa_notification",
    },
    "ToDo": {
        "validate": [
            "dekure_custom.overrides.crm_activities.set_todo_completion_timestamp",
            "dekure_custom.lead_task.validate_lead_task",
        ],
    },
    "Compensatory Leave Request": {
        "validate": "dekure_custom.comp_off.prepare_pwa_comp_off",
        "after_insert": "dekure_custom.comp_off.notify_pwa_comp_off_approver",
        "on_update": "dekure_custom.comp_off.notify_pwa_comp_off_status",
        "before_submit": "dekure_custom.comp_off.prevent_pwa_employee_comp_off_submission",
    },
    "Leave Application": {
        "validate": "dekure_custom.api.validate_leave_application_overlap",
        "before_submit": "dekure_custom.pwa_submission.prevent_employee_pwa_submission",
    },
    "Employee Advance": {
        "before_submit": "dekure_custom.pwa_submission.prevent_employee_pwa_submission",
    },
    "Attendance Request": {
        "before_submit": "dekure_custom.pwa_submission.prevent_employee_pwa_submission",
    },
    "Attendance": {
        "on_submit": "dekure_custom.auto_half_day_leave.apply_calculated_half_day_on_submit",
        "before_cancel": "dekure_custom.auto_half_day_leave.reverse_auto_adjustment_before_attendance_cancel",
    },
    "Salary Slip": {
        "validate": "dekure_custom.salary_slip.set_salary_slip_display_days",
    },
    "Shift Request": {
        "before_submit": "dekure_custom.pwa_submission.prevent_employee_pwa_submission",
    },
    "Shift Assignment": {
        "before_submit": "dekure_custom.pwa_submission.prevent_employee_pwa_submission",
    },
}

jinja = {
    "methods": [
        "dekure_custom.salary_slip.get_paid_leave_days",
        "dekure_custom.salary_slip.get_salary_slip_holiday_breakdown",
        "dekure_custom.bank_account.get_print_bank_details",
        "dekure_custom.purchase_references.get_print_purchase_references",
    ],
}

doctype_js = {
	"Maintenance Schedule": ["public/js/maintenance_schedule_serial.js", "public/js/service_item_fields.js"],
    "Lead": ["public/js/lead_customer.js", "public/js/lead_task.js"],
    "Employee Checkin": "public/js/employee_checkin.js",
    "Compensatory Leave Request": "public/js/compensatory_leave_request.js",
    "Quotation": "public/js/bank_account_selection.js",
	"Sales Order": [
		"public/js/optional_transaction_dates.js",
		"public/js/bank_account_selection.js",
		"public/js/service_item_fields.js",
		"public/js/replacement_delivery_note.js",
	],
    "Delivery Note": "public/js/bank_account_selection.js",
    "Sales Invoice": [
        "public/js/bank_account_selection.js",
        "public/js/service_item_fields.js",
		"public/js/credit_note_delivery_note.js",
    ],
    "Maintenance Visit": "public/js/service_item_fields.js",
    "Purchase Order": "public/js/bank_account_selection.js",
    "Purchase Receipt": ["public/js/bank_account_selection.js", "public/js/serial_batch_button.js"],
    "Purchase Invoice": ["public/js/bank_account_selection.js", "public/js/serial_batch_button.js"],
    "Stock Entry": "public/js/serial_batch_button.js",
    "Stock Reconciliation": "public/js/serial_batch_button.js",
}

doctype_list_js = {
    "Employee Checkin": "public/js/employee_checkin.js",
    "Lead": "public/js/lead_list.js",
}

page_js = {
    "print": "public/js/quotation_print.js",
}

override_whitelisted_methods = {
	"erpnext.crm.doctype.lead.lead.make_opportunity": "dekure_custom.lead_customer.make_opportunity_from_lead",
	"erpnext.crm.doctype.lead.lead.make_quotation": "dekure_custom.lead_customer.make_quotation_from_lead",
	"erpnext.crm.doctype.opportunity.opportunity.make_quotation": "dekure_custom.lead_customer.make_quotation_from_opportunity",
	"erpnext.selling.doctype.sales_order.sales_order.make_maintenance_schedule": "dekure_custom.maintenance_schedule.make_maintenance_schedule_from_sales_order",
	"erpnext.accounts.doctype.sales_invoice.sales_invoice.make_maintenance_schedule": "dekure_custom.maintenance_schedule.make_maintenance_schedule_from_sales_invoice",
	"erpnext.stock.doctype.delivery_note.delivery_note.make_sales_invoice": "dekure_custom.serial_traceability.make_sales_invoice_from_delivery_note",
	"erpnext.maintenance.doctype.maintenance_schedule.maintenance_schedule.make_maintenance_visit": "dekure_custom.maintenance_schedule.make_maintenance_visit_from_schedule",
    "crm.api.activities.get_activities": "dekure_custom.overrides.crm_activities.get_activities",
    "erpnext.crm.utils.get_open_activities": "dekure_custom.overrides.crm_activities.get_open_activities",
    "frappe.desk.reportview.export_query": "dekure_custom.expense_claim_export.export_query",
    "hrms.api.get_attendance_calendar_events": "dekure_custom.attendance.get_attendance_calendar_events",
    "hrms.api.get_leave_balance_map": "dekure_custom.leave_reservations.get_leave_balance_map",
    "hrms.hr.doctype.leave_application.leave_application.get_leave_balance_on": "dekure_custom.leave_reservations.get_leave_balance_on",
    "hrms.hr.doctype.leave_application.leave_application.get_leave_details": "dekure_custom.leave_reservations.get_leave_details",
    "hrms.hr.doctype.leave_application.leave_application.get_leave_metrics_and_details": "dekure_custom.leave_reservations.get_leave_metrics_and_details",
    "frappe.desk.query_report.run": "dekure_custom.overrides.stock_ledger_report.run",
    "hrms.api.get_doctype_fields": "dekure_custom.api.get_pwa_doctype_fields",
    "hrms.api.get_expense_claims": "dekure_custom.api.get_expense_claims_with_dates",
    "hrms.api.get_unread_notifications_count": "dekure_custom.notifications.get_active_unread_notifications_count",
}

after_request = ["dekure_custom.pwa_calendar.inject_attendance_calendar_script"]

override_doctype_class = {
	"Attendance Request": "dekure_custom.attendance_request.DekureAttendanceRequest",
	"Maintenance Schedule": "dekure_custom.maintenance_schedule.DekureMaintenanceSchedule",
	"Maintenance Visit": "dekure_custom.maintenance_visit.DekureMaintenanceVisit",
	"Sales Order": "dekure_custom.optional_transaction_dates.DekureSalesOrderDateMixin",
	"Purchase Order": "dekure_custom.optional_transaction_dates.DekurePurchaseOrderDateMixin",
}

extend_doctype_class = {
    "Expense Claim": "dekure_custom.notifications.ExpenseClaimNotificationCleanupMixin",
    "Shift Type": "dekure_custom.attendance.PWADraftAttendanceShiftMixin",
    "Report": ["dekure_custom.overrides.report.LeadNotesReportMixin", "dekure_custom.leave_reservations.LeaveBalanceReportMixin"],
    "Leave Application": [
        "dekure_custom.leave_reservations.LeaveReservationMixin",
        "dekure_custom.auto_half_day_leave.AutoHalfDayLeaveMixin",
    ],
    "Lead": "dekure_custom.overrides.lead.DraftQuotationStatusMixin",
}

after_install = "dekure_custom.setup.run_after_install"
after_migrate = "dekure_custom.setup.run_after_migrate"

# Apps
# ------------------

# required_apps = []

# Each item in the list will be shown as an app in the apps page
# add_to_apps_screen = [
# 	{
# 		"name": "dekure_custom",
# 		"logo": "/assets/dekure_custom/logo.png",
# 		"title": "Dekure Custom",
# 		"route": "/dekure_custom",
# 		"has_permission": "dekure_custom.api.permission.has_app_permission"
# 	}
# ]

# Includes in <head>
# ------------------

# include js, css files in header of desk.html
# app_include_css = "/assets/dekure_custom/css/dekure_custom.css"
# app_include_js = "/assets/dekure_custom/js/dekure_custom.js"
app_include_js = [
    "/assets/dekure_custom/js/expense_claim_notifications.js?v=20261211-1",
    "/assets/dekure_custom/js/lead_todo_reminders.js?v=20261204-5",
]
app_include_css = [
    "/assets/dekure_custom/css/lead_todo_reminders.css?v=20261202-4",
    "/assets/dekure_custom/css/grid_buttons.css?v=20261210-2",
]

# include js, css files in header of web template
# web_include_css = "/assets/dekure_custom/css/dekure_custom.css"
# web_include_js = "/assets/dekure_custom/js/dekure_custom.js"

# include custom scss in every website theme (without file extension ".scss")
# website_theme_scss = "dekure_custom/public/scss/website"

# include js, css files in header of web form
# webform_include_js = {"doctype": "public/js/doctype.js"}
# webform_include_css = {"doctype": "public/css/doctype.css"}

# include js in page
# page_js = {"page" : "public/js/file.js"}

# include js in doctype views
# doctype_list_js = {"doctype" : "public/js/doctype_list.js"}
# doctype_tree_js = {"doctype" : "public/js/doctype_tree.js"}
# doctype_calendar_js = {"doctype" : "public/js/doctype_calendar.js"}

# Svg Icons
# ------------------
# include app icons in desk
# app_include_icons = "dekure_custom/public/icons.svg"

# Home Pages
# ----------

# application home page (will override Website Settings)
# home_page = "login"

# website user home page (by Role)
# role_home_page = {
# 	"Role": "home_page"
# }

# Generators
# ----------

# automatically create page for each record of this doctype
# website_generators = ["Web Page"]

# automatically load and sync documents of this doctype from downstream apps
# importable_doctypes = [doctype_1]

# Jinja
# ----------

# add methods and filters to jinja environment
# jinja = {
# 	"methods": "dekure_custom.utils.jinja_methods",
# 	"filters": "dekure_custom.utils.jinja_filters"
# }

# Installation
# ------------

# before_install = "dekure_custom.install.before_install"
# after_install = "dekure_custom.install.after_install"

# Uninstallation
# ------------

# before_uninstall = "dekure_custom.uninstall.before_uninstall"
# after_uninstall = "dekure_custom.uninstall.after_uninstall"

# Integration Setup
# ------------------
# To set up dependencies/integrations with other apps
# Name of the app being installed is passed as an argument

# before_app_install = "dekure_custom.utils.before_app_install"
# after_app_install = "dekure_custom.utils.after_app_install"

# Integration Cleanup
# -------------------
# To clean up dependencies/integrations with other apps
# Name of the app being uninstalled is passed as an argument

# before_app_uninstall = "dekure_custom.utils.before_app_uninstall"
# after_app_uninstall = "dekure_custom.utils.after_app_uninstall"

# Build
# ------------------
# To hook into the build process

# after_build = "dekure_custom.build.after_build"

# Desk Notifications
# ------------------
# See frappe.core.notifications.get_notification_config

# notification_config = "dekure_custom.notifications.get_notification_config"

# Permissions
# -----------
# Permissions evaluated in scripted ways

# permission_query_conditions = {
# 	"Event": "frappe.desk.doctype.event.event.get_permission_query_conditions",
# }
#
# has_permission = {
# 	"Event": "frappe.desk.doctype.event.event.has_permission",
# }

# Document Events
# ---------------
# Hook on document methods and events

# doc_events = {
# 	"*": {
# 		"on_update": "method",
# 		"on_cancel": "method",
# 		"on_trash": "method"
# 	}
# }

# Scheduled Tasks
# ---------------

# scheduler_events = {
# 	"all": [
# 		"dekure_custom.tasks.all"
# 	],
# 	"daily": [
# 		"dekure_custom.tasks.daily"
# 	],
# 	"hourly": [
# 		"dekure_custom.tasks.hourly"
# 	],
# 	"weekly": [
# 		"dekure_custom.tasks.weekly"
# 	],
# 	"monthly": [
# 		"dekure_custom.tasks.monthly"
# 	],
# }

# Testing
# -------

# before_tests = "dekure_custom.install.before_tests"

# Extend DocType Class
# ------------------------------
#
# Specify custom mixins to extend the standard doctype controller.
# extend_doctype_class = {
# 	"Task": "dekure_custom.custom.task.CustomTaskMixin"
# }

# Overriding Methods
# ------------------------------
#
# override_whitelisted_methods = {
# 	"frappe.desk.doctype.event.event.get_events": "dekure_custom.event.get_events"
# }
#
# each overriding function accepts a `data` argument;
# generated from the base implementation of the doctype dashboard,
# along with any modifications made in other Frappe apps
# override_doctype_dashboards = {
# 	"Task": "dekure_custom.task.get_dashboard_data"
# }

# exempt linked doctypes from being automatically cancelled
#
# auto_cancel_exempted_doctypes = ["Auto Repeat"]

# Ignore links to specified DocTypes when deleting documents
# -----------------------------------------------------------

# ignore_links_on_delete = ["Communication", "ToDo"]

# Request Events
# ----------------
# before_request = ["dekure_custom.utils.before_request"]
# after_request = ["dekure_custom.utils.after_request"]

# Job Events
# ----------
# before_job = ["dekure_custom.utils.before_job"]
# after_job = ["dekure_custom.utils.after_job"]

# User Data Protection
# --------------------

# user_data_fields = [
# 	{
# 		"doctype": "{doctype_1}",
# 		"filter_by": "{filter_by}",
# 		"redact_fields": ["{field_1}", "{field_2}"],
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_2}",
# 		"filter_by": "{filter_by}",
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_3}",
# 		"strict": False,
# 	},
# 	{
# 		"doctype": "{doctype_4}"
# 	}
# ]

# Authentication and authorization
# --------------------------------

# auth_hooks = [
# 	"dekure_custom.auth.validate"
# ]

# Automatically update python controller files with type annotations for this app.
# export_python_type_annotations = True

# default_log_clearing_doctypes = {
# 	"Logging DocType Name": 30  # days to retain logs
# }

# Translation
# ------------
# List of apps whose translatable strings should be excluded from this app's translations.
# ignore_translatable_strings_from = []
