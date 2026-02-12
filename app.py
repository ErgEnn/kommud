import xml.etree.ElementTree as ET
from pathlib import Path
from decimal import Decimal, InvalidOperation
from flask import Flask, jsonify, send_from_directory
import os
from datetime import datetime

app = Flask(__name__)

# Configuration
INVOICES_DIR = "invoices"  # Directory containing XML files
FILE_GLOB = "*.xml"

def safe_decimal(text):
    """Safely convert text to Decimal, return None if invalid"""
    if not text:
        return None
    t = text.strip()
    if not t:
        return None
    try:
        return float(Decimal(t))
    except (InvalidOperation, ValueError):
        return None

def parse_invoice_element(inv):
    """Parse a single Invoice element and return invoice data with items"""
    # Get invoice information
    info = inv.find("InvoiceInformation")
    sum_group = inv.find("InvoiceSumGroup")
    
    invoice_data = {
        "invoiceDate": info.findtext("InvoiceDate") if info is not None else None,
        "totalSum": safe_decimal(sum_group.findtext("TotalSum")) if sum_group is not None else None,
        "items": []
    }
    
    # Parse items into array of objects
    for grp in inv.findall("./InvoiceItem/InvoiceItemGroup"):
        for item in grp.findall("ItemEntry"):
            desc = (item.findtext("Description") or "").strip()
            if not desc:
                continue
            
            # Get item detail info
            item_detail = item.find("ItemDetailInfo")
            item_unit = None
            item_amount = None
            item_price = None
            
            if item_detail is not None:
                item_unit = item_detail.findtext("ItemUnit")
                item_amount = safe_decimal(item_detail.findtext("ItemAmount"))
                item_price = safe_decimal(item_detail.findtext("ItemPrice"))
            
            # Get item total (use ItemTotal if available, otherwise ItemSum)
            item_total = safe_decimal(item.findtext("ItemTotal"))
            if item_total is None:
                item_total = safe_decimal(item.findtext("ItemSum"))
            
            # Get seller product ID
            seller_id = item.findtext("SellerProductId")
            
            item_data = {
                "name": desc,
                "sellerId": seller_id,
                "itemPrice": item_price,
                "itemAmount": item_amount,
                "itemUnit": item_unit,
                "itemTotal": item_total
            }
            
            invoice_data["items"].append(item_data)
    
    return invoice_data

def parse_invoice_file(path: Path):
    """Parse an XML file and return list of invoices"""
    try:
        tree = ET.parse(path)
    except ET.ParseError:
        return []
    
    root = tree.getroot()
    if root.tag != "E_Invoice":
        return []

    invoices = root.findall("Invoice")
    if not invoices:
        return []

    parsed_invoices = []
    for inv in invoices:
        invoice_data = parse_invoice_element(inv)
        parsed_invoices.append(invoice_data)
    
    return parsed_invoices

def get_all_invoices():
    """Get all invoices from XML files in the directory"""
    script_dir = Path(__file__).parent
    invoices_path = script_dir / INVOICES_DIR
    
    if not invoices_path.exists():
        return []
    
    xml_files = list(invoices_path.glob(FILE_GLOB))
    all_invoices = []
    
    for f in xml_files:
        invoices = parse_invoice_file(f)
        all_invoices.extend(invoices)
    
    # Sort by date descending
    def date_sort_key(invoice):
        date_str = invoice.get("invoiceDate")
        if not date_str:
            return datetime.min
        try:
            return datetime.fromisoformat(date_str)
        except:
            return datetime.min
    
    all_invoices.sort(key=date_sort_key, reverse=True)
    return all_invoices

@app.route("/")
def index():
    """Serve the main HTML page"""
    return send_from_directory('.', 'index.html')

@app.route("/api/invoices")
def api_invoices():
    """Return invoices as JSON"""
    invoices = get_all_invoices()
    return jsonify(invoices)

if __name__ == "__main__":
    # Create invoices directory if it doesn't exist
    invoices_dir = Path(__file__).parent / INVOICES_DIR
    invoices_dir.mkdir(exist_ok=True)
    
    app.run(debug=True, host="0.0.0.0", port=5000)