"""Writes the dbt_acme sample project's bronze seeds: synthetic workplace-safety data for a fictional manufacturer,
Acme Industrial. Every company, plant, person and number is made up. Repeatable: the same seed gives the same files.

  brz_acme_org_units      the group, its five divisions and their plants (a nested-set hierarchy)
  brz_acme_incidents      5,000 safety events, Jan 2025 to Nov 2026
  brz_acme_working_hours  hours worked and lost days per plant per month
  brz_acme_measures       corrective actions: open or closed, priority, responsible plant

Run: python3 sample_data/generate_sample.py   (writes the seeds of sample_data/dbt_acme/ and the app's starter copy)
"""

import csv
import random
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

random.seed(20261206)
OUTS = [Path(__file__).parent / "dbt_acme", Path(__file__).parents[1] / "backend/app/starter/dbt_acme"]
MONTHS = [date(2025 + (m // 12), m % 12 + 1, 1) for m in range(23)]           # Jan 2025 .. Nov 2026
DIVISIONS = ["Process Equipment", "Packaging Systems", "Food Machinery", "Agricultural Equipment", "Climate Systems"]
PLANTS = [  # (division index, plant, country, employees): all fictional
    (0, "Northgate Plant", "DEU", 1400), (0, "Harbour Plant", "DNK", 520), (0, "Mill Lane Plant", "NLD", 380),
    (0, "Eastfield Plant", "IND", 640), (0, "Cedar Creek Plant", "USA", 300),
    (1, "Riverside Plant", "DEU", 900), (1, "Lakeside Plant", "DNK", 450), (1, "Old Quarry Plant", "ITA", 410),
    (1, "Bridgeview Plant", "CHN", 760), (1, "Prairie Plant", "USA", 280),
    (2, "Westbrook Plant", "DEU", 610), (2, "Vineyard Plant", "FRA", 330), (2, "Hilltop Plant", "ESP", 260),
    (2, "Canal Street Plant", "NLD", 350), (2, "Meadow Plant", "DEU", 240),
    (3, "Greenfield Plant", "DEU", 690), (3, "Orchard Plant", "FRA", 300), (3, "Plainsview Plant", "USA", 330),
    (3, "Foundry Road Plant", "POL", 420), (3, "Maple Plant", "CAN", 190),
    (4, "Southport Plant", "DEU", 560), (4, "Parkside Plant", "DEU", 470), (4, "Birchwood Plant", "POL", 520),
    (4, "Sierra Plant", "MEX", 380), (4, "Coastal Plant", "IND", 450),
]
TYPES = [  # (observation type, group, weight, injury?, typical cost)
    ("Near miss", "Near miss & observation", 45, False, 0), ("Unsafe condition", "Near miss & observation", 20, False, 0),
    ("First aid", "Injury", 15, True, 150), ("Medical treatment", "Injury", 8, True, 2500),
    ("Lost time injury", "Injury", 6, True, 18000), ("Property damage", "Damage", 6, False, 6000),
]
PEOPLE = ["Employee"] * 70 + ["Temporary worker"] * 12 + ["Contractor"] * 14 + ["Visitor"] * 4
FIRST = ["Alex", "Sam", "Robin", "Jo", "Kim", "Chris", "Pat", "Lee", "Morgan", "Taylor", "Jamie", "Casey"]
LAST = ["Sample", "Example", "Placeholder", "Testcase", "Demo", "Fictional", "Mockup", "Specimen"]
ACTIONS = ["Replace worn guard on {m}", "Retrain team on lockout/tagout", "Mark walkway near {m}", "Fix lighting in {m} area",
           "Update risk assessment for {m}", "Install anti-slip flooring", "Review PPE for {m} work", "Repair leak at {m}"]
MACHINES = ["press line", "mixing station", "paint booth", "packing line", "compressor room", "loading bay"]

today = date(2026, 12, 6)


def write(name: str, header: list[str], rows: list[list]) -> None:
    for out_dir in OUTS:
        path = out_dir / "seeds" / f"{name}.csv"
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", newline="") as file:
            out = csv.writer(file)
            out.writerow(header)
            out.writerows(rows)
    print(f"{name}: {len(rows)} rows")


# --- org units: the group (1) → divisions → plants, as a nested set ----------------------------------------------
units, lft = [], 1
group_row = [1, "Acme Industrial (sample)", "", 0, 0, 1]
units.append(group_row)
plant_ids = {}
for d, division in enumerate(DIVISIONS):
    division_id = 10 + d
    start = lft = lft + 1
    plants = [p for p in PLANTS if p[0] == d]
    for i, (_, plant, country, employees) in enumerate(plants):
        plant_id = 100 + d * 10 + i
        plant_ids[plant] = (plant_id, division, country, employees)
        units.append([plant_id, plant, division_id, lft + 1, lft + 2, 3])
        lft += 2
    lft += 1
    units.append([division_id, division, 1, start, lft, 2])
group_row[3], group_row[4] = 1, lft + 1
write("brz_acme_org_units", ["unit_id", "unit_name", "parent_unit_id", "tree_left", "tree_right", "unit_level"], sorted(units))

# --- incidents: 5,000 events, more at bigger plants --------------------------------------------------------------
weights = [employees for (_, _, _, employees) in plant_ids.values()]
names = list(plant_ids)
type_weights = [t[2] for t in TYPES]
incidents, injuries, lost_days = [], defaultdict(int), defaultdict(float)
for n in range(5000):
    plant = random.choices(names, weights)[0]
    plant_id, division, country, _ = plant_ids[plant]
    month = random.choice(MONTHS)
    when = datetime(month.year, month.month, random.randint(1, 28), random.randint(5, 22), random.randint(0, 59))
    kind, group, _, injury, cost = random.choices(TYPES, type_weights)[0]
    person = random.choice(PEOPLE)
    age_days = (today - when.date()).days
    closed = 1 if random.random() < (0.95 if age_days > 120 else 0.55) else 0
    if injury:
        injuries[(plant_id, month)] += 1
    if kind == "Lost time injury":
        lost_days[(plant_id, month)] += random.randint(1, 30)
    shown_kind = kind.upper() if random.random() < 0.02 else (f" {kind}" if random.random() < 0.02 else kind)
    incidents.append([
        200000 + n, closed, f"{max(0, random.gauss(cost, cost * 0.4)):.2f}" if cost and random.random() > 0.03 else "",
        1 if injury or kind == "Property damage" else 0, TYPES.index(next(t for t in TYPES if t[0] == kind)) + 1,
        shown_kind, ["Near miss & observation", "Injury", "Damage"].index(group) + 1, group, plant_id, plant,
        "Acme Industrial (sample)", division, when.strftime("%Y-%m-%d %H:%M:%S"), "UTC", when.strftime("%Y-%m"),
        f"FY{when.year}", (when.month - 1) // 3 + 1, country, random.randint(10000, 19999), person,
        f"{random.choice(FIRST)} {random.choice(LAST)}" if person in ("Contractor", "Visitor") else ""])
incidents.sort(key=lambda r: r[12])
write("brz_acme_incidents",
      ["incident_id", "closed_flag", "cost_amount", "consequence_flag", "event_type_code", "event_type",
       "event_group_code", "event_group", "plant_id", "plant_name", "company_name", "division_name", "occurred_at",
       "occurred_tz", "occurred_month", "fiscal_year", "fiscal_quarter", "country_code", "reporter_id",
       "person_category", "external_person"], incidents)

# --- working hours: per plant per month, consistent with the incidents above -------------------------------------
hours = []
for plant, (plant_id, division, _, employees) in plant_ids.items():
    for month in MONTHS:
        staff = round(employees * random.uniform(0.97, 1.03))
        own = staff * random.uniform(138, 152)
        hours.append(["Acme Industrial (sample)", division, plant_id, plant, month.isoformat(), f"{staff:.2f}",
                      f"{own:.2f}", f"{own * random.uniform(0.04, 0.12):.2f}", f"{own * random.uniform(0.03, 0.09):.2f}",
                      injuries[(plant_id, month)], f"{lost_days[(plant_id, month)]:.2f}"])
write("brz_acme_working_hours",
      ["company_name", "division_name", "plant_id", "plant_name", "period_start", "headcount", "hours_employees",
       "hours_temporary", "hours_contractors", "injury_count", "lost_day_count"], hours)

# --- measures: corrective actions ------------------------------------------------------------------------------
measures = []
for n in range(2500):
    plant = random.choices(names, weights)[0]
    plant_id = plant_ids[plant][0]
    created = datetime(2025, 1, 1) + timedelta(days=random.randint(0, (today - date(2025, 1, 1)).days - 1),
                                               hours=random.randint(7, 17))
    age = (today - created.date()).days
    measures.append([500000 + n, random.choice(ACTIONS).format(m=random.choice(MACHINES)), f"M-{n + 1:05d}",
                     random.choices([1, 2, 3], [20, 50, 30])[0], 1 if random.random() < 0.15 else 0,
                     1 if random.random() < (0.9 if age > 90 else 0.4) else 0, plant_id,
                     random.choice([plant_id, plant_id, random.choice(list(plant_ids.values()))[0]]),
                     random.choices(["Incident", "Audit", "Inspection"], [50, 30, 20])[0], "en",
                     created.strftime("%Y-%m-%d %H:%M:%S")])
write("brz_acme_measures",
      ["measure_id", "action_text", "reference_no", "priority_code", "group_wide_flag", "closed_flag",
       "responsible_plant_id", "raised_by_plant_id", "origin", "language_code", "created_at"], measures)
