"""Excel export helpers for chart data."""
from __future__ import annotations

from io import BytesIO
import re
import pandas as pd


def dataframe_to_excel(frame: pd.DataFrame, sheet_name: str = "Chart data") -> bytes:
    """Return an Excel workbook with one formatted sheet containing the chart data."""
    if frame is None:
        frame = pd.DataFrame()
    safe_sheet = re.sub(r"[\\/*?:\[\]]", "_", sheet_name)[:31] or "Chart data"
    output = BytesIO()
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        frame.to_excel(writer, index=False, sheet_name=safe_sheet)
        worksheet = writer.sheets[safe_sheet]
        worksheet.freeze_panes = "A2"
        worksheet.auto_filter.ref = worksheet.dimensions
        for column_cells in worksheet.columns:
            values = [len(str(cell.value or "")) for cell in column_cells]
            width = min(max(max(values, default=10) + 2, 12), 38)
            worksheet.column_dimensions[column_cells[0].column_letter].width = width
    output.seek(0)
    return output.getvalue()
