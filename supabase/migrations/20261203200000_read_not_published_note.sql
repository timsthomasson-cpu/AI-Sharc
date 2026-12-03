-- Tim, 2026-12-02 (Spec s.4.3 rule 2): an Item whose sources were read but where the fact is not
-- published is Missing, with no "Not read" note. The v2.17 relabel (20261203120000) put the note on these
-- rows too, because the harness still returned Not accessible for them. This removes the note from those
-- rows only: licence number, diagnostic fee, free-estimate status (install, repair), day-by-day hours and
-- founding year, where the evidence says the fact was not published. Points and grades do not change.
update public.audit_rows
   set evidence_note = substr(evidence_note, length('Not read (recorded as Missing, Spec v2.17): ') + 1)
 where row_type = 'Item'
   and result = 'Missing'
   and evidence_note in (
     'Not read (recorded as Missing, Spec v2.17): No applicable state licence number published on the website or listings.',
     'Not read (recorded as Missing, Spec v2.17): Diagnostic/service-call fee amount not published.',
     'Not read (recorded as Missing, Spec v2.17): Free-estimate status for install not stated.',
     'Not read (recorded as Missing, Spec v2.17): Free-estimate status for repair not stated.',
     'Not read (recorded as Missing, Spec v2.17): Day-by-day hours not published.',
     'Not read (recorded as Missing, Spec v2.17): No founding year published on any readable source.');
