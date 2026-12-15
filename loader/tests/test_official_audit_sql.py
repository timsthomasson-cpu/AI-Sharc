"""Official audit in the database (Spec v2.14 §13 "Official audit (v2.14: agent audits retired)", Tim 2026-11-28).

Applies every migration in supabase/migrations to a throwaway local PostgreSQL cluster (a temp directory, never a
live or Supabase database), loads bundles with public.load_audit_bundle() and checks:
  * the official audit is the latest complete harness audit per firm, query and evidence date (no majority);
  * consolidated_from lists only that audit; re-runs and incomplete audits are listed as superseded;
  * cards and rankings use the firm's latest complete official audit for the query (one ranked row per firm);
  * a 2.14 audit from any other agent is rejected by the loader and by the table check;
  * historical (pre-2.14) rows, including a v2.6-v2.13 consolidated official row, are left as stored.
Skipped when the PostgreSQL server binaries (initdb, pg_ctl, psql) are not installed.
"""
import glob
import json
import os
import shutil
import subprocess
import tempfile
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
MIGRATIONS = sorted(glob.glob(os.path.join(ROOT, "supabase", "migrations", "*.sql")))
PORT = "54331"


def _bindir():
    for d in sorted(glob.glob("/usr/lib/postgresql/*/bin"), reverse=True) + ["/usr/local/bin", "/usr/bin"]:
        if all(os.path.exists(os.path.join(d, x)) for x in ("initdb", "pg_ctl")):
            return d
    return None


BIN = _bindir()
PSQL = shutil.which("psql")


def rows_v214(points):
    out, seq = [], 0
    for _ in range(27):
        seq += 1
        out.append({"seq_no": seq, "row_type": "Item", "item": "Item %d" % seq, "result": "Pass",
                    "source_url": "https://example.com/"})
    cats = [(points, 22), (0, 19), (0, 12), (0, 16), (0, 7), (0, 11), (0, 13)]
    for got, of in cats:
        seq += 1
        out.append({"seq_no": seq, "row_type": "Category result", "item": "Category %d" % seq,
                    "result": "%d of %d points" % (got, of)})
    for _ in range(14):
        seq += 1
        out.append({"seq_no": seq, "row_type": "Ranking Suggestion", "item": "Suggestion %d" % seq,
                    "result": "Not checked"})
    return out


def rows_v225(points, nrw_gap=False):
    """57 rows (7/32/18), Spec v2.25 §13."""
    out, seq = [], 0
    for _ in range(32):
        seq += 1
        r = {"seq_no": seq, "row_type": "Item", "item": "Item %d" % seq, "result": "Pass",
             "source_url": "https://example.com/"}
        if nrw_gap and seq == 1:
            r.update(result="Missing", gap_side="firm", gap_reason="NO-WEBSITE")
        out.append(r)
    cats = [(points, 9), (0, 42), (0, 8), (0, 15), (0, 4), (0, 8), (0, 14)]
    for got, of in cats:
        seq += 1
        out.append({"seq_no": seq, "row_type": "Category result", "item": "Category %d" % seq,
                    "result": "%d of %d points" % (got, of)})
    for _ in range(18):
        seq += 1
        out.append({"seq_no": seq, "row_type": "Ranking Suggestion", "item": "Suggestion %d" % seq,
                    "result": "Not checked"})
    return out


def audit(firm, checked_at, points, vendor="AI Sharc", product="harness", unverified=False):
    ts = checked_at[:10].replace("-", "") + "T" + checked_at[11:19].replace(":", "") + checked_at[19:].replace(":", "")
    name = "%s__hvac-houston-77002-t2__aisharc-harness__%s__audit-data.json" % (firm, ts)
    return {
        "file": name, "file_hash": ("%064x" % abs(hash((firm, checked_at, vendor, product))))[-64:],
        "firm": {"firm_id": firm, "name": firm.title(), "website_url": "https://%s.example/" % firm,
                 "trade": "HVAC", "service_type": "residential"},
        "audit": {"run_id": "r-" + ts, "query": "Find all HVAC firms", "town_zip": "Houston, TX 77002",
                  "query_id": "hvac-houston-77002-t2", "checked_at": checked_at, "spec_version": "2.14",
                  "vendor": vendor, "product": product, "evidence_source": "runs/x", "unverified": unverified,
                  "unverified_reason": "PROXY-REFUSED" if unverified else None,
                  "no_readable_website": False, "access_reason": None, "identity_not_confirmed": False},
        "rows": rows_v214(points), "delivery_check": None,
    }


@unittest.skipUnless(BIN and PSQL, "PostgreSQL server binaries not installed")
class OfficialAuditSQL(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.mkdtemp(prefix="pgv214t.", dir="/tmp")
        os.chmod(cls.dir, 0o755)
        cls.as_user = []
        if os.geteuid() == 0:  # initdb refuses to run as root
            shutil.chown(cls.dir, "nobody")
            cls.as_user = ["su", "nobody", "-s", "/bin/sh", "-c"]
        data = os.path.join(cls.dir, "data")
        cls._srv("%s/initdb -D %s -A trust -U postgres" % (BIN, data))
        cls._srv("%s/pg_ctl -D %s -w -o \"-k %s -p %s -c listen_addresses=''\" -l %s/log start"
                 % (BIN, data, cls.dir, PORT, cls.dir))
        cls.sql("create role anon; create role authenticated; create role service_role;")
        for f in MIGRATIONS:
            # site_extractions and tx_place_names were made in the test database outside the migrations;
            # minimal stand-ins let the migrations that use them apply here.
            if os.path.basename(f).startswith("20261214230000"):
                cls.sql("create table if not exists public.site_extractions (extraction_id bigserial primary key,"
                        " firm_id text, extracted_at timestamptz default now(), sa_unnamed_wording text);")
            if os.path.basename(f).startswith("20261215000000"):
                cls.sql("create table if not exists public.tx_place_names (name text, name_norm text, kind text,"
                        " zip text);")
            cls.sql(open(f, encoding="utf-8").read())

    @classmethod
    def tearDownClass(cls):
        try:
            cls._srv("%s/pg_ctl -D %s/data -m immediate stop" % (BIN, cls.dir))
        finally:
            shutil.rmtree(cls.dir, ignore_errors=True)

    @classmethod
    def _srv(cls, cmd):
        args = cls.as_user + [cmd] if cls.as_user else ["sh", "-c", cmd]
        subprocess.run(args, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    @classmethod
    def sql(cls, text, check=True):
        p = subprocess.run([PSQL, "-X", "-q", "-At", "-v", "ON_ERROR_STOP=1", "-h", cls.dir, "-p", PORT,
                            "-U", "postgres", "-d", "postgres"], input=text, text=True, capture_output=True)
        if check and p.returncode != 0:
            raise AssertionError(p.stderr)
        return p

    def load(self, audits):
        bundle = json.dumps({"audits": audits}).replace("'", "''")
        out = self.sql("select public.load_audit_bundle('%s'::jsonb);" % bundle).stdout.strip()
        return json.loads(out)

    def q(self, text):
        return [line.split("|") for line in self.sql(text).stdout.strip().splitlines() if line]

    def test_official_audit_rule(self):
        res = self.load([
            audit("alpha", "2026-11-28T10:00:00-06:00", 20),                 # complete, earlier re-run
            audit("alpha", "2026-11-28T11:00:00-06:00", 14),                 # complete, latest -> official
            audit("alpha", "2026-11-28T12:00:00-06:00", 22, unverified=True),  # not complete (AI Sharc side)
            audit("alpha", "2026-11-27T09:00:00-06:00", 22),                 # official for 27th, not current
            audit("bravo", "2026-11-28T09:30:00-06:00", 18),
            audit("charlie", "2026-11-28T09:45:00-06:00", 22, vendor="Meta", product="MUSE-SPARK"),
        ])
        self.assertEqual(res["loaded"], 5)
        self.assertEqual(len(res["rejected"]), 1)
        self.assertIn("agent audits are retired", res["rejected"][0]["reason"])

        ids = dict((r[0], int(r[1])) for r in self.q(
            "select checked_at_text || ' ' || firm_id, audit_id from audits"))
        a10, a11, a12 = (ids["2026-11-28T%s:00:00-06:00 alpha" % h] for h in ("10", "11", "12"))
        a27 = ids["2026-11-27T09:00:00-06:00 alpha"]
        b = ids["2026-11-28T09:30:00-06:00 bravo"]

        off = {int(r[0]): r[1:] for r in self.q(
            "select audit_id, evidence_date, current_official, consolidated_from, superseded_audits, total_points "
            "from official_audits")}
        self.assertEqual(set(off), {a11, a27, b})
        self.assertEqual(off[a11][:4], ["2026-11-28", "t", "[%d]" % a11, "[%d, %d]" % (a10, a12)])
        self.assertEqual(off[a11][4], "14")  # the latest complete audit's own points, not a majority
        self.assertEqual(off[a27][1], "f")
        self.assertEqual(off[b][2], "[%d]" % b)

        ranked = self.q("select firm_id, audit_id, eligible_rank, eligible_count from audit_summary "
                        "where eligible_rank is not null order by eligible_rank")
        self.assertEqual(ranked, [["bravo", str(b), "1", "2"], ["alpha", str(a11), "2", "2"]])

        # A stored 2.14 audit is always a raw harness audit.
        bad = self.sql("update audits set audit_role = 'official', consolidated_from = '[1]' where audit_id = %d"
                       % a11, check=False)
        self.assertNotEqual(bad.returncode, 0)
        self.assertIn("audits_v214_harness_only_check", bad.stderr)
        bad = self.sql("update audits set vendor = 'OpenAI' where audit_id = %d" % b, check=False)
        self.assertNotEqual(bad.returncode, 0)

    def test_v225_bands_strong_listing_and_gaps(self):
        """Spec v2.25 §5, §8, §13: 57 rows; A 60+, B 45-59; no area cap; strong listing lifts a no-website D to C."""
        def a25(firm, ts, pts, nrw=False, strong=False, inc=False):
            x = audit(firm, ts, 0)
            x["audit"].update(spec_version="2.25", no_readable_website=nrw,
                              access_reason="NO-WEBSITE" if nrw else None, identity_not_confirmed=inc,
                              strong_listing=strong, strong_listing_platform="google" if strong else None)
            x["rows"] = rows_v225(pts, nrw_gap=nrw)
            return x
        res = self.load([
            a25("echo", "2026-12-15T10:00:00-06:00", 60),
            a25("fox", "2026-12-15T10:01:00-06:00", 45),
            a25("golf", "2026-12-15T10:02:00-06:00", 9, nrw=True, strong=True),
            a25("hotel", "2026-12-15T10:03:00-06:00", 9, nrw=True),
            a25("india", "2026-12-15T10:04:00-06:00", 9, nrw=True, strong=True, inc=True),
        ])
        self.assertEqual(res["loaded"], 5, res)
        got = {r[0]: r[1:] for r in self.q(
            "select firm_id, grade, strong_listing, array_to_string(flags, ',') from audit_summary "
            "where spec_version = '2.25'")}
        self.assertEqual(got["echo"][0], "A")
        self.assertEqual(got["fox"][0], "B")
        self.assertEqual(got["golf"], ["C", "t", "No readable website,Strong listing"])
        self.assertEqual(got["hotel"][0], "D")
        self.assertEqual(got["india"][0], "D")
        self.assertEqual(self.q("select r.gap_side, r.gap_reason from audit_rows r join audits a using (audit_id) "
                                "where a.firm_id = 'golf' and r.seq_no = 1"), [["firm", "NO-WEBSITE"]])
        # 56 rows do not reconcile for 2.25.
        bad = a25("juliet", "2026-12-15T10:05:00-06:00", 10)
        bad["rows"] = bad["rows"][:-1]
        res = self.load([bad])
        self.assertIn("do not reconcile to 57 (7/32/18)", res["rejected"][0]["reason"])

    def test_historical_consolidated_row_untouched(self):
        self.sql("insert into firms (firm_id, name) values ('delta', 'Delta') on conflict do nothing;"
                 "insert into audits (firm_id, run_id, query, town_zip, query_id, checked_at, checked_at_text,"
                 " spec_version, vendor, product, evidence_source, file_hash, audit_role, consolidated_from)"
                 " values ('delta', 'h1', 'q', 'Houston, TX 77002', 'hvac-houston-77002-t2',"
                 " '2026-11-20T10:00:00-06:00', '2026-11-20T10:00:00-06:00', '2.6', 'AI Sharc', 'harness',"
                 " 'runs/h', repeat('d', 64), 'official', '[101, 102]');")
        row = self.q("select audit_role, consolidated_from from audits where firm_id = 'delta'")
        self.assertEqual(row, [["official", "[101, 102]"]])
        # A historical audit is not a v2.14 official audit and is not listed in official_audits.
        self.assertEqual(self.q("select count(*) from official_audits where firm_id = 'delta'"), [["0"]])


if __name__ == "__main__":
    unittest.main()
