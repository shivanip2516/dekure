"""Remove obsolete Remarks customizations without touching ERPNext core."""

from dekure_custom.setup import ensure_remarks_customizations


def execute():
	ensure_remarks_customizations()
