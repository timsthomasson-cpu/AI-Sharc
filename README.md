# AI Sharc

AI Shopping Health Audit Report Card — audits how easily AI shopping agents can
find, read, and trust a home-services firm's website, and issues a graded
Report Card with exact fixes.

- Governing documents: see governing/ — 00-registry.md lists the live revision of each
  (Audit Specification v2.14, internal, not published). Originals (.xlsx, .docx, .pdf) are in governing/originals/.
- Website requirements: see docs/ (v1.0 locked)
- Launch: Texas HVAC, plumbing and electrical; roofing to follow (Spec v2.14 §2)
- Harness: harness/run_audit.py scores Spec v2.14 audits (27 Items, 48 rows); loader/build_bundle.py validates them for supabase/
