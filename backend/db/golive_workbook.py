"""Write the go-live data workbook: one sheet per Data Import kind, built from the importer's own
column definitions (so it always matches what Master Data -> Data Import accepts).

    python -m db.golive_workbook /tmp/renata-go-live-data.xlsx

Each data sheet has only the header row and one example row (delete it before loading); the column
help is on the "Column guide" sheet, so the data sheets load as they are.
Save each sheet as its own .xlsx or .csv file when loading, in the order of the "Read me" sheet.
"""
import sys

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from app.services.import_service import KINDS

ORDER = ["products", "customers", "routes", "route_stops", "employees", "opening_stock"]
SHEET_NAMES = {
    "products": "2 Products",
    "customers": "3 Customers",
    "routes": "4 Routes",
    "route_stops": "5 Route stops",
    "employees": "6 Users",
    "opening_stock": "7 Opening stock",
}
HEADER_FILL = PatternFill("solid", fgColor="0C4CA1")
REQUIRED_FILL = PatternFill("solid", fgColor="08357A")
EXAMPLE_FONT = Font(italic=True, color="5C7190")

README = [
    ("Renata DMS: go-live data", ""),
    ("", ""),
    ("Order", "Sheet / step"),
    ("1", "Screens first: Company, every Depot (note each DEPOT-NNNN code), Vehicles and Drivers"),
    ("2", "Products and prices (head office / administrator)"),
    ("3", "Customers / chemists"),
    ("4", "Routes (use the depot codes)"),
    ("5", "Route stops (needs routes and customers)"),
    ("6", "Users and staff (depot staff and delivery persons)"),
    ("7", "Opening stock on the cut-over day (or enter it on Stock Receive -> Opening Stock)"),
    ("", ""),
    ("How", "Master Data -> Data Import: choose the type, upload the sheet saved as .xlsx or .csv, Preview, then Commit."),
    ("", "Dark blue column headers are required. Row 2 on each sheet is an example: delete it before loading."),
    ("Dates", "YYYY-MM-DD (e.g. 2027-06-30)."),
    ("Money", "Taka, plain number, no commas or currency sign (e.g. 950.00)."),
    ("Batches", "Digits only (e.g. 24019)."),
    ("Phones", "01712345678 or +8801712345678; a delivery person's phone is their app login."),
    ("More", "docs/GO_LIVE_DATA.md in the repository."),
]


def build(path: str) -> None:
    wb = Workbook()
    readme = wb.active
    readme.title = "Read me"
    for row in README:
        readme.append(list(row))
    readme["A1"].font = Font(bold=True, size=14, color="0C4CA1")
    readme.column_dimensions["A"].width = 12
    readme.column_dimensions["B"].width = 110

    guide = wb.create_sheet("Column guide")
    guide.append(["Sheet", "Column", "Required", "Type", "Example", "Help"])
    for cell in guide[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = HEADER_FILL
    for key in ORDER:
        for column in KINDS[key].columns:
            guide.append([SHEET_NAMES[key], column.name, "yes" if column.required else "", column.kind, column.example, column.help])
        for note in KINDS[key].notes or []:
            guide.append([SHEET_NAMES[key], "", "", "", "", note])
    for letter, width in zip("ABCDEF", (16, 22, 10, 10, 22, 100)):
        guide.column_dimensions[letter].width = width

    for key in ORDER:
        kind = KINDS[key]
        sheet = wb.create_sheet(SHEET_NAMES[key])
        sheet.append([c.name for c in kind.columns])
        sheet.append([c.example for c in kind.columns])
        for index, column in enumerate(kind.columns, start=1):
            cell = sheet.cell(row=1, column=index)
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = REQUIRED_FILL if column.required else HEADER_FILL
            cell.alignment = Alignment(horizontal="center")
            sheet.cell(row=2, column=index).font = EXAMPLE_FONT
            sheet.column_dimensions[get_column_letter(index)].width = max(14, len(column.name) + 4)
        sheet.freeze_panes = "A2"
    wb.save(path)
    print(f"Wrote {path} ({len(ORDER)} data sheets)")


if __name__ == "__main__":
    build(sys.argv[1] if len(sys.argv) > 1 else "renata-go-live-data.xlsx")
