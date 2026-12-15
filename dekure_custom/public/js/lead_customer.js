(function () {
	"use strict";

	const sourceField = "utm_source";
	const customerField = "customer";
	let requestId = 0;

	function fetchCustomer(customer) {
		if (!customer) return Promise.resolve({ values: {} });
		return new Promise(function (resolve, reject) {
			frappe.call({
				method: "dekure_custom.lead_customer.get_customer_lead_data",
				args: { customer: customer },
				callback: (response) => resolve(response.message || { values: {} }),
				error: reject,
			});
		});
	}

	function clearOrPreserve(frm, oldValues, newValues) {
		new Set(Object.keys(oldValues).concat(Object.keys(newValues))).forEach(function (fieldname) {
			const current = frm.doc[fieldname];
			const old = oldValues[fieldname];
			if (current === old || !current) {
				frm.set_value(fieldname, newValues[fieldname] || "");
			}
		});
	}

	function updateFromCustomer(frm, oldCustomer) {
		if (frm.doc[sourceField] !== "Existing Customer" || !frm.doc[customerField]) return;
		const id = ++requestId;
		Promise.all([fetchCustomer(oldCustomer), fetchCustomer(frm.doc[customerField])]).then(function (responses) {
			if (id !== requestId) return;
			const oldValues = responses[0].values || {};
			const newValues = responses[1].values || {};
			clearOrPreserve(frm, oldValues, newValues);
			frm.__dekureLeadCustomerValues = newValues;
		});
	}

	frappe.ui.form.on("Lead", {
		onload: function (frm) {
			frm.__dekurePreviousLeadCustomer = frm.doc[customerField];
			if (frm.doc[sourceField] === "Existing Customer" && frm.doc[customerField]) {
				updateFromCustomer(frm, null);
			}
		},
		utm_source: function (frm) {
			if (frm.doc[sourceField] === "Existing Customer") {
				updateFromCustomer(frm, null);
				return;
			}
			const id = ++requestId;
			const oldCustomer = frm.__dekurePreviousLeadCustomer;
			frm.__dekurePreviousLeadCustomer = null;
			if (oldCustomer) {
				fetchCustomer(oldCustomer).then(function (response) {
					if (id === requestId) clearOrPreserve(frm, response.values || {}, {});
				});
			}
			if (frm.doc[customerField]) frm.set_value(customerField, "");
		},
		customer: function (frm) {
			const oldCustomer = frm.__dekurePreviousLeadCustomer;
			frm.__dekurePreviousLeadCustomer = frm.doc[customerField];
			if (frm.doc[sourceField] === "Existing Customer" && frm.doc[customerField]) {
				updateFromCustomer(frm, oldCustomer);
			}
		},
	});
})();
