from datetime import datetime, timedelta

import math
import requests

import frappe
from frappe import _
from frappe.query_builder import Order
from frappe.utils import (
    add_days,
    cint,
    flt,
    formatdate,
    get_datetime,
    get_time,
    get_url,
    getdate,
    now_datetime,
    nowdate,
)


MISSED_CHECKIN = "Missed Check-in"
MISSED_CHECKOUT = "Missed Check-out"
PENDING = "Pending Approval"
VISIT_PLANNED = "Planned"
VISIT_IN_PROGRESS = "In Progress"
VISIT_COMPLETED = "Completed"
VISIT_CANCELLED = "Cancelled"
VISIT_DOCTYPE = "Visit"
VISIT_CUSTOMER_NOT_CONVERTED = "Not Converted Yet"
VISIT_REVERSE_GEOCODE_URL = "https://nominatim.openstreetmap.org/reverse"
VISIT_OVERPASS_URL = "https://overpass-api.de/api/interpreter"
VISIT_REVERSE_GEOCODE_TIMEOUT = 3
VISIT_NEARBY_ADDRESS_RADIUS_METERS = 800
VISIT_MAX_PAGE_LENGTH = 100
PWA_EXPENSE_DATE_WINDOW_DAYS = 3
PWA_EXPENSE_ATTACHMENT_FIELD = "custom_attachment"
PWA_EXPENSE_MARKER_FIELD = "custom_pwa_expense_claim"


def validate_leave_application_overlap(doc, method=None):
    if not doc.employee or not doc.from_date or not doc.to_date:
        return

    attendance_date = getdate(doc.from_date)
    end_date = getdate(doc.to_date)
    while attendance_date <= end_date:
        from dekure_custom.auto_half_day_leave import get_active_leave_application

        existing = get_active_leave_application(
            doc.employee, attendance_date, exclude=doc.name
        )
        if existing:
            frappe.throw(
                _(
                    "A Leave Application {0} already exists for {1}. Please review the existing application before creating a new request."
                ).format(existing.name, formatdate(attendance_date))
            )
        attendance_date = add_days(attendance_date, 1)


@frappe.whitelist()
def get_expense_claims_with_dates(employee, approver_id=None, for_approval=False, limit=None):
    """Extend the standard PWA claim response with batched child expense dates."""
    from hrms.api import get_expense_claims

    claims = get_expense_claims(employee, approver_id, for_approval, limit)
    claim_names = [claim.name for claim in claims]
    if not claim_names:
        return claims

    expense_dates = frappe.get_all(
        "Expense Claim Detail",
        filters={"parent": ["in", claim_names], "expense_date": ["is", "set"]},
        fields=["parent", "expense_date"],
        order_by="expense_date asc",
    )
    dates_by_claim = {}
    for row in expense_dates:
        dates_by_claim.setdefault(row.parent, []).append(row.expense_date)

    for claim in claims:
        dates = dates_by_claim.get(claim.name, [])
        claim["expense_date_from"] = dates[0] if dates else None
        claim["expense_date_to"] = dates[-1] if dates else None

    return claims


@frappe.whitelist()
def get_pwa_doctype_fields(doctype: str) -> list[dict]:
    """Return HRMS PWA field metadata with Dekure Expense Claim extensions."""
    from hrms.api import SUPPORTED_FIELD_TYPES

    fields = []
    supported_fieldtypes = set(SUPPORTED_FIELD_TYPES)

    if doctype == "Expense Claim Detail":
        supported_fieldtypes.add("Attach")

    for field in frappe.get_meta(doctype).fields:
        if field.fieldname == "amended_from":
            continue

        if field.fieldtype not in supported_fieldtypes:
            continue

        field_dict = field.as_dict()
        if doctype == "Expense Claim Detail" and field.fieldname == "expense_date":
            field_dict.update(_get_pwa_expense_date_limits())

        fields.append(field_dict)

    return fields


@frappe.whitelist()
def upload_pwa_expense_row_attachment(content: str, filename: str):
    """Upload a private file for a PWA expense row before the parent claim exists."""
    _current_employee()
    file_doc = frappe.get_doc(
        {
            "doctype": "File",
            "file_name": filename,
            "content": content,
            "decode": True,
            "folder": "Home",
            "is_private": 1,
        }
    )
    file_doc.insert(ignore_permissions=True)

    return {
        "name": file_doc.name,
        "file_name": file_doc.file_name,
        "file_url": file_doc.file_url,
        "is_private": file_doc.is_private,
    }


def validate_pwa_expense_claim_dates(doc, method=None):
    min_date = _get_pwa_min_expense_date()
    today = getdate(nowdate())
    previous = None if doc.is_new() else doc.get_doc_before_save()
    previous_rows = {
        row.name: row for row in ((previous.get("expenses") or []) if previous else [])
    }

    for index, row in enumerate(doc.get("expenses") or [], start=1):
        if not row.get("expense_date"):
            continue

        previous_row = previous_rows.get(row.name)
        if previous_row and getdate(previous_row.expense_date) == getdate(row.expense_date):
            continue

        expense_date = getdate(row.get("expense_date"))
        if expense_date < min_date or expense_date > today:
            frappe.throw(
                _("Row {0}: Expense Date can only be within the last 3 days.").format(index)
            )


def prevent_pwa_employee_expense_claim_submission(doc, method=None):
    """Keep employee-owned PWA claims in Draft while allowing Desk approvers."""
    from dekure_custom.pwa_submission import prevent_employee_pwa_submission

    prevent_employee_pwa_submission(doc)

    is_pwa_claim = cint(doc.get(PWA_EXPENSE_MARKER_FIELD))
    if doc.get("name") and not doc.is_new():
        is_pwa_claim = is_pwa_claim or cint(
            frappe.db.get_value("Expense Claim", doc.name, PWA_EXPENSE_MARKER_FIELD)
        )

    if not is_pwa_claim:
        return

    employee_names = frappe.get_all(
        "Employee",
        filters={"user_id": frappe.session.user},
        pluck="name",
    )
    if doc.get("employee") in employee_names:
        frappe.throw(
            _("Expense Claims created in the HRMS app can only be saved as Draft."),
            frappe.PermissionError,
        )


def link_pwa_expense_row_attachments(doc, method=None):
    if not doc.get(PWA_EXPENSE_MARKER_FIELD):
        return

    for row in doc.get("expenses") or []:
        attachment = row.get(PWA_EXPENSE_ATTACHMENT_FIELD)
        if not attachment or not row.get("name"):
            continue

        file_name = frappe.db.get_value("File", {"file_url": attachment}, "name")
        if not file_name:
            continue

        attached_to_doctype, attached_to_name = frappe.db.get_value(
            "File",
            file_name,
            ["attached_to_doctype", "attached_to_name"],
        )
        if attached_to_doctype and attached_to_name and attached_to_name != row.name:
            continue

        frappe.db.set_value(
            "File",
            file_name,
            {
                "attached_to_doctype": "Expense Claim Detail",
                "attached_to_name": row.name,
                "attached_to_field": PWA_EXPENSE_ATTACHMENT_FIELD,
            },
            update_modified=False,
        )


def _get_pwa_expense_date_limits():
    return {
        "minDate": _get_pwa_min_expense_date().isoformat(),
        "maxDate": getdate(nowdate()).isoformat(),
    }


def _get_pwa_min_expense_date():
    return add_days(getdate(nowdate()), -(PWA_EXPENSE_DATE_WINDOW_DAYS - 1))


def _safe_share(doctype, name, user, read=1, write=0, submit=0):
    if not user:
        return
    frappe.share.add_docshare(
        doctype,
        name,
        user=user,
        read=read,
        write=write,
        submit=submit,
        flags={"ignore_share_permission": True},
    )


@frappe.whitelist()
def create_checkin(log_type, selfie, latitude=None, longitude=None):
    """Called from the /checkin page when employee taps Check In / Check Out"""
    if not selfie:
        return {"ok": False, "error": "Selfie required"}

    employee = frappe.db.get_value("Employee", {"user_id": frappe.session.user}, "name")
    if not employee:
        return {"ok": False, "error": "No employee linked to your login"}

    if log_type not in ("IN", "OUT"):
        return {"ok": False, "error": "Invalid check-in type"}

    try:
        _lock_employee(employee)
        timestamp = now_datetime()
        _validate_checkin_has_shift(employee, timestamp)
    except frappe.ValidationError as error:
        return {"ok": False, "error": str(error)}

    # Save the base64 selfie image as a File record
    photo = frappe.get_doc({
        "doctype": "File",
        "file_name": f"selfie_{employee}_{now_datetime().strftime('%Y%m%d%H%M%S')}.jpg",
        "content": selfie.split(",")[1],
        "decode": True,
        "is_private": 1
    })
    photo.insert(ignore_permissions=True)

    # Create the Employee Checkin record with selfie + location
    checkin = frappe.get_doc({
        "doctype": "Employee Checkin",
        "employee": employee,
        "log_type": log_type,
        "time": timestamp,
        "custom_selfie": photo.file_url,
        "custom_checkin_source": "PWA Selfie App",
        "latitude": latitude,
        "longitude": longitude
    })
    checkin.insert(ignore_permissions=True)

    from dekure_custom.attendance import get_checkout_attendance_status

    return {"ok": True, "checkin": checkin.name, **get_checkout_attendance_status(checkin)}


@frappe.whitelist()
def get_missed_punch_status():
    """Return the attendance state and missed-punch actions for the logged-in employee."""
    employee = _current_employee()
    today = nowdate()
    today_logs = _day_logs(employee, today)
    previous_open_checkout = _open_checkout_date(employee, before_date=today)
    unresolved_open_checkout = _unresolved_open_checkout_date(employee, before_date=today)

    checkout_request_date = previous_open_checkout or today
    today_checkin = _first_log(today_logs, "IN")
    today_checkout = next((log for log in reversed(today_logs) if log.log_type == "OUT"), None)
    last_today_log = today_logs[-1] if today_logs else None
    pending_missed_checkout = (
        _has_pending_request(employee, previous_open_checkout, MISSED_CHECKOUT)
        if previous_open_checkout
        else None
    )

    status = {
        "employee": employee,
        "attendance_date": today,
        "today_checkin_time": today_checkin.time if today_checkin else None,
        "today_checkout_time": today_checkout.time if today_checkout else None,
        "attendance_completed": bool(today_checkin and today_checkout),
        "can_checkin": not unresolved_open_checkout and (not last_today_log or last_today_log.log_type == "OUT"),
        "can_checkout": bool(last_today_log and last_today_log.log_type == "IN"),
        "can_request_checkin": not unresolved_open_checkout
        and not _has_log(today_logs, "IN")
        and not _has_pending_request(employee, today, MISSED_CHECKIN),
        "can_request_checkout": (
            previous_open_checkout
            or (_has_log(today_logs, "IN") and not _has_log(today_logs, "OUT"))
        )
        and not _has_pending_request(employee, checkout_request_date, MISSED_CHECKOUT),
        "missed_checkout_date": checkout_request_date if previous_open_checkout else None,
        "blocked_by_checkout_date": unresolved_open_checkout,
        "pending_missed_checkout": bool(pending_missed_checkout),
        "pending_missed_checkout_name": pending_missed_checkout,
        "default_checkout_time": _get_shift_end_time(employee, previous_open_checkout, raise_if_missing=False)
        if previous_open_checkout
        else None,
    }
    latest_pwa_logs = frappe.get_all(
        "Employee Checkin",
        filters={"employee": employee, "custom_checkin_source": "PWA Selfie App"},
        fields=["name"], order_by="time desc", limit=1,
    )
    if latest_pwa_logs:
        from dekure_custom.attendance import get_checkout_attendance_status

        checkout = frappe.get_doc("Employee Checkin", latest_pwa_logs[0].name)
        status.update(get_checkout_attendance_status(checkout))
    else:
        status["attendance_processing_status"] = None
    return status


@frappe.whitelist()
def create_missed_punch_request(request_type, attendance_date, requested_time, reason, latitude=None, longitude=None):
    """Create a pending request; the employee and approver never come from the browser."""
    if request_type not in (MISSED_CHECKIN, MISSED_CHECKOUT):
        frappe.throw(_("Invalid request type"))
    if not reason or not reason.strip():
        frappe.throw(_("A reason is required"))

    if not frappe.has_permission("Attendance Regularization Request", "create"):
        frappe.throw(_("You do not have permission to create Attendance Regularization Requests"), frappe.PermissionError)

    employee = _current_employee()
    attendance_date = getdate(attendance_date)
    if attendance_date > getdate(nowdate()):
        frappe.throw(_("Attendance date cannot be in the future"))
    try:
        requested_time = get_time(requested_time)
    except (TypeError, ValueError):
        frappe.throw(_("Enter a valid requested time"))

    _lock_employee(employee)
    _validate_missed_punch(employee, attendance_date, request_type)
    _validate_requested_punch_time(employee, attendance_date, request_type, requested_time)
    if request_type == MISSED_CHECKOUT:
        latitude, longitude = _validate_coordinates(latitude, longitude)
    existing_checkin = _get_existing_checkin_time(employee, attendance_date)
    submitted_on = now_datetime()

    request = frappe.get_doc(
        {
            "doctype": "Attendance Regularization Request",
            "employee": employee,
            "attendance_date": attendance_date,
            "existing_checkin": existing_checkin,
            "request_type": request_type,
            "requested_time": requested_time,
            "latitude": latitude if request_type == MISSED_CHECKOUT else None,
            "longitude": longitude if request_type == MISSED_CHECKOUT else None,
            "shift": _get_shift(employee, attendance_date),
            "attendance_approver": _get_shift_approver(employee),
            "reason": reason.strip(),
            "status": PENDING,
            "submitted_by": frappe.session.user,
            "submitted_on": submitted_on,
        }
    )
    request.insert(ignore_permissions=True)
    _safe_share("Attendance Regularization Request", request.name, frappe.session.user, read=1, write=1)
    if request.attendance_approver:
        _safe_share("Attendance Regularization Request", request.name, request.attendance_approver, read=1, write=1)
    return {"ok": True, "name": request.name, "status": request.status}


@frappe.whitelist()
def review_missed_punch_request(name, action, rejection_reason=None):
    """Approve or reject exactly once, and create the requested timestamp only on approval."""
    if action not in ("Approve", "Reject"):
        frappe.throw(_("Invalid review action"))

    request = frappe.get_doc("Attendance Regularization Request", name)
    if not request.has_permission("write"):
        frappe.throw(_("You do not have write/review permission for this request"), frappe.PermissionError)

    if frappe.session.user != request.attendance_approver:
        frappe.throw(_("Only the assigned Shift Approver can review this request"), frappe.PermissionError)
    if request.status != PENDING:
        frappe.throw(_("This request has already been reviewed"))
    if action == "Reject" and not (rejection_reason or "").strip():
        frappe.throw(_("A rejection reason is required"))

    _lock_employee(request.employee)
    if action == "Approve":
        attendance_date = getdate(request.attendance_date)
        if not request.requested_time:
            frappe.throw(_("No requested punch time is configured for this request."))
        try:
            requested_time = get_time(request.requested_time)
        except (TypeError, ValueError):
            frappe.throw(_("No valid requested punch time is configured for this request."))
        requested_datetime = _validate_requested_punch_time(
            request.employee, attendance_date, request.request_type, requested_time
        )
        log_type = "IN" if request.request_type == MISSED_CHECKIN else "OUT"
        checkin = _get_equivalent_checkin(request.employee, requested_datetime, log_type)
        source_checkin = None
        if request.request_type == MISSED_CHECKOUT:
            source_checkin = _get_relevant_checkin(request.employee, attendance_date)
        if not checkin:
            _validate_missed_punch(
                request.employee, attendance_date, request.request_type, exclude_request=request.name
            )
            latitude = longitude = None
            if request.request_type == MISSED_CHECKOUT:
                latitude, longitude = _validate_coordinates(request.latitude, request.longitude)
            checkin = frappe.get_doc(
                {
                    "doctype": "Employee Checkin",
                    "employee": request.employee,
                    "log_type": log_type,
                    "time": requested_datetime,
                    "latitude": latitude,
                    "longitude": longitude,
                }
            )
            checkin.flags.attendance_regularization_request = request.name
            if source_checkin:
                checkin.flags.regularization_shift_source = source_checkin
            checkin.insert(ignore_permissions=True)
        elif source_checkin:
            _apply_regularization_shift_context(checkin, source_checkin, persist=True)

        _reconcile_regularized_attendance(checkin)

        request.db_set(
            {
                "status": "Approved",
                "requested_time": requested_time,
                "reviewed_by": frappe.session.user,
                "reviewed_on": now_datetime(),
            }
        )
    else:
        request.db_set(
            {
                "status": "Rejected",
                "rejection_reason": rejection_reason.strip(),
                "reviewed_by": frappe.session.user,
                "reviewed_on": now_datetime(),
            }
        )
    return {"ok": True, "status": request.status}


@frappe.whitelist()
def get_attendance_regularization_details(employee, attendance_date):
    return {
        "shift": _get_shift(employee, attendance_date),
        "attendance_approver": _get_shift_approver(employee),
        "existing_checkin": _get_existing_checkin_time(employee, attendance_date),
    }


def _current_employee():
    employee = frappe.db.get_value("Employee", {"user_id": frappe.session.user}, "name")
    if not employee:
        frappe.throw(_("No employee is linked to your login"), frappe.PermissionError)
    return employee


def _current_user_employees():
    employees = frappe.get_all(
        "Employee", filters={"user_id": frappe.session.user}, pluck="name"
    )
    if not employees:
        frappe.throw(_("No employee is linked to your login"), frappe.PermissionError)
    return employees


def _lock_employee(employee):
    # Serialises normal punch and regularisation requests for the same employee.
    frappe.db.sql("select name from `tabEmployee` where name=%s for update", employee)


def _day_logs(employee, attendance_date, exclude_checkin=None):
    filters = {
        "employee": employee,
        "time": ["between", [f"{attendance_date} 00:00:00", f"{attendance_date} 23:59:59"]],
    }
    if exclude_checkin:
        filters["name"] = ["!=", exclude_checkin]
    return frappe.get_all(
        "Employee Checkin",
        filters=filters,
        fields=["name", "log_type", "time"],
        order_by="time asc",
    )


def _has_log(logs, log_type):
    return any(log.log_type == log_type for log in logs)


def _first_log(logs, log_type):
    return next((log for log in logs if log.log_type == log_type), None)


def _get_existing_checkin_time(employee, attendance_date):
    checkin = _first_log(_day_logs(employee, attendance_date), "IN")
    return checkin.time if checkin else None


def _get_relevant_checkin(employee, attendance_date):
    logs = frappe.get_all(
        "Employee Checkin",
        filters={
            "employee": employee,
            "log_type": "IN",
            "time": ["between", [f"{attendance_date} 00:00:00", f"{attendance_date} 23:59:59"]],
        },
        fields=[
            "name", "employee", "log_type", "time", "shift", "shift_start", "shift_end",
            "shift_actual_start", "shift_actual_end", "overtime_type", "offshift",
        ],
        order_by="time asc",
        limit=1,
    )
    return logs[0] if logs else None


def _apply_regularization_shift_context(checkin, source_checkin, persist=False):
    """Keep an approved missed OUT in the same shift occurrence as its IN."""
    if not source_checkin or source_checkin.offshift or not source_checkin.shift:
        frappe.throw(_("The existing check-in is not linked to a valid shift."))

    values = {
        "shift": source_checkin.shift,
        "shift_start": source_checkin.shift_start,
        "shift_end": source_checkin.shift_end,
        "shift_actual_start": source_checkin.shift_actual_start,
        "shift_actual_end": source_checkin.shift_actual_end,
        "overtime_type": source_checkin.overtime_type,
        "offshift": 0,
    }
    checkin.update(values)
    if persist:
        checkin.db_set(values)


def _get_equivalent_checkin(employee, timestamp, log_type):
    name = frappe.db.exists(
        "Employee Checkin",
        {"employee": employee, "time": get_datetime(timestamp), "log_type": log_type},
    )
    return frappe.get_doc("Employee Checkin", name) if name else None


def _validate_checkin_has_shift(employee, timestamp):
    from hrms.hr.doctype.shift_assignment.shift_assignment import get_actual_start_end_datetime_of_shift

    shift_details = get_actual_start_end_datetime_of_shift(
        employee, get_datetime(timestamp), consider_default_shift=True
    )
    if not shift_details:
        frappe.throw(
            _(
                "Requested check-out time {0} is outside the configured shift window for this employee."
            ).format(timestamp)
        )
    if not getattr(shift_details, "shift_type", None):
        frappe.throw(_("No shift is configured for this employee at {0}.").format(timestamp))
    return shift_details


def _reconcile_regularized_attendance(checkin):
    if checkin.offshift or not checkin.shift:
        frappe.throw(
            _("Requested check-out time {0} is outside the configured shift window.").format(checkin.time)
        )

    shift = frappe.get_doc("Shift Type", checkin.shift)
    if not shift.enable_auto_attendance:
        frappe.throw(_("Auto Attendance is not enabled for shift {0}.").format(checkin.shift))

    attendance_date = getdate(checkin.shift_start or checkin.time)
    existing_attendance = _get_existing_attendance(checkin.employee, attendance_date, checkin.shift)
    logs = _get_regularization_shift_logs(checkin, existing_attendance.name if existing_attendance else None)
    if not logs:
        frappe.throw(_("No eligible shift logs were found after regularization."))

    for log in logs:
        if log.offshift or log.shift != checkin.shift:
            frappe.throw(_("Employee Checkin {0} is not linked to shift {1}.").format(log.name, checkin.shift))

    if not shift.should_mark_attendance(checkin.employee, attendance_date):
        return

    if existing_attendance and _is_approved_attendance_request_correction(existing_attendance):
        # A legacy regularization may have been pending before the Attendance was
        # corrected through a submitted Attendance Request. Keep that correction
        # authoritative; only attach the missing punch evidence to the same row.
        _link_logs_to_existing_attendance(existing_attendance, logs)
        return

    attendance_values = _calculate_attendance_from_shift_logs(shift, logs, attendance_date, checkin.employee)

    if existing_attendance:
        from dekure_custom.auto_half_day_leave import get_approved_leave_application

        has_approved_leave = bool(
            get_approved_leave_application(existing_attendance.employee, attendance_date)
        )
        _validate_attendance_can_be_overridden(
            existing_attendance,
            logs,
            allow_approved_leave_evidence_update=has_approved_leave,
        )
        _override_existing_attendance(
            existing_attendance,
            logs,
            attendance_values,
            preserve_leave_status=has_approved_leave,
        )
        return

    from hrms.hr.doctype.employee_checkin.employee_checkin import mark_attendance_and_link_log

    attendance = mark_attendance_and_link_log(
        logs, *attendance_values, shift=shift.name, overtime_type=logs[0].get("overtime_type")
    )
    if not attendance:
        frappe.throw(_("Attendance could not be finalized after regularization."))
    if attendance.status == "Half Day":
        from dekure_custom.auto_half_day_leave import apply_auto_half_day_adjustment

        apply_auto_half_day_adjustment(attendance)


def _calculate_attendance_from_shift_logs(shift, logs, attendance_date, employee):
    working_hours_threshold_for_half_day = flt(shift.working_hours_threshold_for_half_day)
    working_hours_threshold_for_absent = flt(shift.working_hours_threshold_for_absent)
    if shift.is_half_holiday(employee, attendance_date):
        working_hours_threshold_for_half_day = working_hours_threshold_for_half_day / 2
        working_hours_threshold_for_absent = working_hours_threshold_for_absent / 2

    attendance_status, working_hours, late_entry, early_exit, in_time, out_time = shift.get_attendance(
        logs, working_hours_threshold_for_absent, working_hours_threshold_for_half_day
    )
    return attendance_status, attendance_date, working_hours, late_entry, early_exit, in_time, out_time


def _get_existing_attendance(employee, attendance_date, shift):
    attendance_name = frappe.db.sql(
        """
        select name
        from `tabAttendance`
        where employee = %s
            and attendance_date = %s
            and docstatus < 2
        order by
            case
                when shift = %s then 0
                when shift is null or shift = '' then 1
                else 2
            end,
            modified desc
        limit 1
        for update
        """,
        (employee, attendance_date, shift),
    )
    return frappe.get_doc("Attendance", attendance_name[0][0]) if attendance_name else None


def _get_regularization_shift_logs(checkin, existing_attendance=None):
    attendance_filter = "attendance is null or attendance = ''"
    params = {
        "employee": checkin.employee,
        "shift": checkin.shift,
        "attendance_date": getdate(checkin.shift_start or checkin.time),
    }
    if existing_attendance:
        attendance_filter = f"({attendance_filter} or attendance = %(attendance)s)"
        params["attendance"] = existing_attendance

    return frappe.db.sql(
        f"""
        select
            name, employee, log_type, time, shift, shift_start, shift_end,
            shift_actual_start, shift_actual_end, device_id, overtime_type,
            offshift, attendance
        from `tabEmployee Checkin`
        where employee = %(employee)s
            and shift = %(shift)s
            and date(shift_start) = %(attendance_date)s
            and ({attendance_filter})
        order by time asc
        """,
        params,
        as_dict=True,
    )


def _validate_attendance_can_be_overridden(
    attendance,
    logs,
    allow_approved_half_day_leave=False,
    allow_approved_leave_evidence_update=False,
):
    if _is_approved_attendance_request_correction(attendance):
        frappe.throw(
            _("Attendance {0} is protected by an approved Attendance Request and was not changed.").format(
                attendance.name
            )
        )
    if attendance.docstatus == 2:
        frappe.throw(_("Attendance {0} is cancelled and was not changed.").format(attendance.name))
    from dekure_custom.auto_half_day_leave import (
        get_active_auto_adjustment,
        is_manual_approved_leave,
    )

    auto_adjustment = get_active_auto_adjustment(attendance.name, for_update=True)
    allow_approved_half_day_leave = (
        allow_approved_half_day_leave and _is_approved_half_day_leave_attendance(attendance)
    )
    if allow_approved_leave_evidence_update:
        from dekure_custom.auto_half_day_leave import get_approved_leave_application

        allow_approved_leave_evidence_update = bool(
            get_approved_leave_application(attendance.employee, attendance.attendance_date)
        )
    if (
        (attendance.status == "On Leave" and not allow_approved_leave_evidence_update)
        or (
            (attendance.leave_application or attendance.leave_type)
            and not auto_adjustment
            and not allow_approved_half_day_leave
            and not allow_approved_leave_evidence_update
        )
    ):
        frappe.throw(_("Attendance {0} is linked to leave and was not changed.").format(attendance.name))
    manual_leave = is_manual_approved_leave(
        attendance.employee,
        attendance.attendance_date,
        exclude=auto_adjustment.name if auto_adjustment else None,
    )
    if manual_leave and not allow_approved_half_day_leave and not allow_approved_leave_evidence_update:
        frappe.throw(
            _("Attendance {0} conflicts with approved Leave Application {1} and was not changed.").format(
                attendance.name, manual_leave
            )
        )
    if _has_submitted_salary_slip(attendance.employee, attendance.attendance_date):
        frappe.throw(
            _("Attendance {0} falls inside a submitted Salary Slip period and was not changed.").format(
                attendance.name
            )
        )
    if (
        attendance.status not in ("Present", "Half Day", "Absent")
        and not allow_approved_leave_evidence_update
    ):
        frappe.throw(_("Attendance {0} has a protected status and was not changed.").format(attendance.name))


def _is_approved_half_day_leave_attendance(attendance):
    if attendance.status != "Half Day":
        return False

    leave = _get_approved_half_day_leave(attendance.employee, attendance.attendance_date)
    return bool(leave and attendance.leave_application == leave.name)


def _get_approved_half_day_leave(employee, attendance_date):
    applications = frappe.get_all(
        "Leave Application",
        filters={
            "employee": employee,
            "docstatus": 1,
            "status": "Approved",
            "half_day": 1,
            "half_day_date": attendance_date,
        },
        fields=["name", "custom_is_auto_half_day_adjustment"],
    )
    return next(
        (row for row in applications if not cint(row.get("custom_is_auto_half_day_adjustment"))),
        None,
    )


def _override_existing_attendance(
    attendance, logs, attendance_values, preserve_leave_status=False
):
    if _attendance_already_matches(attendance, logs, attendance_values):
        if attendance.docstatus == 0:
            attendance.save(ignore_permissions=True)
            attendance.flags.ignore_permissions = True
            attendance.submit()
            if attendance.docstatus != 1:
                frappe.throw(
                    _("Attendance {0} was not submitted after regularization.").format(attendance.name)
                )
        from dekure_custom.auto_half_day_leave import reconcile_auto_half_day_adjustment

        reconcile_auto_half_day_adjustment(attendance, attendance_values[0])
        return

    attendance_status, attendance_date, working_hours, late_entry, early_exit, in_time, out_time = attendance_values
    values = {
        "status": attendance.status if preserve_leave_status else attendance_status,
        "working_hours": working_hours,
        "in_time": in_time,
        "out_time": out_time,
        "late_entry": late_entry,
        "early_exit": early_exit,
        "shift": logs[0].shift,
    }
    updates = {
        field: value
        for field, value in values.items()
        if not _attendance_field_matches(attendance, field, value)
    }
    if attendance.docstatus == 0:
        attendance.update(values)
        attendance.save(ignore_permissions=True)
        attendance.flags.ignore_permissions = True
        attendance.submit()
        if attendance.docstatus != 1:
            frappe.throw(
                _("Attendance {0} was not submitted after regularization.").format(attendance.name)
            )
    elif updates:
        frappe.db.set_value("Attendance", attendance.name, updates, update_modified=True)

    _link_logs_to_existing_attendance(attendance, logs)
    attendance.status = attendance.status if preserve_leave_status else attendance_status
    attendance.attendance_date = attendance_date
    attendance.working_hours = working_hours
    attendance.in_time = in_time
    attendance.out_time = out_time
    attendance.late_entry = late_entry
    attendance.early_exit = early_exit
    attendance.shift = logs[0].shift

    from dekure_custom.auto_half_day_leave import reconcile_auto_half_day_adjustment

    reconcile_auto_half_day_adjustment(attendance, attendance_status)


def _is_approved_attendance_request_correction(attendance):
    from dekure_custom.attendance_request import is_approved_attendance_request_correction

    return is_approved_attendance_request_correction(attendance)


def _link_logs_to_existing_attendance(attendance, logs):
    """Idempotently attach shift evidence without changing protected Attendance fields."""
    unlinked_log_names = [log.name for log in logs if log.attendance != attendance.name]
    if unlinked_log_names:
        frappe.db.set_value(
            "Employee Checkin",
            {"name": ["in", unlinked_log_names]},
            "attendance",
            attendance.name,
            update_modified=True,
        )
        for log in logs:
            if log.name in unlinked_log_names:
                log.attendance = attendance.name


def _attendance_field_matches(attendance, field, value):
    current_value = attendance.get(field)
    if field in ("in_time", "out_time"):
        return (get_datetime(current_value) if current_value else None) == value
    if field == "working_hours":
        return flt(current_value) == flt(value)
    if field in ("late_entry", "early_exit"):
        return bool(current_value) == bool(value)
    return (current_value or "") == (value or "")


def _has_submitted_salary_slip(employee, attendance_date):
    return frappe.db.exists(
        "Salary Slip",
        {
            "employee": employee,
            "docstatus": 1,
            "start_date": ["<=", attendance_date],
            "end_date": [">=", attendance_date],
        },
    )


def _attendance_already_matches(attendance, logs, attendance_values):
    attendance_status, attendance_date, working_hours, late_entry, early_exit, in_time, out_time = attendance_values
    linked_log_names = {log.name for log in logs if log.attendance == attendance.name}
    expected_log_names = {log.name for log in logs}
    return (
        attendance.status == attendance_status
        and getdate(attendance.attendance_date) == getdate(attendance_date)
        and (attendance.shift or "") == (logs[0].shift or "")
        and flt(attendance.working_hours) == flt(working_hours)
        and bool(attendance.late_entry) == bool(late_entry)
        and bool(attendance.early_exit) == bool(early_exit)
        and (get_datetime(attendance.in_time) if attendance.in_time else None) == in_time
        and (get_datetime(attendance.out_time) if attendance.out_time else None) == out_time
        and linked_log_names == expected_log_names
    )


def _has_pending_request(employee, attendance_date, request_type, exclude_request=None):
    filters = {"employee": employee, "attendance_date": attendance_date, "request_type": request_type, "status": PENDING}
    if exclude_request:
        filters["name"] = ["!=", exclude_request]
    return frappe.db.exists("Attendance Regularization Request", filters)


def _open_checkout_date(employee, before_date=None):
    filters = {"employee": employee}
    if before_date:
        filters["time"] = ["<", f"{before_date} 00:00:00"]
    logs = frappe.get_all("Employee Checkin", filters=filters, fields=["log_type", "time"], order_by="time asc")
    open_dates = {}
    for log in logs:
        log_date = getdate(log.time)
        open_dates.setdefault(log_date, {"IN": False, "OUT": False})[log.log_type] = True
    incomplete = [date for date, types in open_dates.items() if types["IN"] and not types["OUT"]]
    return max(incomplete).isoformat() if incomplete else None


def _unresolved_open_checkout_date(employee, before_date=None, exclude_request=None):
    filters = {"employee": employee}
    if before_date:
        filters["time"] = ["<", f"{before_date} 00:00:00"]
    logs = frappe.get_all("Employee Checkin", filters=filters, fields=["log_type", "time"], order_by="time asc")
    open_dates = {}
    for log in logs:
        log_date = getdate(log.time)
        open_dates.setdefault(log_date, {"IN": False, "OUT": False})[log.log_type] = True
    incomplete = [
        date
        for date, types in open_dates.items()
        if types["IN"]
        and not types["OUT"]
        and not _has_pending_request(employee, date, MISSED_CHECKOUT, exclude_request)
    ]
    return max(incomplete).isoformat() if incomplete else None


def _validate_normal_punch(employee, log_type, attendance_date, exclude_checkin=None, exclude_request=None):
    unresolved_open_checkout = _unresolved_open_checkout_date(
        employee, before_date=attendance_date, exclude_request=exclude_request
    )
    if log_type == "IN" and unresolved_open_checkout:
        frappe.throw(_("Complete the missed check-out for {0} before checking in.").format(unresolved_open_checkout))

    logs = _day_logs(employee, attendance_date, exclude_checkin=exclude_checkin)
    if log_type == "IN" and _has_log(logs, "IN"):
        frappe.throw(_("A check-in already exists for this attendance date."))
    if log_type == "IN" and _has_pending_request(employee, attendance_date, MISSED_CHECKIN, exclude_request):
        frappe.throw(_("A missed check-in request for this attendance date is awaiting approval."))
    if log_type == "OUT":
        if not _has_log(logs, "IN"):
            frappe.throw(_("Check in before checking out."))
        if _has_log(logs, "OUT"):
            frappe.throw(_("A check-out already exists for this attendance date."))
        if _has_pending_request(employee, attendance_date, MISSED_CHECKOUT, exclude_request):
            frappe.throw(_("A missed check-out request for this attendance date is awaiting approval."))


def _validate_pwa_punch_sequence(doc, exclude_checkin=None):
    filters = {
        "employee": doc.employee,
        "shift": doc.shift,
        "shift_start": doc.shift_start,
        "custom_checkin_source": "PWA Selfie App",
    }
    if exclude_checkin:
        filters["name"] = ["!=", exclude_checkin]
    query = frappe.get_all(
        "Employee Checkin", filters=filters, fields=["name", "log_type", "time"], order_by="time asc", run=False
    )
    logs = query.for_update().run(as_dict=True)
    last_log = logs[-1] if logs else None
    if doc.log_type == "IN" and last_log and last_log.log_type != "OUT":
        frappe.throw(_("Check out before checking in again."))
    if doc.log_type == "OUT" and (not last_log or last_log.log_type != "IN"):
        frappe.throw(_("Check in before checking out."))


def _validate_missed_punch(employee, attendance_date, request_type, exclude_request=None):
    logs = _day_logs(employee, attendance_date)
    log_type = "IN" if request_type == MISSED_CHECKIN else "OUT"
    if _has_log(logs, log_type):
        frappe.throw(_("A {0} already exists for this attendance date.").format("check-in" if log_type == "IN" else "check-out"))
    if request_type == MISSED_CHECKOUT and not _has_log(logs, "IN"):
        frappe.throw(_("A missed check-out can only be requested after a check-in exists."))
    if _has_pending_request(employee, attendance_date, request_type, exclude_request):
        frappe.throw(_("A pending request of this type already exists for this attendance date."))


def _validate_requested_punch_time(employee, attendance_date, request_type, requested_time):
    requested_datetime = datetime.combine(getdate(attendance_date), get_time(requested_time))
    logs = _day_logs(employee, attendance_date)
    if request_type == MISSED_CHECKOUT:
        checkin_time = next((log.time for log in logs if log.log_type == "IN"), None)
        if checkin_time:
            checkin_datetime = get_datetime(checkin_time)
            if requested_datetime <= checkin_datetime:
                frappe.throw(_(
                    "Requested Check-Out time must be later than the existing Check-In time "
                    "on the selected attendance date. Please enter a valid Check-Out time."
                ))
            _validate_checkout_duration(checkin_datetime, requested_datetime)
    else:
        checkout_time = next((log.time for log in logs if log.log_type == "OUT"), None)
        if checkout_time and requested_datetime >= get_datetime(checkout_time):
            frappe.throw(_("Requested check-in time must be before the existing check-out."))
    return requested_datetime


def _validate_checkout_duration(checkin_datetime, checkout_datetime):
    duration = get_datetime(checkout_datetime) - get_datetime(checkin_datetime)
    if duration <= timedelta(0):
        frappe.throw(_("Requested check-out time must be after the existing check-in."))
    if duration > timedelta(hours=24):
        frappe.throw(_("Requested check-out time cannot be more than 24 hours after the existing check-in."))


def _get_shift(employee, attendance_date):
    assignments = frappe.get_all(
        "Shift Assignment",
        filters={"employee": employee, "start_date": ["<=", attendance_date], "docstatus": 1},
        fields=["shift_type", "end_date"],
        order_by="start_date desc",
    )
    for assignment in assignments:
        if not assignment.end_date or getdate(assignment.end_date) >= attendance_date:
            return assignment.shift_type
    return frappe.db.get_value("Employee", employee, "default_shift")


def _get_shift_end_time(employee, attendance_date, raise_if_missing=True):
    shift = _get_shift(employee, attendance_date)
    if not shift:
        if not raise_if_missing:
            return None
        frappe.throw(_("No shift is configured for this employee on {0}.").format(attendance_date))
    end_time = frappe.db.get_value("Shift Type", shift, "end_time")
    if not end_time:
        if not raise_if_missing:
            return None
        frappe.throw(_("No end time is configured for shift {0}.").format(shift))
    return get_time(end_time)


def _get_shift_approver(employee):
    employee_details = frappe.db.get_value(
        "Employee",
        employee,
        ["employee_name", "department", "shift_request_approver"],
        as_dict=True,
    )
    approver = employee_details.shift_request_approver
    if approver and frappe.db.get_value("User", {"name": approver, "enabled": 1}, "name"):
        return approver

    if employee_details.department:
        approver = _get_department_shift_approver(employee_details.department)
    if not approver:
        frappe.throw(_("No Shift Request Approver is configured for this employee."))
    return approver


def _get_department_shift_approver(department):
    department_details = frappe.db.get_value("Department", department, ["lft", "rgt"], as_dict=True)
    if not department_details:
        return None

    Department = frappe.qb.DocType("Department")
    DepartmentApprover = frappe.qb.DocType("Department Approver")
    User = frappe.qb.DocType("User")
    approvers = (
        frappe.qb.from_(Department)
        .join(DepartmentApprover)
        .on(DepartmentApprover.parent == Department.name)
        .join(User)
        .on(User.name == DepartmentApprover.approver)
        .select(User.name)
        .where(
            (Department.lft <= department_details.lft)
            & (Department.rgt >= department_details.rgt)
            & (Department.disabled == 0)
            & (DepartmentApprover.parentfield == "shift_request_approver")
            & (User.enabled == 1)
        )
        .orderby(Department.lft, order=Order.desc)
        .limit(1)
    ).run()
    return approvers[0][0] if approvers else None


@frappe.whitelist()
def get_today_visits():
    """Return only the logged-in user's visits scheduled for today."""
    _ensure_visit_doctype()
    employee = _current_employee()
    return frappe.get_all(
        VISIT_DOCTYPE,
        filters={"employee": employee, "visit_date": nowdate()},
        fields=_visit_fields(),
        order_by="creation asc",
    )


@frappe.whitelist()
def get_visit_history(start=0, page_length=50, search=None, status=None):
    """Return a filtered history page for the user responsible for the visits."""
    _ensure_visit_doctype()
    employees = _current_user_employees()
    start = max(cint(start), 0)
    page_length = min(max(cint(page_length), 1), VISIT_MAX_PAGE_LENGTH)
    filters = {"employee": ["in", employees]}
    if status in (VISIT_PLANNED, VISIT_IN_PROGRESS, VISIT_COMPLETED, VISIT_CANCELLED):
        filters["status"] = status

    search = (search or "").strip()
    or_filters = None
    if search:
        pattern = f"%{search}%"
        or_filters = [
            [VISIT_DOCTYPE, "name", "like", pattern],
            [VISIT_DOCTYPE, "customer_name", "like", pattern],
            [VISIT_DOCTYPE, "customer", "like", pattern],
            [VISIT_DOCTYPE, "new_customer", "like", pattern],
        ]

    return frappe.get_list(
        VISIT_DOCTYPE,
        filters=filters,
        or_filters=or_filters,
        fields=_visit_fields(),
        order_by="visit_date desc, creation desc",
        start=start,
        page_length=page_length,
    )


@frappe.whitelist()
def get_visit_history_detail(name):
    _ensure_visit_doctype()
    visit = _get_user_visit(name)
    details = {field: visit.get(field) for field in _visit_fields()}
    details["attachments"] = frappe.get_all(
        "File",
        filters={"attached_to_doctype": VISIT_DOCTYPE, "attached_to_name": visit.name},
        fields=["name", "file_name", "file_url", "is_private"],
        order_by="creation asc",
    )
    return details


@frappe.whitelist()
def get_visit(name):
    _ensure_visit_doctype()
    visit = _get_employee_visit(name)
    return {field: visit.get(field) for field in _visit_fields()}


@frappe.whitelist()
def create_visit(
    customer=None,
    new_customer=None,
    customer_type=None,
    visit_date=None,
    visit_type=None,
    contact_person=None,
    address=None,
    visit_purpose=None,
    remarks=None,
    **_kwargs,
):
    """Create a planned visit for the current PWA employee only."""
    _ensure_visit_doctype()
    employee = _current_employee()

    if not customer_type:
        customer_type = "New Customer" if (new_customer and not customer) else "Existing Customer"

    customer_val = None
    new_customer_val = None
    display_customer_name = None

    if customer_type == "New Customer":
        if not new_customer:
            frappe.throw(_("New Customer is required"))
        new_customer_val = new_customer
        display_customer_name = (
            frappe.db.get_value("Visit Customer", new_customer, "customer_name") or new_customer
        )
    else:
        customer_type = "Existing Customer"
        if not customer:
            frappe.throw(_("Existing Customer is required"))
        customer_val = customer
        display_customer_name = (
            frappe.db.get_value("Customer", customer, "customer_name") or customer
        )

    visit_date = getdate(visit_date or nowdate())
    if visit_date < getdate(nowdate()):
        frappe.throw(_("A visit cannot be planned for a past date"))

    visit = frappe.get_doc(
        {
            "doctype": VISIT_DOCTYPE,
            "employee": employee,
            "customer_type": customer_type,
            "customer": customer_val,
            "new_customer": new_customer_val,
            "customer_name": display_customer_name,
            "visit_date": visit_date,
            "visit_type": visit_type,
            "contact_person": contact_person,
            "address": address,
            "visit_purpose": visit_purpose,
            "remarks": remarks,
            "status": VISIT_PLANNED,
        }
    )
    visit.insert(ignore_permissions=True)
    _safe_share(VISIT_DOCTYPE, visit.name, frappe.session.user, read=1)
    return get_visit(visit.name)


@frappe.whitelist()
def create_visit_customer(customer_name, contact_person=None, mobile_no=None, email=None, address=None):
    """Create a new Visit Customer record specifically for PWA visits."""
    if not customer_name or not customer_name.strip():
        frappe.throw(_("Customer Name is required"))

    employee = _current_employee()
    customer_doc = frappe.get_doc(
        {
            "doctype": "Visit Customer",
            "customer_name": customer_name.strip(),
            "contact_person": (contact_person or "").strip() or None,
            "mobile_no": (mobile_no or "").strip() or None,
            "email": (email or "").strip() or None,
            "address": (address or "").strip() or None,
            "conversion_status": VISIT_CUSTOMER_NOT_CONVERTED,
            "employee": employee,
        }
    )
    customer_doc.insert(ignore_permissions=True)
    _safe_share("Visit Customer", customer_doc.name, frappe.session.user, read=1, write=1)
    return {
        "ok": True,
        "name": customer_doc.name,
        "customer_name": customer_doc.customer_name,
        "contact_person": customer_doc.contact_person,
        "mobile_no": customer_doc.mobile_no,
        "email": customer_doc.email,
        "address": customer_doc.address,
        "conversion_status": customer_doc.conversion_status,
    }


@frappe.whitelist()
def get_visit_customers(txt=None):
    """Return unconverted PWA Visit Customers for selection."""
    filters = {}
    if txt and txt.strip():
        filters["customer_name"] = ["like", f"%{txt.strip()}%"]

    records = frappe.get_all(
        "Visit Customer",
        filters=filters,
        or_filters=[
            ["Visit Customer", "conversion_status", "=", VISIT_CUSTOMER_NOT_CONVERTED],
            ["Visit Customer", "conversion_status", "=", ""],
            ["Visit Customer", "conversion_status", "is", "not set"],
        ],
        fields=["name", "customer_name", "contact_person", "mobile_no", "email", "address"],
        order_by="creation desc",
    )
    return [
        {
            "name": r.name,
            "value": r.name,
            "label": r.customer_name or r.name,
            "customer_name": r.customer_name or r.name,
            "contact_person": r.contact_person or "",
            "mobile_no": r.mobile_no or "",
            "email": r.email or "",
            "address": r.address or "",
        }
        for r in records
    ]


@frappe.whitelist()
def punch_in_visit(name, latitude, longitude):
    _ensure_visit_doctype()
    visit = _get_employee_visit(name)
    _validate_visit_transition(visit, VISIT_PLANNED, VISIT_IN_PROGRESS)
    latitude, longitude = _validate_coordinates(latitude, longitude)
    checkin_address = _reverse_geocode_address(latitude, longitude)
    visit.db_set(
        {
            "checkin_latitude": latitude,
            "checkin_longitude": longitude,
            "checkin_address": checkin_address,
            "checkin_time": now_datetime(),
            "status": VISIT_IN_PROGRESS,
        }
    )
    return get_visit(visit.name)


@frappe.whitelist()
def punch_out_visit(name, latitude, longitude):
    _ensure_visit_doctype()
    visit = _get_employee_visit(name)
    _validate_visit_transition(visit, VISIT_IN_PROGRESS, VISIT_COMPLETED)
    latitude, longitude = _validate_coordinates(latitude, longitude)
    checkout_address = _reverse_geocode_address(latitude, longitude)
    visit.db_set(
        {
            "checkout_latitude": latitude,
            "checkout_longitude": longitude,
            "checkout_address": checkout_address,
            "checkout_time": now_datetime(),
            "status": VISIT_COMPLETED,
        }
    )
    return get_visit(visit.name)


@frappe.whitelist()
def cancel_visit(name, cancellation_reason=None):
    _ensure_visit_doctype()
    visit = _get_employee_visit(name)
    _validate_visit_transition(visit, VISIT_PLANNED, VISIT_CANCELLED)
    visit.db_set(
        {
            "status": VISIT_CANCELLED,
            "cancelled_by": frappe.session.user,
            "cancelled_time": now_datetime(),
            "cancellation_reason": (cancellation_reason or "").strip(),
        }
    )
    return get_visit(visit.name)


def _get_employee_visit(name):
    if not name:
        frappe.throw(_("Visit is required"))
    visit = frappe.get_doc(VISIT_DOCTYPE, name)
    if visit.employee != _current_employee():
        frappe.throw(_("You are not permitted to access this visit."), frappe.PermissionError)
    return visit


def _get_user_visit(name):
    if not name:
        frappe.throw(_("Visit is required"))
    visit = frappe.get_doc(VISIT_DOCTYPE, name)
    if visit.employee not in _current_user_employees():
        frappe.throw(_("You are not permitted to access this visit."), frappe.PermissionError)
    return visit


def _ensure_visit_doctype():
    if not frappe.db.exists("DocType", VISIT_DOCTYPE):
        frappe.clear_cache(doctype=VISIT_DOCTYPE)
        if not frappe.db.exists("DocType", VISIT_DOCTYPE):
            frappe.throw(
                _("Visit DocType is not installed. Run migration for the dekure_custom app and clear cache.")
            )


def _validate_visit_transition(visit, expected_status, next_status):
    if visit.status != expected_status:
        frappe.throw(_("This visit cannot transition from {0} to {1}.").format(visit.status, next_status))


def _validate_coordinates(latitude, longitude):
    try:
        latitude, longitude = float(latitude), float(longitude)
    except (TypeError, ValueError):
        frappe.throw(_("A valid current location is required."))
    if not (-90 <= latitude <= 90 and -180 <= longitude <= 180) or (latitude == 0 and longitude == 0):
        frappe.throw(_("A valid current location is required."))
    return latitude, longitude


def _reverse_geocode_address(latitude, longitude):
    try:
        data = _fetch_nominatim_reverse_geocode(latitude, longitude)
        address = _format_nominatim_address(data)
        if _is_specific_visit_address(address, data.get("address")):
            return address

        nearby_address = _get_nearby_osm_address(latitude, longitude, data.get("address") or {})
        return nearby_address or address or (data.get("display_name") or "").strip()
    except Exception:
        try:
            frappe.log_error(
                title="Visit reverse geocoding failed",
                message=frappe.get_traceback(),
            )
        except Exception:
            pass
        return None


def _fetch_nominatim_reverse_geocode(latitude, longitude):
    response = requests.get(
        VISIT_REVERSE_GEOCODE_URL,
        params={
            "lat": latitude,
            "lon": longitude,
            "format": "jsonv2",
            "addressdetails": 1,
            "zoom": 18,
            "layer": "address",
        },
        headers=_visit_geocode_headers(),
        timeout=VISIT_REVERSE_GEOCODE_TIMEOUT,
    )
    response.raise_for_status()
    return response.json()


def _visit_geocode_headers():
    return {
        "Accept": "application/json",
        "Referer": get_url(),
        "User-Agent": "dekure_custom_visit_reverse_geocoder",
    }


def _format_nominatim_address(data):
    address = data.get("address") or {}
    building = _first_value(address, ["house_number", "building", "amenity", "shop", "office", "tourism", "leisure"])
    road = _first_value(address, ["road", "pedestrian", "footway", "path", "residential", "street"])
    locality = _first_value(
        address,
        [
            "neighbourhood",
            "suburb",
            "quarter",
            "hamlet",
            "village",
            "locality",
            "town",
        ],
    )
    city = _first_value(address, ["city", "town", "municipality"])
    state = address.get("state")
    postcode = address.get("postcode")
    country = address.get("country")

    parts = []
    if building and road:
        parts.append(f"{building}, {road}")
    else:
        _append_unique(parts, building)
        _append_unique(parts, road)
    for value in [locality, _city_postcode(city, postcode) or city, state, country]:
        _append_unique(parts, value)
    return ", ".join(parts)


def _is_specific_visit_address(formatted_address, address):
    if not formatted_address or not address:
        return False
    return bool(
        _first_value(address, ["house_number", "building", "road", "pedestrian", "footway", "path", "residential", "street"])
        or _first_value(address, ["neighbourhood", "suburb", "quarter", "hamlet", "village", "locality"])
    )


def _get_nearby_osm_address(latitude, longitude, base_address):
    try:
        elements = _fetch_nearby_osm_address_elements(latitude, longitude)
        candidate = _select_nearby_osm_address(latitude, longitude, elements)
        if not candidate:
            return None
        return _format_osm_address_tags(candidate["tags"], base_address, _nearest_postcode(latitude, longitude, elements))
    except Exception:
        return None


def _fetch_nearby_osm_address_elements(latitude, longitude):
    radius = VISIT_NEARBY_ADDRESS_RADIUS_METERS
    query = f"""
[out:json][timeout:5];
(
  node(around:{radius},{latitude},{longitude})["addr:full"];
  way(around:{radius},{latitude},{longitude})["addr:full"];
  node(around:{radius},{latitude},{longitude})["addr:street"];
  way(around:{radius},{latitude},{longitude})["addr:street"];
  node(around:{radius},{latitude},{longitude})["addr:place"];
  way(around:{radius},{latitude},{longitude})["addr:place"];
  node(around:{radius},{latitude},{longitude})["addr:postcode"];
  way(around:{radius},{latitude},{longitude})["addr:postcode"];
);
out center tags;
"""
    response = requests.post(
        VISIT_OVERPASS_URL,
        data={"data": query},
        headers=_visit_geocode_headers(),
        timeout=VISIT_REVERSE_GEOCODE_TIMEOUT,
    )
    response.raise_for_status()
    return response.json().get("elements") or []


def _select_nearby_osm_address(latitude, longitude, elements):
    candidates = []
    for element in elements:
        tags = element.get("tags") or {}
        if not _has_useful_osm_address_tags(tags):
            continue
        distance = _element_distance(latitude, longitude, element)
        if distance is None:
            continue
        candidates.append(
            {
                "tags": tags,
                "distance": distance,
                "score": _osm_address_score(tags, distance),
            }
        )
    if not candidates:
        return None
    return sorted(candidates, key=lambda candidate: (-candidate["score"], candidate["distance"]))[0]


def _has_useful_osm_address_tags(tags):
    return bool(tags.get("addr:full") or tags.get("addr:street") or tags.get("addr:place"))


def _osm_address_score(tags, distance):
    score = 0
    if tags.get("addr:full"):
        score += 8
    if tags.get("addr:housenumber"):
        score += 5
    if tags.get("addr:street"):
        score += 4
    if tags.get("addr:place"):
        score += 3
    if tags.get("addr:postcode"):
        score += 2
    return score - (distance / 250)


def _nearest_postcode(latitude, longitude, elements):
    candidates = []
    for element in elements:
        postcode = (element.get("tags") or {}).get("addr:postcode")
        if not postcode:
            continue
        distance = _element_distance(latitude, longitude, element)
        if distance is not None:
            candidates.append((distance, postcode))
    return sorted(candidates)[0][1] if candidates else None


def _format_osm_address_tags(tags, base_address, nearby_postcode=None):
    if tags.get("addr:full"):
        specific_parts = _split_address_text(tags.get("addr:full"))
    else:
        specific_parts = []
        if tags.get("addr:housenumber") and tags.get("addr:street"):
            specific_parts.append(f"{tags.get('addr:housenumber')}, {tags.get('addr:street')}")
        else:
            _append_unique(specific_parts, tags.get("addr:housenumber"))
            _append_unique(specific_parts, tags.get("addr:street"))
        for part in _split_address_text(tags.get("addr:place")):
            _append_unique(specific_parts, part)

    city = tags.get("addr:city") or _first_value(base_address, ["city", "town", "municipality"])
    state = tags.get("addr:state") or base_address.get("state")
    postcode = tags.get("addr:postcode") or nearby_postcode
    country = tags.get("addr:country") or base_address.get("country")
    parts = []
    for value in specific_parts:
        _append_unique(parts, value)
    for value in [_city_postcode(city, postcode) or city, state, country]:
        _append_unique(parts, value)
    return ", ".join(parts)


def _split_address_text(value):
    if not value:
        return []
    return [part.strip() for part in str(value).split(",") if part and part.strip()]


def _city_postcode(city, postcode):
    return f"{city} {postcode}" if city and postcode else None


def _first_value(mapping, keys):
    for key in keys:
        value = mapping.get(key)
        if value:
            return str(value).strip()
    return None


def _append_unique(parts, value):
    value = str(value).strip() if value is not None else ""
    if not value:
        return
    normalized = _normalize_address_part(value)
    if normalized and normalized not in {_normalize_address_part(part) for part in parts}:
        parts.append(value)


def _normalize_address_part(value):
    return " ".join(str(value).lower().replace(".", "").split())


def _element_distance(latitude, longitude, element):
    element_latitude = element.get("lat") or (element.get("center") or {}).get("lat")
    element_longitude = element.get("lon") or (element.get("center") or {}).get("lon")
    if element_latitude is None or element_longitude is None:
        return None
    return _haversine_distance(latitude, longitude, float(element_latitude), float(element_longitude))


def _haversine_distance(latitude, longitude, other_latitude, other_longitude):
    radius = 6371000
    lat_delta = math.radians(other_latitude - latitude)
    lon_delta = math.radians(other_longitude - longitude)
    a = (
        math.sin(lat_delta / 2) ** 2
        + math.cos(math.radians(latitude))
        * math.cos(math.radians(other_latitude))
        * math.sin(lon_delta / 2) ** 2
    )
    return radius * 2 * math.asin(math.sqrt(a))


def _visit_fields():
    return [
        "name",
        "employee",
        "employee_name",
        "visit_date",
        "customer_type",
        "customer",
        "new_customer",
        "customer_name",
        "contact_person",
        "address",
        "visit_type",
        "visit_purpose",
        "remarks",
        "status",
        "planned_latitude",
        "planned_longitude",
        "checkin_latitude",
        "checkin_longitude",
        "checkin_address",
        "checkin_time",
        "checkout_latitude",
        "checkout_longitude",
        "checkout_address",
        "checkout_time",
        "cancelled_by",
        "cancelled_time",
        "cancellation_reason",
    ]

def validate_checkin(doc, method):
    """Hooked into Employee Checkin's validate event via hooks.py
    This adds duplicate/state protection without changing selfie/GPS capture."""
    if not doc.employee or doc.log_type not in ("IN", "OUT"):
        return

    attendance_date = getdate(doc.time or now_datetime())
    _lock_employee(doc.employee)
    flags = getattr(doc, "flags", None) or {}
    if flags.get("attendance_regularization_request"):
        source_checkin = flags.get("regularization_shift_source")
        if doc.log_type == "OUT" and source_checkin:
            _apply_regularization_shift_context(doc, source_checkin)
        return
    if doc.get("custom_checkin_source") == "PWA Selfie App":
        if doc.is_new() and frappe.db.get_value("Employee", doc.employee, "user_id") != frappe.session.user:
            frappe.throw(_("You can only record PWA attendance for yourself."), frappe.PermissionError)
        if doc.is_new() and doc.attendance:
            frappe.throw(_("PWA attendance links are managed by the server."), frappe.PermissionError)
        if not doc.shift or not doc.shift_start:
            frappe.throw(_("A valid shift is required to record PWA attendance."))
        if doc.is_new() and cint(doc.skip_auto_attendance):
            frappe.throw(_("PWA punches cannot skip attendance processing."))
        shift_date = getdate(doc.shift_start)
        _validate_normal_punch(
            doc.employee,
            doc.log_type,
            shift_date,
            exclude_checkin=doc.name if not doc.is_new() else None,
        )
        _validate_pwa_punch_sequence(doc, exclude_checkin=doc.name if not doc.is_new() else None)
        return
    _validate_normal_punch(
        doc.employee,
        doc.log_type,
        attendance_date,
        exclude_checkin=doc.name if not doc.is_new() else None,
        exclude_request=doc.flags.get("attendance_regularization_request"),
    )
