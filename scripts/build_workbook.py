"""把调研 CSV 汇总成便于浏览的 Excel 工作簿。"""
from __future__ import annotations

from pathlib import Path

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

ROOT = Path(__file__).resolve().parents[1]


SHEETS = [
    ("数据源", ROOT / "research" / "data_sources.csv"),
    ("字段族", ROOT / "research" / "data_catalog_fields.csv"),
    ("预测算法", ROOT / "research" / "algorithms.csv"),
    ("开源仓库", ROOT / "research" / "github_repos.csv"),
    ("论文", ROOT / "research" / "papers.csv"),
    ("合成Demo", ROOT / "outputs" / "demo_summary.csv"),
]


def main() -> None:
    out = ROOT / "deliverables" / "A股数据与预测算法目录.xlsx"
    out.parent.mkdir(parents=True, exist_ok=True)
    wb = Workbook()
    wb.remove(wb.active)
    header_fill = PatternFill("solid", fgColor="1F4E78")
    header_font = Font(color="FFFFFF", bold=True)
    alt_fill = PatternFill("solid", fgColor="F2F7FB")
    for name, path in SHEETS:
        df = pd.read_csv(path, dtype=str, keep_default_na=False)
        ws = wb.create_sheet(name)
        ws.append(list(df.columns))
        for _, row in df.iterrows():
            ws.append([str(x) for x in row.tolist()])
        for cell in ws[1]:
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        ws.freeze_panes = "A2"
        ws.auto_filter.ref = ws.dimensions
        widths = []
        for col_idx, col in enumerate(df.columns, 1):
            vals = [str(col)] + df[col].astype(str).tolist()
            width = min(60, max(10, max(len(v) for v in vals) * 1.4))
            widths.append(width)
            ws.column_dimensions[get_column_letter(col_idx)].width = width
            for r in range(2, ws.max_row + 1):
                cell = ws.cell(row=r, column=col_idx)
                cell.alignment = Alignment(vertical="top", wrap_text=True)
                if r % 2 == 0:
                    cell.fill = alt_fill
        ws.row_dimensions[1].height = 30
    wb.save(out)
    print(f"saved: {out}")


if __name__ == "__main__":
    main()
