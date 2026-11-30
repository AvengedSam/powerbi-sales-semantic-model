#!/usr/bin/env python3
"""Generate the synthetic Larkspur Supply Co. sales dataset.

Larkspur Supply Co. is a fictional B2B distributor of IT equipment, software
and services. The data is shaped to exercise specific semantic-model patterns:

* a sales-team parent-child hierarchy (dynamic row-level security),
* a type 2 slowly changing customer dimension (segment upgrades),
* order lines that change after they are first written (shipping, returns,
  price corrections), so incremental refresh needs "detect data changes",
* monthly targets at a coarser grain than daily sales,
* customers that are acquired and churn over time, and a mid-period new hire.

The output is deterministic: the same --seed always produces identical files.
Standard library only; Python 3.9 or later.

Usage:
    python generator/generate_data.py --seed 42 --out data
"""
from __future__ import annotations

import argparse
import csv
import random
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from pathlib import Path

START_DATE = date(2023, 1, 1)
END_DATE = date(2026, 10, 31)                      # last order date in the extract
EXTRACT_AT = datetime(2026, 10, 31, 23, 59, 59)    # when the source was "read"
OPEN_ENDED = date(9999, 12, 31)
TARGET_LAST_MONTH = date(2026, 12, 1)              # targets run to year end

BASE_ORDERS_PER_DAY = 19.0
ANNUAL_GROWTH = 1.12
SEASON = {1: 0.85, 2: 0.90, 3: 1.05, 4: 0.95, 5: 1.00, 6: 1.05,
          7: 0.90, 8: 0.80, 9: 1.05, 10: 1.10, 11: 1.15, 12: 1.10}
WEEKDAY = {0: 1.00, 1: 1.10, 2: 1.10, 3: 1.00, 4: 0.90, 5: 0.15, 6: 0.05}

REGIONS = {
    "North America": {"United States": ["Chicago", "Austin", "Seattle", "Atlanta"],
                      "Canada": ["Toronto", "Vancouver"]},
    "EMEA": {"United Kingdom": ["London", "Manchester"], "Germany": ["Berlin", "Munich"],
             "France": ["Paris", "Lyon"], "Netherlands": ["Amsterdam"]},
    "APAC": {"India": ["Pune", "Bengaluru", "Mumbai"], "Australia": ["Sydney", "Melbourne"],
             "Singapore": ["Singapore"], "Japan": ["Tokyo", "Osaka"]},
    "LATAM": {"Brazil": ["Sao Paulo", "Rio de Janeiro"], "Mexico": ["Mexico City", "Monterrey"],
              "Chile": ["Santiago"]},
}
REGION_SHARE = {"North America": 0.38, "EMEA": 0.30, "APAC": 0.20, "LATAM": 0.12}
REGION_GROWTH = {"North America": 1.00, "EMEA": 0.97, "APAC": 1.10, "LATAM": 1.03}
REPS_PER_REGION = {"North America": 6, "EMEA": 6, "APAC": 5, "LATAM": 4}
NEW_HIRES = {"APAC": date(2025, 3, 1), "North America": date(2025, 9, 1)}

LEGAL_FORM = {"United States": "Inc.", "Canada": "Inc.", "United Kingdom": "Ltd",
              "Germany": "GmbH", "France": "SAS", "Netherlands": "B.V.",
              "India": "Pvt Ltd", "Australia": "Pty Ltd", "Singapore": "Pte Ltd",
              "Japan": "K.K.", "Brazil": "Ltda", "Mexico": "S.A. de C.V.", "Chile": "SpA"}

SEGMENTS = {
    "Enterprise": {"share": 0.10, "order_weight": 6.0, "lines": (2, 7), "qty": (5, 40), "discount": (0.08, 0.15)},
    "Mid-Market": {"share": 0.30, "order_weight": 2.5, "lines": (1, 5), "qty": (2, 20), "discount": (0.03, 0.10)},
    "SMB": {"share": 0.60, "order_weight": 1.0, "lines": (1, 3), "qty": (1, 6), "discount": (0.00, 0.05)},
}
UPGRADE = {"SMB": "Mid-Market", "Mid-Market": "Enterprise"}

INDUSTRIES = {
    "Manufacturing": ["Manufacturing", "Industries", "Fabrication"],
    "Retail": ["Retail", "Stores", "Outfitters"],
    "Healthcare": ["Health", "Clinics", "Medical"],
    "Education": ["Academy", "Learning", "Schools"],
    "Financial Services": ["Capital", "Finance", "Advisors"],
    "Logistics": ["Logistics", "Freight", "Transport"],
    "Hospitality": ["Hotels", "Hospitality", "Resorts"],
    "Public Sector": ["Council", "Public Works", "Authority"],
    "Technology": ["Systems", "Labs", "Digital"],
}
NAME_PREFIX = ["Amber", "Atlas", "Beacon", "Birch", "Blue Harbor", "Brightwater", "Cedar", "Cobalt",
               "Copper", "Crescent", "Driftwood", "Ember", "Evergreen", "Falcon", "Fernhill", "Granite",
               "Harbor", "Highland", "Ironwood", "Juniper", "Keystone", "Lakeside", "Lantern", "Maple",
               "Meridian", "Northgate", "Oakridge", "Orchard", "Pinnacle", "Quarry", "Redwood", "Ridgeline",
               "Riverbend", "Sable", "Silverline", "Stonebridge", "Summit", "Tidewater", "Timber", "Vantage",
               "Westbrook", "Willow"]

FIRST_NAMES = ["Aarav", "Aisha", "Alejandro", "Amelia", "Ana", "Arjun", "Beatriz", "Camille", "Chen", "Daniel",
               "Diego", "Elena", "Emma", "Farah", "Hannah", "Hiroshi", "Ingrid", "Isabel", "Jonas", "Kavya",
               "Kenji", "Laura", "Lucas", "Maya", "Mateo", "Meera", "Noah", "Olivia", "Omar", "Priya",
               "Rafael", "Rohan", "Sakura", "Samuel", "Sofia", "Thomas", "Valentina", "Wei", "Yuki", "Zara"]
LAST_NAMES = ["Alvarez", "Bauer", "Bennett", "Carvalho", "Chandra", "Dubois", "Eriksen", "Fernandes", "Fischer",
              "Garcia", "Gupta", "Hayes", "Ito", "Jansen", "Kapoor", "Khan", "Kim", "Laurent", "Lopez", "Martin",
              "Mehta", "Moreau", "Nakamura", "Novak", "Okafor", "Patel", "Perez", "Rao", "Rossi", "Schmidt",
              "Silva", "Singh", "Tanaka", "Torres", "Turner", "Varga", "Walsh", "Weber", "Yamamoto", "Zhang"]

# category, subcategory, (min, max list price in 2023), (min, max cost ratio), product lines
CATALOG = [
    ("Computing", "Laptops", (650, 2400), (0.72, 0.82), ["Ultrabook 13", "Ultrabook 14", "Workstation 15", "Rugged 14", "Business 16"]),
    ("Computing", "Desktops", (500, 1800), (0.72, 0.82), ["Mini PC", "Tower Pro", "Tower Max", "All-in-One 27"]),
    ("Computing", "Tablets", (300, 1100), (0.70, 0.80), ["Tab 10", "Tab 11 Pro", "Rugged Tab 8"]),
    ("Peripherals", "Monitors", (140, 900), (0.65, 0.75), ["24in FHD", "27in QHD", "27in 4K", "34in Ultrawide"]),
    ("Peripherals", "Keyboards and Mice", (20, 150), (0.50, 0.62), ["Wireless Combo", "Ergo Keyboard", "Ergo Mouse", "Silent Mouse"]),
    ("Peripherals", "Printers", (180, 1500), (0.62, 0.74), ["Laser Mono", "Laser Colour", "Multifunction Pro"]),
    ("Networking", "Routers", (150, 1200), (0.60, 0.72), ["Branch Router", "Edge Router", "VPN Gateway"]),
    ("Networking", "Switches", (200, 3500), (0.60, 0.72), ["8-Port Smart", "24-Port Managed", "48-Port Managed", "24-Port PoE"]),
    ("Networking", "Wireless", (120, 700), (0.58, 0.70), ["Access Point AX", "Outdoor Access Point", "Mesh Kit"]),
    ("Storage", "SSDs", (60, 400), (0.60, 0.70), ["SSD 1TB", "SSD 2TB", "NVMe 4TB"]),
    ("Storage", "NAS", (400, 3200), (0.62, 0.72), ["NAS 2-Bay", "NAS 4-Bay", "NAS 8-Bay Rack"]),
    ("Software", "Productivity Licences", (60, 400), (0.45, 0.60), ["Office Suite Seat", "Collaboration Seat", "PDF Pro Seat"]),
    ("Software", "Security Licences", (30, 250), (0.45, 0.60), ["Endpoint Protect Seat", "Email Security Seat", "Cloud Backup Seat"]),
    ("Services", "Installation", (150, 2500), (0.35, 0.50), ["Desk Setup", "Network Install", "Site Survey"]),
    ("Services", "Support Plans", (99, 1500), (0.30, 0.45), ["Support Basic", "Support Plus", "Support Premier"]),
]
BRANDS = {"Computing": ["Arvo", "Kestrel"], "Peripherals": ["Norra", "Kestrel", "Quill"],
          "Networking": ["Pylon", "Tessera"], "Storage": ["Tessera", "Arvo"],
          "Software": ["Quill", "Lumio"], "Services": ["Larkspur"]}
CATEGORY_WEIGHT = {"Computing": 0.22, "Peripherals": 0.30, "Networking": 0.12,
                   "Storage": 0.10, "Software": 0.16, "Services": 0.10}
CATEGORY_CODE = {"Computing": "CMP", "Peripherals": "PER", "Networking": "NET",
                 "Storage": "STO", "Software": "SFT", "Services": "SVC"}
RETURN_RATE = {"Peripherals": 0.040, "Computing": 0.025, "Networking": 0.020,
               "Storage": 0.020, "Software": 0.005, "Services": 0.000}


@dataclass
class Employee:
    key: int
    name: str
    title: str
    manager_key: int | None
    email: str
    region: str
    hire_date: date


@dataclass
class CustomerVersion:
    key: int
    segment: str
    valid_from: date
    valid_to: date


@dataclass
class Customer:
    customer_id: str
    name: str
    industry: str
    city: str
    country: str
    region: str
    owner_key: int
    acquired: date
    churned: date | None
    versions: list[CustomerVersion] = field(default_factory=list)

    def version_on(self, day: date) -> CustomerVersion:
        for version in self.versions:
            if version.valid_from <= day <= version.valid_to:
                return version
        raise ValueError(f"{self.customer_id} has no version on {day}")


@dataclass
class Product:
    key: int
    sku: str
    name: str
    brand: str
    subcategory: str
    category: str
    base_price: float
    cost_ratio: float
    launch: date

    def price_on(self, day: date) -> float:
        """List prices rise 3% every 1 January."""
        return round(self.base_price * 1.03 ** (day.year - START_DATE.year), 2)


def random_date(rng: random.Random, first: date, last: date) -> date:
    return first + timedelta(days=rng.randint(0, (last - first).days))


def at_time(rng: random.Random, day: date, first_hour: int = 8, last_hour: int = 18) -> datetime:
    return datetime.combine(day, time(rng.randint(first_hour, last_hour - 1), rng.randint(0, 59), rng.randint(0, 59)))


def build_sales_team(rng: random.Random) -> list[Employee]:
    names = [f"{first} {last}" for first in FIRST_NAMES for last in LAST_NAMES]
    rng.shuffle(names)
    names = iter(names)
    team: list[Employee] = []

    def add(title: str, manager: int | None, region: str, hired: date) -> Employee:
        name = next(names)
        email = name.lower().replace(" ", ".") + "@larkspur.example"
        employee = Employee(len(team) + 1, name, title, manager, email, region, hired)
        team.append(employee)
        return employee

    director = add("Sales Director", None, "Global", date(2019, 4, 1))
    for region, rep_count in REPS_PER_REGION.items():
        manager = add("Regional Sales Manager", director.key, region, random_date(rng, date(2019, 6, 1), date(2021, 12, 31)))
        for i in range(rep_count):
            title = "Senior Account Executive" if i < 2 else "Account Executive"
            add(title, manager.key, region, random_date(rng, date(2019, 9, 1), date(2022, 10, 31)))
        if region in NEW_HIRES:
            add("Account Executive", manager.key, region, NEW_HIRES[region])
    return team


def build_customers(rng: random.Random, team: list[Employee], count: int = 420) -> list[Customer]:
    reps_by_region: dict[str, list[Employee]] = defaultdict(list)
    for employee in team:
        if employee.title.endswith("Account Executive"):
            reps_by_region[employee.region].append(employee)

    used_names: set[str] = set()
    customers: list[Customer] = []
    regions = list(REGION_SHARE)
    segments = list(SEGMENTS)
    next_key = 1
    for n in range(1, count + 1):
        region = rng.choices(regions, weights=[REGION_SHARE[r] for r in regions])[0]
        country = rng.choice(list(REGIONS[region]))
        city = rng.choice(REGIONS[region][country])
        industry = rng.choice(list(INDUSTRIES))
        while True:
            name = f"{rng.choice(NAME_PREFIX)} {rng.choice(INDUSTRIES[industry])} {LEGAL_FORM[country]}"
            if name not in used_names:
                used_names.add(name)
                break

        acquired = START_DATE if rng.random() < 0.55 else random_date(rng, START_DATE, END_DATE - timedelta(days=30))
        churned = None
        if rng.random() < 0.08 and (END_DATE - acquired).days > 200:
            churned = random_date(rng, acquired + timedelta(days=180), END_DATE)

        eligible_reps = [e for e in reps_by_region[region] if e.hire_date <= acquired]
        owner = rng.choice(eligible_reps)

        segment = rng.choices(segments, weights=[SEGMENTS[s]["share"] for s in segments])[0]
        customer = Customer(f"C{n:05d}", name, industry, city, country, region, owner.key, acquired, churned)

        last_active = churned or END_DATE
        if segment in UPGRADE and rng.random() < 0.12 and (last_active - acquired).days > 180:
            changed = random_date(rng, acquired + timedelta(days=120), last_active - timedelta(days=30))
            customer.versions.append(CustomerVersion(next_key, segment, acquired, changed - timedelta(days=1)))
            customer.versions.append(CustomerVersion(next_key + 1, UPGRADE[segment], changed, OPEN_ENDED))
            next_key += 2
        else:
            customer.versions.append(CustomerVersion(next_key, segment, acquired, OPEN_ENDED))
            next_key += 1
        customers.append(customer)
    return customers


def build_products(rng: random.Random) -> list[Product]:
    products: list[Product] = []
    sku_counter: dict[str, int] = defaultdict(int)
    for category, subcategory, price_range, cost_range, lines in CATALOG:
        for line in lines:
            for brand in rng.sample(BRANDS[category], k=min(len(BRANDS[category]), rng.choice([1, 1, 2]))):
                sku_counter[category] += 1
                launch = date(2021, 1, 1) if rng.random() < 0.8 else random_date(rng, START_DATE, date(2026, 6, 30))
                products.append(Product(
                    key=len(products) + 1,
                    sku=f"{CATEGORY_CODE[category]}-{sku_counter[category]:04d}",
                    name=f"{brand} {line}",
                    brand=brand,
                    subcategory=subcategory,
                    category=category,
                    base_price=round(rng.uniform(*price_range), 2),
                    cost_ratio=round(rng.uniform(*cost_range), 3),
                    launch=launch,
                ))
    return products


def build_sales(rng: random.Random, customers: list[Customer], products: list[Product]) -> list[dict]:
    by_category: dict[str, list[Product]] = defaultdict(list)
    for product in products:
        by_category[product.category].append(product)
    categories = list(CATEGORY_WEIGHT)

    rows: list[dict] = []
    order_number = 0
    day = START_DATE
    while day <= END_DATE:
        years = (day - START_DATE).days / 365.25
        expected = BASE_ORDERS_PER_DAY * ANNUAL_GROWTH ** years * SEASON[day.month] * WEEKDAY[day.weekday()]
        order_count = max(0, round(rng.gauss(expected, expected ** 0.5)))
        active = [c for c in customers if c.acquired <= day and (c.churned is None or day < c.churned)]
        if active and order_count:
            weights = [SEGMENTS[c.version_on(day).segment]["order_weight"] * REGION_GROWTH[c.region] ** years
                       for c in active]
            for customer in rng.choices(active, weights=weights, k=order_count):
                order_number += 1
                rows.extend(build_order(rng, day, order_number, customer, by_category, categories))
        day += timedelta(days=1)
    return rows


def build_order(rng, day, order_number, customer, by_category, categories) -> list[dict]:
    version = customer.version_on(day)
    profile = SEGMENTS[version.segment]
    created = at_time(rng, day)
    cancelled = rng.random() < 0.02
    ship_date = day + timedelta(days=rng.randint(1, 6))
    open_order = not cancelled and ship_date > END_DATE

    chosen: dict[int, Product] = {}
    wanted = rng.randint(*profile["lines"])
    for _ in range(wanted * 3):
        if len(chosen) == wanted:
            break
        category = rng.choices(categories, weights=[CATEGORY_WEIGHT[c] for c in categories])[0]
        launched = [p for p in by_category[category] if p.launch <= day]
        if launched:
            product = rng.choice(launched)
            chosen[product.key] = product

    lines = []
    for line_number, product in enumerate(chosen.values(), start=1):
        quantity = rng.randint(*profile["qty"])
        if product.category == "Software":
            quantity *= rng.randint(2, 5)
        elif product.category == "Services":
            quantity = rng.randint(1, 3 if version.segment != "Enterprise" else 6)
        discount = round(rng.uniform(*profile["discount"]), 2)
        unit_price = product.price_on(day)

        if cancelled:
            status, shipped, modified = "Cancelled", None, created + timedelta(hours=rng.randint(1, 72))
        elif open_order:
            status, shipped, modified = "Open", None, created
        else:
            status, shipped, modified = "Shipped", ship_date, at_time(rng, ship_date, 9, 19)
            if rng.random() < RETURN_RATE[product.category]:
                returned = ship_date + timedelta(days=rng.randint(5, 45))
                if returned <= END_DATE:
                    status, modified = "Returned", at_time(rng, returned)

        if not cancelled and rng.random() < 0.01:          # late price correction
            corrected = day + timedelta(days=rng.randint(2, 30))
            if corrected <= END_DATE:
                discount = round(min(discount + rng.uniform(0.02, 0.05), 0.30), 2)
                modified = max(modified, at_time(rng, corrected))

        modified = min(modified, EXTRACT_AT)
        gross = quantity * unit_price
        lines.append({
            "OrderNumber": f"SO-{order_number:06d}",
            "OrderLine": line_number,
            "OrderDate": day.isoformat(),
            "ShipDate": shipped.isoformat() if shipped else "",
            "CustomerKey": version.key,
            "ProductKey": product.key,
            "EmployeeKey": customer.owner_key,
            "Quantity": quantity,
            "UnitListPrice": f"{unit_price:.2f}",
            "DiscountPct": f"{discount:.2f}",
            "SalesAmount": f"{gross * (1 - discount):.2f}",
            "CostAmount": f"{gross * product.cost_ratio:.2f}",
            "Status": status,
            "CreatedAt": created.isoformat(timespec="seconds"),
            "ModifiedAt": modified.isoformat(timespec="seconds"),
        })
    return lines


def build_targets(rng: random.Random, team: list[Employee], sales: list[dict]) -> list[dict]:
    actual: dict[tuple[int, int, int], float] = defaultdict(float)
    for row in sales:
        if row["Status"] in ("Cancelled", "Returned"):
            continue
        order_day = date.fromisoformat(row["OrderDate"])
        actual[(row["EmployeeKey"], order_day.year, order_day.month)] += float(row["SalesAmount"])

    targets = []
    reps = [e for e in team if e.title.endswith("Account Executive")]
    for rep in reps:
        for year in range(START_DATE.year, TARGET_LAST_MONTH.year + 1):
            first_month = rep.hire_date.month if rep.hire_date.year == year else 1
            if rep.hire_date.year > year:
                continue
            months = list(range(first_month, 13))
            observed = [m for m in months if date(year, m, 1) <= END_DATE]
            basis = sum(actual[(rep.key, year, m)] for m in observed)
            if not basis:
                continue
            season_all = sum(SEASON[m] for m in months)
            annual = basis / sum(SEASON[m] for m in observed) * season_all * rng.uniform(0.96, 1.12)
            for m in months:
                targets.append({
                    "EmployeeKey": rep.key,
                    "MonthStart": date(year, m, 1).isoformat(),
                    "TargetAmount": f"{round(annual * SEASON[m] / season_all, -2):.2f}",
                })
    return targets


def write_csv(path: Path, rows: list[dict]) -> None:
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def generate(seed: int, out_dir: Path) -> dict[str, int]:
    rng = random.Random(seed)
    team = build_sales_team(rng)
    customers = build_customers(rng, team)
    products = build_products(rng)
    sales = build_sales(rng, customers, products)
    for line_id, row in enumerate(sales, start=1):
        row["OrderLineID"] = line_id
    sales = [{"OrderLineID": r.pop("OrderLineID"), **r} for r in sales]
    targets = build_targets(rng, team, sales)

    out_dir.mkdir(parents=True, exist_ok=True)
    write_csv(out_dir / "SalesTeam.csv", [{
        "EmployeeKey": e.key, "EmployeeName": e.name, "JobTitle": e.title,
        "ManagerKey": e.manager_key or "", "Email": e.email, "Region": e.region,
        "HireDate": e.hire_date.isoformat(),
    } for e in team])
    write_csv(out_dir / "Customer.csv", [{
        "CustomerKey": v.key, "CustomerID": c.customer_id, "CustomerName": c.name,
        "Segment": v.segment, "Industry": c.industry, "City": c.city, "Country": c.country,
        "Region": c.region, "AccountOwnerKey": c.owner_key,
        "ValidFrom": v.valid_from.isoformat(), "ValidTo": v.valid_to.isoformat(),
        "IsCurrent": int(v.valid_to == OPEN_ENDED),
    } for c in customers for v in c.versions])
    write_csv(out_dir / "Product.csv", [{
        "ProductKey": p.key, "SKU": p.sku, "ProductName": p.name, "Brand": p.brand,
        "Subcategory": p.subcategory, "Category": p.category,
        "ListPrice": f"{p.price_on(END_DATE):.2f}",
        "StandardCost": f"{p.price_on(END_DATE) * p.cost_ratio:.2f}",
        "LaunchDate": p.launch.isoformat(),
    } for p in products])
    write_csv(out_dir / "Sales.csv", sales)
    write_csv(out_dir / "Targets.csv", targets)
    return {"sales_team": len(team), "customers": len(customers),
            "customer_versions": sum(len(c.versions) for c in customers),
            "products": len(products), "order_lines": len(sales), "targets": len(targets)}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--seed", type=int, default=42, help="random seed (default 42)")
    parser.add_argument("--out", type=Path, default=Path(__file__).resolve().parent.parent / "data",
                        help="output folder (default: ../data)")
    args = parser.parse_args()
    counts = generate(args.seed, args.out)
    for name, value in counts.items():
        print(f"{name:>18}: {value:,}")


if __name__ == "__main__":
    main()
