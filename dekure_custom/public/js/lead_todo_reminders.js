$(document).on("app_ready", () => {
	const POLL_INTERVAL_MS = 60 * 1000;
	const REMINDER_INTERVAL_MS = 180 * 60 * 1000;
	let reminders = [];
	let dialog;
	let nextReminderTimer;

	const scheduleNextReminder = () => {
		window.clearTimeout(nextReminderTimer);
		nextReminderTimer = window.setTimeout(checkForReminder, REMINDER_INTERVAL_MS);
	};

	const showReminder = (newReminders) => {
		reminders = newReminders;
		const claimToken = newReminders[0]?.claim_token;

			const formatDueDate = (date) => {
				if (!date) return "";
				const [year, month, day] = date.split("-").map(Number);
				return new Intl.DateTimeFormat(frappe.boot.lang || "en", {
					day: "2-digit",
					month: "short",
					year: "numeric",
				}).format(new Date(Date.UTC(year, month - 1, day)));
			};

			const plainDescription = (description) =>
				strip_html(description || "")
					.replace(/\s+/g, " ")
					.trim();

			const dueBadge = (task) => {
				const today = frappe.datetime.now_date();
				const overdue = task.due_date < today;
				return overdue
					? `<span class="dekure-lead-todo-badge dekure-lead-todo-badge-overdue">${frappe.utils.icon("alert-circle", "xs")} ${__("Overdue")}</span>`
					: `<span class="dekure-lead-todo-badge dekure-lead-todo-badge-today">${frappe.utils.icon("clock", "xs")} ${__("Due Today")}</span>`;
			};

			const render = () => `
				<div class="dekure-lead-todo-list">
					${reminders
						.map(
							(task) => `
								<div class="dekure-lead-todo-card" data-todo="${frappe.utils.escape_html(task.todo)}">
									<div class="dekure-lead-todo-card-header">
										<div class="dekure-lead-todo-lead-name">${frappe.utils.escape_html(task.lead_name)}</div>
										${dueBadge(task)}
									</div>
									<div class="dekure-lead-todo-task-name">${frappe.utils.escape_html(plainDescription(task.description))}</div>
									<div class="dekure-lead-todo-card-footer">
										<span>${frappe.utils.icon("calendar", "xs")} ${frappe.utils.escape_html(formatDueDate(task.due_date))}</span>
										<button class="btn btn-sm btn-primary dekure-open-lead" data-lead="${frappe.utils.escape_html(task.lead_id)}">${__("Open Lead")}</button>
									</div>
								</div>
							`,
						)
						.join("")}
				</div>
			`;

			if (!dialog) {
				dialog = new frappe.ui.Dialog({
					title: __("Lead Follow-up Reminder"),
					fields: [{ fieldtype: "HTML", fieldname: "reminders" }],
					primary_action_label: __("Close"),
					primary_action: () => dialog.hide(),
				});

				dialog.$wrapper.addClass("dekure-lead-todo-dialog");
				dialog.$wrapper.find(".modal-title").html(`
					<span class="dekure-lead-todo-title-icon">${frappe.utils.icon("bell", "sm")}</span>
					<span>${__("Lead Follow-up Reminder")}</span>
					<span class="dekure-lead-todo-title-count">${reminders.length}</span>
				`);

				dialog.fields_dict.reminders.$wrapper.on("click", ".dekure-open-lead", function () {
					dialog.hide();
					frappe.set_route("Form", "Lead", $(this).data("lead"));
				});
			}

			const updateCount = () =>
				dialog.$wrapper.find(".dekure-lead-todo-title-count").text(reminders.length);
			const refresh = () => {
				dialog.fields_dict.reminders.$wrapper.html(render());
				updateCount();
			};

		refresh();
		if (!dialog.$wrapper.is(":visible")) dialog.show();
		if (!claimToken) return;

		const acknowledgeDisplay = () => {
			frappe.call({
				method: "dekure_custom.lead_todo_reminders.record_lead_todo_reminder_displayed",
				type: "POST",
				args: { claim_token: claimToken },
				callback: (response) => {
					if (response.message) {
						scheduleNextReminder();
					} else {
						window.setTimeout(acknowledgeDisplay, 5000);
					}
				},
			});
		};

		acknowledgeDisplay();
	};

	const checkForReminder = () => {
		frappe.call({
			method: "dekure_custom.lead_todo_reminders.get_due_lead_todo_reminders",
			type: "POST",
			callback: (response) => {
				if (!response.message?.length) return;
				showReminder(response.message);
			},
		});
	};

	checkForReminder();
	window.setInterval(checkForReminder, POLL_INTERVAL_MS);
});
