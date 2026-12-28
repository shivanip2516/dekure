(function () {
	"use strict";

	if (!frappe.views || !frappe.views.InteractionComposer) return;
	const Composer = frappe.views.InteractionComposer;
	if (Composer.prototype.__dekure_lead_task_extended) return;
	Composer.prototype.__dekure_lead_task_extended = true;

	const original_get_fields = Composer.prototype.get_fields;
	const original_make = Composer.prototype.make;
	const original_create_interaction = Composer.prototype.create_interaction;

	function is_lead_composer(composer) {
		return composer.frm && composer.frm.doc && composer.frm.doc.doctype === "Lead";
	}

	function customer_name(lead) {
		return lead.company_name || lead.lead_name || [lead.first_name, lead.last_name].filter(Boolean).join(" ");
	}

	function set_reference_query(composer) {
		if (!is_lead_composer(composer) || !composer.dialog) return;
		const field = composer.dialog.get_field("custom_reference_document");
		if (!field) return;
		field.get_query = () => ({
			query: "dekure_custom.lead_task.lead_reference_query",
			filters: {
				lead: composer.frm.doc.name,
				reference_type: composer.dialog.get_value("custom_reference_type"),
			},
		});
	}

	Composer.prototype.get_fields = function () {
		const fields = original_get_fields.apply(this, arguments);
		if (!is_lead_composer(this)) return fields;
		return fields.concat([
			{
				label: __("Customer Name"),
				fieldtype: "Data",
				fieldname: "custom_customer_name",
				default: customer_name(this.frm.doc),
				read_only: 1,
			},
			{
				label: __("Reference Type"),
				fieldtype: "Select",
				fieldname: "custom_reference_type",
				options: "Prospect\nQuotation\nOpportunity",
				onchange: () => {
					this.dialog.set_value("custom_reference_document", "");
					set_reference_query(this);
					frappe.call({
						method: "dekure_custom.lead_task.lead_reference_query",
						args: {
							doctype: this.dialog.get_value("custom_reference_type"),
							txt: "",
							searchfield: "name",
							start: 0,
							page_len: 20,
							filters: {
								lead: this.frm.doc.name,
								reference_type: this.dialog.get_value("custom_reference_type"),
							},
						},
						callback: (r) => {
							if (!r.exc && (!r.message || !r.message.length)) {
								frappe.show_alert({ message: __("No related records found for this Lead."), indicator: "orange" });
							}
						},
					});
				},
			},
			{
				label: __("Reference Document"),
				fieldtype: "Dynamic Link",
				fieldname: "custom_reference_document",
				options: "custom_reference_type",
			},
		]);
	};

	Composer.prototype.make = function () {
		const result = original_make.apply(this, arguments);
		set_reference_query(this);
		return result;
	};

	Composer.prototype.create_interaction = function (btn, form_values, selected_attachments) {
		if (!is_lead_composer(this)) return original_create_interaction.apply(this, arguments);
		const lead = this.frm.doc.name;
		const reference_type = form_values.custom_reference_type;
		const reference_document = form_values.custom_reference_document;
		const validate = reference_document
			? frappe.call({
				method: "dekure_custom.lead_task.validate_lead_task_reference",
				args: { lead, reference_type, reference_document },
			})
			: Promise.resolve();
		const base_values = { ...form_values };
		delete base_values.custom_customer_name;
		delete base_values.custom_reference_type;
		delete base_values.custom_reference_document;
		return validate.then(() => original_create_interaction.call(this, btn, base_values, selected_attachments)).then((response) => {
			if (!response || response.exc || !response.message) return response;
			return frappe.db.set_value("ToDo", response.message.name, {
				custom_customer_name: form_values.custom_customer_name || customer_name(this.frm.doc),
				custom_reference_type: reference_type || "",
				custom_reference_document: reference_document || "",
			});
		});
	};
})();
