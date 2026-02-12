import xml.etree.ElementTree as ET
from pathlib import Path
from decimal import Decimal, InvalidOperation
import pandas as pd

OUTPUT_XLSX = "e_invoices_summary.xlsx"
FILE_GLOB = "*.xml"
MERGE_MULTIPLE_INVOICES_PER_FILE = True

def safe_decimal(text):
    if not text:
        return None
    t = text.strip()
    if not t:
        return None
    try:
        return Decimal(t)
    except (InvalidOperation, ValueError):
        return None

def parse_invoice_element(inv):
    info = inv.find("InvoiceInformation")
    sum_group = inv.find("InvoiceSumGroup")
    row = {
        "invoiceNumber": info.findtext("InvoiceNumber") if info is not None else None,
        "invoiceDate": info.findtext("InvoiceDate") if info is not None else None,
        "totalSum": safe_decimal(sum_group.findtext("TotalSum")) if sum_group is not None else None,
    }
    items = []
    for grp in inv.findall("./InvoiceItem/InvoiceItemGroup"):
        for item in grp.findall("ItemEntry"):
            desc = (item.findtext("Description") or "").strip()
            if not desc:
                continue
            item_sum = safe_decimal(item.findtext("ItemSum"))
            item_total = safe_decimal(item.findtext("ItemTotal"))
            items.append({
                "description": desc,
                "itemSum": item_sum,
                "itemTotal": item_total
            })
    return row, items

def parse_invoice_file(path: Path):
    try:
        tree = ET.parse(path)
    except ET.ParseError:
        return None
    root = tree.getroot()
    if root.tag != "E_Invoice":
        return None

    invoices = root.findall("Invoice")
    if not invoices:
        return None

    aggregated_row = {}
    aggregated_items = {}

    for idx, inv in enumerate(invoices):
        row, items = parse_invoice_element(inv)
        if idx == 0:
            aggregated_row = row
        elif not MERGE_MULTIPLE_INVOICES_PER_FILE:
            pass
        for it in items:
            desc = it["description"]  # use original description as column header
            if desc not in aggregated_items:
                aggregated_items[desc] = {
                    "description": desc,
                    "sum_itemSum": Decimal("0"),
                    "sum_itemTotal": Decimal("0"),
                }
            if it["itemSum"] is not None:
                aggregated_items[desc]["sum_itemSum"] += it["itemSum"]
            if it["itemTotal"] is not None:
                aggregated_items[desc]["sum_itemTotal"] += it["itemTotal"]

    flat_items = {}
    for col, data in aggregated_items.items():
        flat_items[col] = float(data["sum_itemSum"]) if data["sum_itemSum"] is not None else None

    aggregated_row["sourceFile"] = path.name
    return aggregated_row, flat_items

def build_dataframe(rows):
    all_item_cols = set()
    for r in rows:
        all_item_cols.update(r["item_values"].keys())
    item_cols_sorted = sorted(all_item_cols)

    base_cols = ["sourceFile", "invoiceNumber", "invoiceDate", "totalSum"]

    records = []
    for r in rows:
        row = {c: r["base"].get(c) for c in base_cols}
        for ic in item_cols_sorted:
            row[ic] = r["item_values"].get(ic)
        records.append(row)
    return pd.DataFrame(records, columns=base_cols + item_cols_sorted)

def main():
    script_dir = Path(__file__).parent
    xml_files = list(script_dir.glob(FILE_GLOB))
    collected = []
    for f in xml_files:
        parsed = parse_invoice_file(f)
        if not parsed:
            continue
        base, item_values = parsed
        collected.append({"base": base, "item_values": item_values})

    if not collected:
        print("No valid e-invoice XML files found.")
        return

    df = build_dataframe(collected)
    with pd.ExcelWriter(script_dir / OUTPUT_XLSX, engine="openpyxl") as xw:
        df.to_excel(xw, sheet_name="Invoices", index=False)

    print(f"Written {OUTPUT_XLSX} with {len(df)} rows and {df.shape[1]-4} item columns.")

if __name__ == "__main__":
    main()