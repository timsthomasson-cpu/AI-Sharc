import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "harness"))

import home_area as HA  # noqa: E402


class Cur:
    def __init__(self, rows):
        self.rows, self.last = rows, None

    def execute(self, sql, args=()):
        self.last = (sql, args)

    def fetchone(self):
        sql, args = self.last
        if "lower(city)" in sql:
            return (self.rows.get(("town", args[0].lower())),)
        return (self.rows.get(("zip", args[0])),) if ("zip", args[0]) in self.rows else None


def test_query_id_and_address_parts():
    assert HA.query_id_for("76710", "Waco") == "hvac-waco-76710-t2"
    assert HA.query_id_for("78230", "San Antonio") == "hvac-sanantonio-78230-t2"
    assert HA.zip_from_address("1 Main St, Waco, TX 76710, USA") == "76710"
    assert HA.town_from_address("Waco, TX") == "Waco"


def test_home_area_order_of_sources():
    cur = Cur({("zip", "76710"): "Waco", ("town", "waco"): "76701", ("zip", "76701"): "Waco"})
    assert HA.home_area(cur, ("f1", "A", "76710", None, None))[0] == "hvac-waco-76710-t2"
    assert HA.home_area(cur, ("f2", "A", None, "1 Main St, Waco, TX 76710", None))[0] == "hvac-waco-76710-t2"
    assert HA.home_area(cur, ("f3", "A", None, "Waco, TX", None))[0] == "hvac-waco-76701-t2"
    assert HA.home_area(cur, ("f4", "A", None, None, None))[2] == "no home area"


def test_listing_address_used_last():
    cur = Cur({("zip", "76710"): "Waco"})
    req = lambda m, u, h, b=None: (200, {"formattedAddress": "9 Elm, Waco, TX 76710, USA"}, "")  # noqa: E731
    assert HA.home_area(cur, ("f5", "A", None, None, "pid"), key="k", request=req)[0] == "hvac-waco-76710-t2"


def test_brands_not_gradable():
    assert HA.BRANDS.search("The Home Depot")
    assert HA.BRANDS.search("One Hour Heating & Air Conditioning of Waco")
    assert not HA.BRANDS.search("Comfort Reigns Group")


def test_zip_plus_four_and_po_box_zip():
    cur = Cur({("zip", "77449"): "Katy", ("town", "katy"): "77449", ("zip", "78613"): "Cedar Park",
               ("town", "cedar park"): "78613"})
    assert HA.home_area(cur, ("f6", "A", "77449-8648", None, None))[0] == "hvac-katy-77449-t2"
    # 78630 is a PO-box ZIP (not in tx_zips): the address town is used instead
    r = HA.home_area(cur, ("f7", "A", "78630", "PO Box 1, Cedar Park, TX 78630", None))
    assert r[0] == "hvac-cedarpark-78613-t2" and r[2] == "address town"
    assert HA.home_area(cur, ("f8", "A", "78630", None, None))[2] == "ZIP 78630 not in tx_zips"
