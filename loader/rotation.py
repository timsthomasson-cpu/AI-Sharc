#!/usr/bin/env python3
"""The shopping-query ZIP codes and their nightly rotation (Spec v2.36 s.3; Shopping Query Prompt v1 rev 7).

One place for the five Texas ZIPs, the town name behind each query_id, and which ZIP a night belongs to.
Every agent runs the same ZIP on the same night, so each ZIP comes up every 5 nights.

  rotation.py            print the block that goes into each agent's scheduled prompt
  rotation.py 2026-12-30 print that night's ZIP
"""
import sys
from datetime import date, timedelta

# zip -> town, query_id town (spaces and punctuation removed, Spec s.13), area name for task 5
# (chosen 2026-12-23 at Tim's request: a name used for part of the ZIP, with its city; for the two small towns,
# which have none, the county. None = no task 5 for that ZIP).
AREAS = {
    "77002": {"town": "Houston", "slug": "houston", "area_name": "Downtown Houston"},
    "75024": {"town": "Plano", "slug": "plano", "area_name": "Legacy West, Plano"},
    "78230": {"town": "San Antonio", "slug": "sanantonio", "area_name": "Vance Jackson, San Antonio"},
    "77833": {"town": "Brenham", "slug": "brenham", "area_name": "Washington County, Texas"},
    "75961": {"town": "Nacogdoches", "slug": "nacogdoches", "area_name": "Nacogdoches County, Texas"},
}
ORDER = ["77002", "75024", "78230", "77833", "75961"]
START = date(2026, 12, 29)      # first night of the rotation; Houston 77002 every night before it
TABLE_DAYS = 60                 # Claude replaces the table in the prompts before it runs out


def zip_for(day):
    """The ZIP every agent queries on the night of this Central date."""
    if day < START:
        return "77002"
    return ORDER[(day - START).days % len(ORDER)]


def query_ids(day, tasks=(1, 2, 3, 4, 5, 6), trade="hvac"):
    """That night's query_ids. Task 5 is left out for a ZIP with no area name."""
    z = zip_for(day)
    a = AREAS[z]
    return ["%s-%s-%s-t%d" % (trade, a["slug"], z, t) for t in tasks if t != 5 or a["area_name"]]


def prompt_block(start=START, days=TABLE_DAYS):
    """The town key and date table pasted into each agent's scheduled prompt."""
    out = ["Tonight's area. Take today's date in Central time (America/Chicago) and find it in this table. "
           "Use that one area for everything below.", ""]
    for z in ORDER:
        nights = [start + timedelta(d) for d in range(days) if zip_for(start + timedelta(d)) == z]
        out.append("%s, TX %s (file code %s-%s): %s" % (
            AREAS[z]["town"], z, AREAS[z]["slug"], z,
            ", ".join("%s %d" % (n.strftime("%b"), n.day) for n in nights)))
    end = start + timedelta(days - 1)
    out += ["", "The table runs from %s to %s. If today is not in it, do not run the task; "
            "reply only \"No area for this date\"." % (start.isoformat(), end.isoformat())]
    return "\n".join(out)


if __name__ == "__main__":
    if len(sys.argv) > 1:
        z = zip_for(date.fromisoformat(sys.argv[1]))
        print("%s, TX %s" % (AREAS[z]["town"], z))
    else:
        print(prompt_block())
