"""Excel report generator with multiple tabs, styling, and hyperlinks."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from ..models import BUCKET_FREELANCE, BUCKET_REMOTE, BUCKET_VN, Job

# Theme colors
NAVY_HEADER = "1F3A5F"
TEXT_WHITE = "FFFFFF"
LIGHT_GRAY_FILL = "F8F9FA"
GREEN_NEW_FILL = "D1E7DD"
GREEN_NEW_FONT = "0F5132"
HIGH_MATCH_FILL = "D4EDDA"
MID_MATCH_FILL = "FFF3CD"
LOW_MATCH_FILL = "F8D7DA"
BORDER_GRAY = "E0E0E0"


def _apply_border(cell):
    thin = Side(border_style="thin", color=BORDER_GRAY)
    cell.border = Border(top=thin, left=thin, right=thin, bottom=thin)


def _setup_sheet(ws, title: str, jobs: list[Job]):
    ws.title = title
    ws.views.sheetView[0].showGridLines = True

    headers = [
        "Match %", "Status", "Job Title", "Company", "Work Mode",
        "Location", "Salary", "Level", "Matched Skills", "Skill Gaps",
        "Domain", "Sources", "Link", "Notes / Flags"
    ]
    ws.append(headers)

    header_font = Font(name="Calibri", size=11, bold=True, color=TEXT_WHITE)
    header_fill = PatternFill(start_color=NAVY_HEADER, end_color=NAVY_HEADER, fill_type="solid")
    header_align = Alignment(horizontal="center", vertical="center", wrap_text=True)

    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = header_align
        _apply_border(cell)

    ws.row_dimensions[1].height = 26

    # Data rows
    for r_idx, job in enumerate(jobs, start=2):
        custom_status = getattr(job, "status", "")
        if custom_status and custom_status not in ("new", ""):
            status_text = custom_status.upper()
        else:
            status_text = "NEW" if job.is_new else "SEEN"

        sources_str = ", ".join(job.all_sources)
        matched_str = ", ".join(job.matched_skills[:8])
        gaps_str = ", ".join(job.gaps[:6])
        domains_str = ", ".join(job.domains)
        notes_str = getattr(job, "notes", "")
        flags_str = ", ".join(job.flags)
        if notes_str:
            flags_str = f"[{notes_str}] {flags_str}".strip()

        row_data = [
            f"{job.match_pct}%",
            status_text,
            job.title,
            job.company,
            job.work_mode or ("Remote" if job.bucket == BUCKET_REMOTE else "Onsite/Hybrid"),
            job.location or "HCMC",
            job.salary or "Not listed",
            job.level or "?",
            matched_str or "-",
            gaps_str or "-",
            domains_str or "-",
            sources_str,
            "View Job",
            flags_str or "-"
        ]
        ws.append(row_data)

        # Style cells
        ws.row_dimensions[r_idx].height = 22

        # 1. Match % cell styling
        cell_match = ws.cell(row=r_idx, column=1)
        cell_match.alignment = Alignment(horizontal="center", vertical="center")
        cell_match.font = Font(name="Calibri", size=11, bold=True)
        if job.match_pct >= 75:
            cell_match.fill = PatternFill(start_color=HIGH_MATCH_FILL, fill_type="solid")
        elif job.match_pct >= 50:
            cell_match.fill = PatternFill(start_color=MID_MATCH_FILL, fill_type="solid")
        else:
            cell_match.fill = PatternFill(start_color=LOW_MATCH_FILL, fill_type="solid")

        # 2. Status cell (NEW vs SEEN)
        cell_status = ws.cell(row=r_idx, column=2)
        cell_status.alignment = Alignment(horizontal="center", vertical="center")
        if job.is_new:
            cell_status.fill = PatternFill(start_color=GREEN_NEW_FILL, fill_type="solid")
            cell_status.font = Font(name="Calibri", size=10, bold=True, color=GREEN_NEW_FONT)
        else:
            cell_status.font = Font(name="Calibri", size=10, color="6C757D")

        # Title cell
        cell_title = ws.cell(row=r_idx, column=3)
        cell_title.font = Font(name="Calibri", size=11, bold=True)
        cell_title.alignment = Alignment(vertical="center")

        # Hyperlink on Link column
        cell_link = ws.cell(row=r_idx, column=13)
        if job.url:
            cell_link.hyperlink = job.url
            cell_link.font = Font(name="Calibri", size=10, color="0D6EFD", underline="single")
        cell_link.alignment = Alignment(horizontal="center", vertical="center")

        # Generic cell borders & alignment
        for col_idx in range(1, len(headers) + 1):
            c = ws.cell(row=r_idx, column=col_idx)
            _apply_border(c)
            if col_idx not in (1, 2, 3, 13):
                c.alignment = Alignment(vertical="center")

    # Auto-adjust column widths
    for col_idx in range(1, len(headers) + 1):
        col_letter = get_column_letter(col_idx)
        max_len = max(len(str(ws.cell(row=r, column=col_idx).value or "")) for r in range(1, len(jobs) + 2))
        ws.column_dimensions[col_letter].width = min(max(max_len + 3, 12), 40)

    # Specific column adjustments
    ws.column_dimensions["A"].width = 11  # Match %
    ws.column_dimensions["B"].width = 10  # Status
    ws.column_dimensions["C"].width = 36  # Title
    ws.column_dimensions["D"].width = 24  # Company
    ws.column_dimensions["M"].width = 12  # Link

    # Freeze header row & add auto-filter
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(headers))}{len(jobs) + 1}"


def _setup_health_sheet(ws, health_data: list[dict[str, Any]]):
    ws.title = "Source Health"
    ws.views.sheetView[0].showGridLines = True

    headers = ["Source", "Status", "Jobs Found", "Runtime (s)", "Details / Error"]
    ws.append(headers)

    header_font = Font(name="Calibri", size=11, bold=True, color=TEXT_WHITE)
    header_fill = PatternFill(start_color=NAVY_HEADER, end_color=NAVY_HEADER, fill_type="solid")
    header_align = Alignment(horizontal="center", vertical="center")

    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = header_align
        _apply_border(cell)

    ws.row_dimensions[1].height = 25

    for r_idx, item in enumerate(health_data, start=2):
        row_vals = [
            item.get("source", ""),
            item.get("status", ""),
            item.get("count", 0),
            round(item.get("duration", 0), 2),
            item.get("error", "-") or "-"
        ]
        ws.append(row_vals)
        ws.row_dimensions[r_idx].height = 20

        cell_status = ws.cell(row=r_idx, column=2)
        cell_status.alignment = Alignment(horizontal="center", vertical="center")
        cell_status.font = Font(name="Calibri", size=10, bold=True)
        if item.get("status") == "OK":
            cell_status.fill = PatternFill(start_color=HIGH_MATCH_FILL, fill_type="solid")
        else:
            cell_status.fill = PatternFill(start_color=LOW_MATCH_FILL, fill_type="solid")

        for col_idx in range(1, len(headers) + 1):
            _apply_border(ws.cell(row=r_idx, column=col_idx))

    for col_idx in range(1, len(headers) + 1):
        col_letter = get_column_letter(col_idx)
        ws.column_dimensions[col_letter].width = 22
    ws.column_dimensions["E"].width = 45


def generate_excel_report(
    jobs: list[Job],
    health_data: list[dict[str, Any]],
    output_path: str | Path,
    top_picks_count: int = 15
) -> Path:
    wb = Workbook()
    wb.remove(wb.active)  # remove default sheet

    # Sort all by match % descending
    sorted_all = sorted(jobs, key=lambda j: j.match_pct, reverse=True)

    # 1. Top Picks
    ws_top = wb.create_sheet()
    _setup_sheet(ws_top, "Top Picks", sorted_all[:top_picks_count])

    # 2. Vietnam
    vn_jobs = [j for j in sorted_all if j.bucket == BUCKET_VN]
    ws_vn = wb.create_sheet()
    _setup_sheet(ws_vn, "Vietnam (HCMC)", vn_jobs)

    # 3. Remote
    remote_jobs = [j for j in sorted_all if j.bucket == BUCKET_REMOTE]
    ws_remote = wb.create_sheet()
    _setup_sheet(ws_remote, "Remote (Global)", remote_jobs)

    # 4. Freelance
    freelance_jobs = [j for j in sorted_all if j.bucket == BUCKET_FREELANCE]
    ws_free = wb.create_sheet()
    _setup_sheet(ws_free, "Freelance & Gigs", freelance_jobs)

    # 5. Source Health
    ws_health = wb.create_sheet()
    _setup_health_sheet(ws_health, health_data)

    out_file = Path(output_path)
    out_file.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out_file)
    return out_file
