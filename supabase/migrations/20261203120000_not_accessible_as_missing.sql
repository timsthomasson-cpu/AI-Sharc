-- Spec v2.17 §4.3 rule 2a (decided by Tim 2026-12-03): an Item the audit could not read is recorded as
-- Missing, with an evidence note that says it was not read. Points and grades do not change (both earn 0).
-- Relabels the existing Item rows; new audits are written this way by the harness.
update public.audit_rows
   set result = 'Missing',
       evidence_note = 'Not read (recorded as Missing, Spec v2.17): ' || coalesce(evidence_note, '')
 where row_type = 'Item'
   and result = 'Not accessible';
