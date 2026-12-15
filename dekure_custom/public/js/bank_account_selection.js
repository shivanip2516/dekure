(function () {
	"use strict";

	const accountNumbers = ["070927000000206", "070980600000099"];
	const doctypes = [
		"Quotation",
		"Sales Order",
		"Delivery Note",
		"Sales Invoice",
		"Purchase Order",
		"Purchase Receipt",
		"Purchase Invoice",
	];

	function setBankAccountQuery(frm) {
		frm.set_query("custom_print_bank_account", function () {
			return {
				filters: {
					company: frm.doc.company,
					bank_account_no: ["in", accountNumbers],
					disabled: 0,
				},
			};
		});
	}

	function setAutomaticBankAccount(frm) {
		if (frm.__dekureBankAccountManual || !frm.doc.currency) return;

		frm.__dekureSettingBankAccount = true;
		frappe.call({
			method: "dekure_custom.bank_account.get_default_print_bank_account_for_currency",
			args: { currency: frm.doc.currency, company: frm.doc.company },
			callback: function (response) {
				if (response.message && !frm.__dekureBankAccountManual) {
					frm.set_value("custom_print_bank_account", response.message);
				}
				frm.__dekureSettingBankAccount = false;
			},
			error: function () {
				frm.__dekureSettingBankAccount = false;
			},
		});
	}

	function register(doctype) {
		frappe.ui.form.on(doctype, {
			onload: function (frm) {
				setBankAccountQuery(frm);
				if (frm.is_new() && !frm.doc.custom_print_bank_account) {
					setAutomaticBankAccount(frm);
				}
			},
			refresh: setBankAccountQuery,
			company: setBankAccountQuery,
			currency: setAutomaticBankAccount,
			custom_print_bank_account: function (frm) {
				if (!frm.__dekureSettingBankAccount) {
					frm.__dekureBankAccountManual = true;
				}
			},
		});
	}

	doctypes.forEach(register);

	const referenceDoctypes = ["Purchase Receipt", "Purchase Invoice"];
	const referenceFields = {
		"Purchase Receipt": [
			["custom_po_number", "custom_po_reference_manual", "po_number"],
			["custom_po_date", "custom_po_reference_manual", "po_date"],
		],
		"Purchase Invoice": [
			["custom_po_number", "custom_po_reference_manual", "po_number"],
			["custom_po_date", "custom_po_reference_manual", "po_date"],
			[
				"custom_purchase_receipt_number",
				"custom_purchase_receipt_reference_manual",
				"pr_number",
			],
			[
				"custom_purchase_receipt_date",
				"custom_purchase_receipt_reference_manual",
				"pr_date",
			],
		],
	};

	function refreshPurchaseReferences(frm) {
		if (!referenceDoctypes.includes(frm.doctype) || frm.__dekureRefreshingReferences) return;
		frm.__dekureRefreshingReferences = true;
		frappe.call({
			method: "dekure_custom.purchase_references.get_purchase_references",
			args: { doc: frm.doc },
			callback: function (response) {
				const expected = response.message || {};
				const previous = frm.__dekureLastPurchaseReferences || {};
				const setting = frm.__dekureSettingPurchaseReferences;
				frm.__dekureSettingPurchaseReferences = true;

				referenceFields[frm.doctype].forEach(function ([fieldname, manualField, key]) {
					if (frm.doc[manualField]) return;
					const current = frm.doc[fieldname] || "";
					const old = previous[key];
					if (current && old !== undefined && current !== old && current !== expected[key]) {
						frm.doc[manualField] = 1;
						frm.refresh_field(manualField);
						return;
					}
					if (!current || old === undefined || current === old) {
						frm.set_value(fieldname, expected[key] || "");
					}
				});

				frm.__dekureLastPurchaseReferences = expected;
				frm.__dekureSettingPurchaseReferences = setting;
				frm.__dekureRefreshingReferences = false;
			},
			error: function () {
				frm.__dekureRefreshingReferences = false;
			},
		});
	}

	function registerPurchaseReferenceEvents(doctype) {
		frappe.ui.form.on(doctype, {
			onload_post_render: refreshPurchaseReferences,
			refresh: refreshPurchaseReferences,
			custom_po_number: function (frm) {
				if (!frm.__dekureSettingPurchaseReferences) {
					frm.set_value("custom_po_reference_manual", 1);
				}
			},
			custom_po_date: function (frm) {
				if (!frm.__dekureSettingPurchaseReferences) {
					frm.set_value("custom_po_reference_manual", 1);
				}
			},
			custom_purchase_receipt_number: function (frm) {
				if (!frm.__dekureSettingPurchaseReferences) {
					frm.set_value("custom_purchase_receipt_reference_manual", 1);
				}
			},
			custom_purchase_receipt_date: function (frm) {
				if (!frm.__dekureSettingPurchaseReferences) {
					frm.set_value("custom_purchase_receipt_reference_manual", 1);
				}
			},
		});
	}

	referenceDoctypes.forEach(registerPurchaseReferenceEvents);

	frappe.ui.form.on("Purchase Receipt Item", {
		purchase_order: refreshPurchaseReferences,
	});

	frappe.ui.form.on("Purchase Invoice Item", {
		purchase_order: refreshPurchaseReferences,
		purchase_receipt: refreshPurchaseReferences,
	});
})();
