// Refresh the Desk bell after deletion without firing the "notification" event,
// which Frappe treats as a new notification and increments the unread count.
$(document).on("app_ready", () => {
	const get_notification_view = () => frappe.app?.sidebar?.notifications?.tabs?.notifications;
	const is_read = (notification) =>
		notification?.read === 1 || notification?.read === "1" || notification?.read === true;
	const remove_read_from_cache = (view) => {
		if (!view?.dropdown_items) return;
		view.dropdown_items = view.dropdown_items.filter((notification) => !is_read(notification));
	};

	function install_read_notification_filter() {
		const view = get_notification_view();
		if (!view || view.__dekure_read_notification_filter) return;

		const render_notifications_dropdown = view.render_notifications_dropdown;
		view.render_notifications_dropdown = function () {
			remove_read_from_cache(this);
			return render_notifications_dropdown.apply(this, arguments);
		};

		const insert_into_dropdown = view.insert_into_dropdown;
		view.insert_into_dropdown = function () {
			remove_read_from_cache(this);
			if (!this.dropdown_items?.length) {
				return this.render_notifications_dropdown();
			}
			return insert_into_dropdown.apply(this, arguments);
		};

		view.__dekure_read_notification_filter = true;
	}

	install_read_notification_filter();

	if (!document.__dekure_notification_click_handler && document.addEventListener) {
		// Native Frappe opens the link but does not mark an individual log read.
		// Capture the click before the anchor's native handler so the read request
		// completes before navigation, without deleting the historical log.
		document.addEventListener("click", async (event) => {
			const item = event.target.closest?.("a.notification-item");
			if (!item || !item.classList.contains("unread")) return;

			const name = item.dataset.name;
			const href = item.href;
			if (!name) return;

			event.preventDefault();
			event.stopPropagation();
			try {
				await frappe.call(
					"frappe.desk.doctype.notification_log.notification_log.mark_as_read",
					{ docname: name }
				);

				const view = get_notification_view();
				if (view?.dropdown_items) {
					view.dropdown_items = view.dropdown_items.filter(
						(notification) => notification.name !== name && !is_read(notification)
					);
				}
				item.remove();
				const count = Math.max(0, Number(frappe.boot.notification_unread_count || 0) - 1);
				frappe.boot.notification_unread_count = count;
				$(".notification-count").each(function () {
					$(this).text(count > 99 ? "99+" : count);
					$(this).toggleClass("hidden", count === 0);
				});
				window.location.assign(href);
			} catch (error) {
				frappe.msgprint(__("The notification could not be marked as read. Please try again."));
			}
		}, true);
		document.__dekure_notification_click_handler = true;
	}

	let revision = 0;
	frappe.realtime.on("dekure_expense_notifications_cleared", async () => {
		install_read_notification_filter();
		const current = ++revision;
		const view = get_notification_view();
		if (!view) return;
		const [list, count] = await Promise.all([
			frappe.call({
				method: "frappe.desk.doctype.notification_log.notification_log.get_notification_logs",
				args: { limit: view.max_length },
				type: "POST",
			}),
			frappe.call({
				method: "frappe.client.get_count",
				args: {
					doctype: "Notification Log",
					filters: { for_user: frappe.session.user, read: 0 },
				},
				type: "POST",
			}),
		]);
		if (current !== revision || !list.message) return;
		frappe.update_user_info(list.message.user_info);
		view.dropdown_items = list.message.notification_logs;
		view.container.empty();
		view.render_notifications_dropdown();
		view.update_count_badge(count.message);
		frappe.boot.notification_unread_count = count.message;
		if (!count.message) view.toggle_notification_icon(true);
	});
});
