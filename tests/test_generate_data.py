"""Integrity tests for the synthetic dataset.

Run from the repository root:
    python -m unittest discover -s tests -v
"""
import csv
import filecmp
import sys
import tempfile
import unittest
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "generator"))
import generate_data  # noqa: E402

FILES = ["SalesTeam.csv", "Customer.csv", "Product.csv", "Sales.csv", "Targets.csv"]


def read(folder: Path, name: str) -> list[dict]:
    with (folder / name).open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


class GeneratedDataTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.out = Path(cls.tmp.name) / "a"
        generate_data.generate(42, cls.out)
        cls.data = {name: read(cls.out, name) for name in FILES}

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_same_seed_gives_identical_files(self):
        again = Path(self.tmp.name) / "b"
        generate_data.generate(42, again)
        for name in FILES:
            self.assertTrue(filecmp.cmp(self.out / name, again / name, shallow=False), name)

    def test_committed_data_matches_generator(self):
        committed = Path(__file__).resolve().parent.parent / "data"
        if not committed.exists():
            self.skipTest("no committed data folder")
        for name in FILES:
            self.assertTrue(filecmp.cmp(self.out / name, committed / name, shallow=False),
                            f"{name} is stale: re-run generator/generate_data.py")

    def test_fact_keys_resolve_to_dimensions(self):
        keys = {
            "CustomerKey": {r["CustomerKey"] for r in self.data["Customer.csv"]},
            "ProductKey": {r["ProductKey"] for r in self.data["Product.csv"]},
            "EmployeeKey": {r["EmployeeKey"] for r in self.data["SalesTeam.csv"]},
        }
        for row in self.data["Sales.csv"]:
            for column, valid in keys.items():
                self.assertIn(row[column], valid, f"{column} {row[column]} on line {row['OrderLineID']}")

    def test_order_lines_point_at_the_customer_version_valid_on_the_order_date(self):
        versions = {r["CustomerKey"]: r for r in self.data["Customer.csv"]}
        for row in self.data["Sales.csv"]:
            version = versions[row["CustomerKey"]]
            self.assertTrue(version["ValidFrom"] <= row["OrderDate"] <= version["ValidTo"], row["OrderLineID"])

    def test_customer_versions_do_not_overlap(self):
        by_customer = defaultdict(list)
        for row in self.data["Customer.csv"]:
            by_customer[row["CustomerID"]].append(row)
        for customer_id, rows in by_customer.items():
            rows.sort(key=lambda r: r["ValidFrom"])
            self.assertEqual(sum(r["IsCurrent"] == "1" for r in rows), 1, customer_id)
            for earlier, later in zip(rows, rows[1:]):
                self.assertLess(earlier["ValidTo"], later["ValidFrom"], customer_id)

    def test_sales_team_is_a_single_tree(self):
        managers = {r["EmployeeKey"]: r["ManagerKey"] for r in self.data["SalesTeam.csv"]}
        roots = [k for k, m in managers.items() if not m]
        self.assertEqual(len(roots), 1)
        for key in managers:
            seen, current = set(), key
            while managers[current]:
                self.assertNotIn(current, seen, f"cycle at {key}")
                seen.add(current)
                current = managers[current]
            self.assertEqual(current, roots[0])

    def test_modified_at_never_precedes_creation_or_follows_extract(self):
        extract = generate_data.EXTRACT_AT.isoformat(timespec="seconds")
        for row in self.data["Sales.csv"]:
            self.assertLessEqual(row["CreatedAt"], row["ModifiedAt"], row["OrderLineID"])
            self.assertLessEqual(row["ModifiedAt"], extract, row["OrderLineID"])

    def test_some_lines_change_after_they_are_shipped(self):
        late = [r for r in self.data["Sales.csv"] if r["ShipDate"] and r["ModifiedAt"][:10] > r["ShipDate"]]
        self.assertGreater(len(late), 500, "detect-data-changes needs late updates to matter")

    def test_targets_are_month_starts_for_account_executives(self):
        reps = {r["EmployeeKey"] for r in self.data["SalesTeam.csv"] if r["JobTitle"].endswith("Account Executive")}
        for row in self.data["Targets.csv"]:
            self.assertTrue(row["MonthStart"].endswith("-01"))
            self.assertIn(row["EmployeeKey"], reps)


if __name__ == "__main__":
    unittest.main()
