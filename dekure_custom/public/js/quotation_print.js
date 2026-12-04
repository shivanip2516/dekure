(function () {
	const print_view = frappe.ui.form?.PrintView;
	if (!print_view?.prototype?.set_default_print_format) return;

	const original_set_default_print_format = print_view.prototype.set_default_print_format;
	if (original_set_default_print_format.__dekure_lead_quotation_format) return;

	const set_default_print_format = function () {
		if (this.frm?.doctype === "Quotation" && this.frm.doc?.quotation_to === "Lead") {
			this.set_print_format_value("DI Quotation for Lead");
			return;
		}

		return original_set_default_print_format.apply(this, arguments);
	};

	set_default_print_format.__dekure_lead_quotation_format = true;
	print_view.prototype.set_default_print_format = set_default_print_format;
})();
