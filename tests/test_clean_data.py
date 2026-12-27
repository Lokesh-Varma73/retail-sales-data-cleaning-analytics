"""Unit tests for the cleaning logic. Run: python -m unittest discover -s tests"""

import sys
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.clean_data import (  # noqa: E402
    CITY_MAP,
    PAYMENT_MAP,
    clean,
    parse_date,
    parse_number,
    standardise,
)


def make_row(**overrides):
    row = {
        "order_id": "ORD-1",
        "order_date": "2024-01-15",
        "customer_id": "CUST-0001",
        "customer_segment": "Regular",
        "customer_age": 30,
        "gender": "Male",
        "city": "Hyderabad",
        "category": "Electronics",
        "product_name": "Smart Watch",
        "quantity": 2,
        "unit_price": 1000,
        "discount_pct": 10,
        "total_amount": 1800,
        "payment_method": "UPI",
        "sales_channel": "Online",
        "order_status": "Completed",
    }
    row.update(overrides)
    return row


class TestParsing(unittest.TestCase):
    def test_parse_currency_and_units(self):
        self.assertEqual(parse_number("₹1,299.00"), 1299.00)
        self.assertEqual(parse_number("Rs. 499"), 499.0)
        self.assertEqual(parse_number(" 2,499.50 "), 2499.50)
        self.assertEqual(parse_number("10%"), 10.0)
        self.assertEqual(parse_number("2 pcs"), 2.0)
        self.assertEqual(parse_number(42), 42.0)

    def test_parse_number_missing_and_garbage(self):
        for bad in ["", "NA", "null", "-", "free", "two", None, np.nan]:
            self.assertTrue(np.isnan(parse_number(bad)), bad)

    def test_parse_mixed_dates(self):
        expected = pd.Timestamp("2024-01-15")
        for text in ["2024-01-15", "15/01/2024", "15-Jan-2024", "15.01.2024"]:
            self.assertEqual(parse_date(text), expected, text)
        self.assertTrue(pd.isna(parse_date("31/02/2024")))
        self.assertTrue(pd.isna(parse_date("not-a-date")))
        self.assertTrue(pd.isna(parse_date("")))

    def test_standardise_variants(self):
        self.assertEqual(standardise(" HYDERABAD ", CITY_MAP), "Hyderabad")
        self.assertEqual(standardise("hyd", CITY_MAP), "Hyderabad")
        self.assertEqual(standardise("Bangalore", CITY_MAP), "Bengaluru")
        self.assertEqual(standardise("COD", PAYMENT_MAP), "Cash on Delivery")
        self.assertEqual(standardise("", CITY_MAP), "Unknown")
        self.assertEqual(standardise(None, CITY_MAP), "Unknown")


class TestCleanPipeline(unittest.TestCase):
    def test_duplicates_removed(self):
        df = pd.DataFrame([make_row(), make_row(),
                           make_row(order_id="ORD-2")])
        cleaned, report = clean(df)
        self.assertEqual(len(cleaned), 2)
        self.assertEqual(report["rows_raw"], 3)

    def test_duplicate_order_id_keeps_first(self):
        df = pd.DataFrame([
            make_row(payment_method="UPI"),
            make_row(payment_method="COD", quantity=5),
        ])
        cleaned, _ = clean(df)
        self.assertEqual(len(cleaned), 1)
        self.assertEqual(cleaned.iloc[0]["payment_method"], "UPI")

    def test_invalid_rows_dropped(self):
        df = pd.DataFrame([
            make_row(),
            make_row(order_id="ORD-2", quantity=0),
            make_row(order_id="ORD-3", quantity=-2),
            make_row(order_id="ORD-4", unit_price=-100),
            make_row(order_id="ORD-5", discount_pct=110),
            make_row(order_id="ORD-6", order_date="31/02/2024"),
        ])
        cleaned, _ = clean(df)
        self.assertEqual(list(cleaned["order_id"]), ["ORD-1"])

    def test_revenue_recomputed_and_returns_excluded(self):
        df = pd.DataFrame([
            make_row(total_amount="₹9,999.00"),  # wrong raw total
            make_row(order_id="ORD-2", order_status="Returned"),
            make_row(order_id="ORD-3", order_status="Cancelled"),
        ])
        cleaned, _ = clean(df)
        completed = cleaned[cleaned["order_status"] == "Completed"].iloc[0]
        self.assertEqual(completed["gross_amount"], 2000)
        self.assertEqual(completed["net_amount"], 1800)
        self.assertEqual(completed["revenue_recognised"], 1800)
        self.assertTrue(bool(completed["total_mismatch_flag"]))
        others = cleaned[cleaned["order_status"] != "Completed"]
        self.assertTrue((others["revenue_recognised"] == 0).all())
        self.assertTrue((others["net_amount"] == 1800).all())

    def test_missing_values_handled_not_dropped(self):
        df = pd.DataFrame([
            make_row(city="", payment_method="NA", customer_id="",
                     discount_pct="", customer_age=999),
            make_row(order_id="ORD-2", customer_age=40),
        ])
        cleaned, report = clean(df)
        self.assertEqual(len(cleaned), 2)
        row = cleaned[cleaned["order_id"] == "ORD-1"].iloc[0]
        self.assertEqual(row["city"], "Unknown")
        self.assertEqual(row["payment_method"], "Unknown")
        self.assertEqual(row["customer_id"], "UNKNOWN")
        self.assertEqual(row["discount_pct"], 0)
        self.assertTrue(bool(row["age_imputed"]))
        self.assertEqual(report["unknown_customer_rows"], 1)

    def test_messy_text_standardised(self):
        df = pd.DataFrame([make_row(
            city=" banglore", category="Apparel", payment_method="cc",
            order_status="Delivered", customer_segment="Gold",
            sales_channel="Offline", gender="F",
            product_name=" cotton t-shirt ")])
        cleaned, _ = clean(df)
        row = cleaned.iloc[0]
        self.assertEqual(row["city"], "Bengaluru")
        self.assertEqual(row["category"], "Clothing")
        self.assertEqual(row["payment_method"], "Credit Card")
        self.assertEqual(row["order_status"], "Completed")
        self.assertEqual(row["customer_segment"], "Premium")
        self.assertEqual(row["sales_channel"], "Store")
        self.assertEqual(row["gender"], "Female")
        self.assertEqual(row["product_name"], "Cotton T-Shirt")


if __name__ == "__main__":
    unittest.main()
