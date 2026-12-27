import io
from datetime import date, datetime

from fastapi.responses import StreamingResponse
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter


def xlsx_response(wb: Workbook, filename: str) -> StreamingResponse:
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return StreamingResponse(
        buf,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


def build_sheet(title: str, headers: list[str], rows, widths: list[int] | None = None) -> Workbook:
    wb = Workbook(write_only=True)
    ws = wb.create_sheet(title)
    for i, w in enumerate(widths or [], start=1):
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.freeze_panes = "A2"
    from openpyxl.cell import WriteOnlyCell

    hdr = []
    for h in headers:
        c = WriteOnlyCell(ws, value=h)
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="0B1F3A")
        hdr.append(c)
    ws.append(hdr)
    for r in rows:
        ws.append([v.replace(tzinfo=None) if isinstance(v, datetime) and v.tzinfo else v for v in r])
    return wb


def read_rows(content: bytes) -> list[dict]:
    """Read first sheet; header row normalised to lower-case keys."""
    wb = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    ws = wb.worksheets[0]
    it = ws.iter_rows(values_only=True)
    try:
        header = [str(h).strip().lower() if h is not None else "" for h in next(it)]
    except StopIteration:
        return []
    out = []
    for idx, row in enumerate(it, start=2):
        if row is None or all(v in (None, "") for v in row):
            continue
        rec = {"_row": idx}
        for k, v in zip(header, row):
            if not k:
                continue
            if isinstance(v, float) and v.is_integer():
                v = int(v)
            if isinstance(v, (datetime, date)):
                v = v.isoformat()
            rec[k] = str(v).strip() if v is not None else ""
        out.append(rec)
    return out
