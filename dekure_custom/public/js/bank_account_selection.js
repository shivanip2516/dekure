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
})();
