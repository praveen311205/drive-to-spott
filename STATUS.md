# Migration status (handoff between sessions — no candidate data here; details live in state/, gitignored)

## Done
- Inventory + classification (classify.py month-regex bug fixed). Batches in batches/.
- 612 CVs from "To import (CVs)" bulk-uploaded by Praveen in the Spott app (3 failed to parse).
- CV batches cv_00–cv_02 and cv_05 finished; cv_03, cv_04, cv_06 partially done, then STOPPED by decision:
  CV-derived fields (Function, Seniority, Segment, Sector) will come from Spott AI fill instead.
- Drive triage of untitled / call-notes docs → state/review_decisions.jsonl. Metaview search → state/metaview_found.jsonl
  (only one Metaview summary exists in Drive; the rest live in the Metaview app).
- Duplicate pairs found so far → state/merge_list.tsv (merge by hand in Spott; the API can't merge).

## In progress
- Screening-note batches screen_00..02 (state/screen_prompt.txt): one note + staged conversation fields per person.
  Older than 24 months and not in Spott → status check_with_navin (create nothing).

## Session 2 (2026-11-25) — switched to the Spott REST API (key saved as a network secret for api.gospott.com)
- scripts/pull_candidates.py → state/spott_candidates.jsonl; scripts/find_dups.py → state/dup_groups.csv
- scripts/title_map.py (+ state/title_overrides.csv) → Function/Seniority/Segment from parsed titles
- plan_fields.py → scripts/apply_fields.py (PUT /custom-attributes/candidates/{id}/values/_bulk): 601 Drive candidates written
- scripts/set_owner.py: owner = Navin (PATCH /candidates/{id} mainContact)
- Screening/call notes: haiku extraction (state/extract_prompt.txt) → scripts/build_attach_queue.py → scripts/attach_notes.py
- Report published as a private artifact; Check-with-Navin list in state/check_with_navin.csv

## Next
1. Attach the candidate call notes / matched screening docs from state/review_decisions.jsonl (match_confidence high);
   unnamed + low-confidence → review list for Navin. Satispay + Zimpler candidate lists → lookup/create.
2. Metaview: needs an export or the Metaview↔Spott integration (no connector in this environment).
3. Bulk fields: refresh state/custom_fields.json, `python3 plan_fields.py --include-sector`, then apply ONLY the
   conversation fields (Base, OTE, Currency, Notice period, Work setup, Work rights, Status, Source,
   Last contact date, Next step) if Spott AI fill owns Function/Seniority/Segment/Sector.
4. "Check with Navin" list for >24-month people (Sheet preferred over a Spott list), merge list, report.

## Loxo (2026-11-25)
- Loxo API key saved as a network secret for app.loxo.co; agency slug `gtm-talent-b-v`.
- scripts/loxo_export.py → state/loxo/ (people 2,290 · companies 274 · jobs 29 · person_events 4,789 · CV index: 1,334 people / 1,507 files).
  Backup zip (without CV files) handed to Praveen for the Drive export folder.
- Decision changed to B: all CVs downloaded (scripts/loxo_cvs.py) — 1,501/1,507; 6 failed (accented filenames, downloaded by hand).
  Data zip + 2 CV zips saved by Praveen in the Drive Loxo export folder (restricted, temporary — GDPR). Loxo backup complete.
- Overlap with Spott: ~340 match by LinkedIn/email (merge), 30 name-only (check), ~1,920 new; 322 broken LinkedIn links.
- Loxo import: scripts/loxo_plan.py (dry run → state/loxo/plan.jsonl: merge 338 · create 1,414 · check_with_navin 249 ·
  name_match_check 27 · contact_only 262) and scripts/loxo_import.py (REST API; notes summarised by a haiku agent into
  state/loxo/*notes_sum*.jsonl). TEST 20 imported 2026-11-25 (state/loxo/test20.json, import_log.jsonl) — awaiting
  Praveen's review. Before the full run: add "Loxo import" to the Source dropdown; agree note-summary cost (~800 long notes);
  apply title mapping (scripts/title_map.py) to new Loxo records; then count check vs state/loxo_counts.json.
- Audit (scripts/audit_standard.py): 36% of 669 meet all checks; gaps LinkedIn 63%, Seniority 70% (no "Unknown" option).
- Loxo import DONE 2026-11-26: 2,290 accounted (1,751 imported: 338 merged, 1,413 created; 249 check_with_navin; 27 name checks;
  262 contacts; 1 Loxo duplicate). 235 "Unknown Unknown" renamed; 21 empty shells deleted (with Praveen's OK); 32 pairs merged by
  Praveen. Duplicate check clean (only Edward Weeks = two people). Spott: 2,046 candidates.
- Open: Source "Loxo import" option (Praveen), review list (state/review_list.csv), Check-with-Navin 482, Metaview, companies/contacts.
- 2026-11-26 wrap-up: audit 14% all checks (35% excl. Source on hold; 48% excl. Source+Seniority). Migration-folder CVs:
  all but 4 already in Spott; Todd Jenkins imported; Magrin + Meddah → Check with Navin; Renato Freitas → review (possible
  ex-freelancer). Source field ON HOLD: must mean original channel (not "Drive/Loxo import") — awaiting Nav's decision.
- 2026-11-27 Loxo companies/contacts (scripts/loxo_companies.py): 288 companies created + 7 matched (Spott now 323:
  Customer = Satispay, Oper, light.inc; Lost Customer = 11 incl. Choco, TOPO, Dotfile; rest Lead). Contacts: 243 created,
  44 linked to existing candidate records, 2 already contacts, 25 without company → review list (section 7).
  Note: live POST /clients needs description (string), size (null ok) and specialties ([]) despite the docs.
- Source field: 762 LinkedIn outreach, 95 Other, 1 Inbound; "Drive import" cleared. Referral/inbound pass waits for Metaview.
- 2026-11-27 Metaview (API key = network secret for mcp.metaview.ai; tools via scripts/mv_client.py). 6 AI fields "Migration – …"
  created in the Metaview workspace (delete when done). 1,234 calls categorised; applied with scripts/metaview_apply.py:
  628 candidate calls matched (775 notes), 183 new candidates, 86 company calls (55 matched, 31 new Prospects), sources
  44 Referral / 29 Inbound / 5 Event / 26 LinkedIn / 60 Other. Review: 166 first-name-only, 20 unidentified, 24 >24m, 4 no company.

## 2026-12-06 – call/notes enrichment (scripts/enrich_build.py, ENRICH_WORKER.md, PAY_WORKER.md, scripts/enrich_apply.py)
- Notes rebuilt as full text (notes_rebuild.py): 1,975 created, 1,669 summaries deleted, 90 held (state/notes_rebuild/review.jsonl).
- 1,140 candidates' calls/notes extracted (state/enrich/out). Applied: 2,637 field values on 972 candidates; call wins for
  Seniority/Function; currency stated on call else from location; 739 "Relationship history" notes (859 processes),
  452 old "Loxo pipeline" notes removed. 314 remaining conflicts in state/enrich/conflicts_final.csv.
- Open: fields for Willing to relocate / Location / Expected pay (need creating in Spott first); review.csv (105).
- 2026-12-08 Loxo jobs/pipelines (scripts/loxo_jobs.py): 26 Spott jobs, 447 applications at the furthest Loxo stage,
  22 marked rejected, 4 hires at Offer (placements not created), 36 links for people not in Spott. Log state/loxo/jobs_log.jsonl.

## 2026-12-10 – Source field discrepancy
- Spott has two source fields: the built-in "acquisition source" (how the record entered Spott: Chrome extension,
  CV parse, manual, maildrop) and our custom "Source" (original channel). Records added via the LinkedIn Chrome
  extension showed a LinkedIn/inbound built-in source next to a different custom Source.
- Fixed 80 records (log state/source_native_fix.jsonl): built-in source set to match the custom Source
  (LinkedIn outreach → sourcing, Inbound application → inbound_spontaneous_application, Referral/Event/Other → manual);
  70 Chrome-extension records with an empty Source got "LinkedIn outreach". 2 maildrop records with no evidence left as is.
- Records with built-in "manual"/"CV parse" (no channel claim) were not touched.

## 2026-12-10 – Approved clean-ups
- Deleted 64 unattached test notes from 11 Nov (CSV import test, tags "DUMMY"; log state/dummy_notes_deleted.jsonl).
  2 unattached "Intake" notes from the same test left in place.
- Conflicts (315): call value written where the call is newer than the Spott value's source (124, incl. Segment/Sector
  that came from CV inference; Status only if the call is <6 months old); 83 kept (Spott newer); 108 to review
  (no date for the Spott value or the call). Log state/enrich/conflicts_resolved.jsonl.
- Placements created (contingent, no fee, placed by Navin): Moritz Krah & Alice Meier (Choco), Natalie Schleiz (Oper).
  Log state/loxo/placements_log.jsonl.
- Company mismatch (116): 66 confirmed Spott-correct (spelling variants, moved on after the call); 50 to review.
- Review workbook: state/review/spott_review_2026-12-10.xlsx.

## 2026-12-10 – Praveen's review decisions (duplicates, company mismatch)
- Work history synced from LinkedIn (via Exa): Ludymilla Xavier → TrustInSoft, Romain Duboc → Akur8 + Notch (LinkedIn URL
  fixed to /in/dubocromain), Matthieu Faugere → AD Education (freelance). Stefano Girardi, Jeremy Zerbib, Guillaume Fontaine: Spott kept.
- 4 candidates were hidden because they are also client contacts (visibleIfClientContact=false): Guillaume Fontaine,
  Mark Lépine, Will Hale, Paul Medioni → made visible. 258 other hidden records are genuine client contacts.
- Removed wrong client emails: todd@pivotapp.ai (Connor Nolan), coline@pivotapp.ai (Isabella Tasiopoulos).
- Sam Farrington's 2026-09-14 screening note moved off Sam Kenney-Herbert (full text posted on Farrington, 2 summaries deleted).
- Deleted candidates Nicu Test and Praveen Senthil (as instructed).
- Log: state/review_decisions_applied.jsonl. LinkedIn check of the other 44 mismatches running.
- LinkedIn sync (approved): 26 candidates' work history updated from LinkedIn (old Spott job ended at LinkedIn's
  date, newer jobs added); LinkedIn links fixed for Dennis Heiken, Benedikt Beyer, John M. Ward. Karl Pairault, Daniel
  Schröder (no dates) and 8 not-found left as is. Log state/linkedin_sync_log.jsonl; review file state/review/linkedin_company_check.csv.

## 2026-12-14 – Loxo gap: 27 same-name people merged
- All 27 Loxo 'name_match_check' people confirmed as the same person as their Spott record (company/title/LinkedIn/notes;
  Henri Bekeris checked on LinkedIn). scripts/loxo_namematch.py: added missing emails/phones/LinkedIn on 16 records,
  29 full-text Loxo notes (deduped against existing), 1 CV (Nicolas Ménier). 3 new pipeline entries via loxo_jobs.py
  (2 others already existed). Logs: state/loxo/namematch_log.jsonl, import_log_namematch.jsonl.
- Loxo still not in Spott: 249 'check with Navin' (all last active 2024), 25 contacts without a Loxo company, email history.
- 2026-12-14: 10 Loxo contacts with email/outreach history added (25 had no Loxo company; the 15 without any activity
  left out, as decided). Company from email domain (Satispay, Choco, STOKR, Lovable — Lovable created as a company) or
  LinkedIn at the time (Cognigy, Parloa, Perfood). Each has one "Email history (Loxo)" note (date · direction · subject).
  scripts/loxo_contacts_extra.py, log state/loxo/contacts_extra_log.jsonl.
- Rule: never add placements, move applications to Offer, or add anyone to a job without Praveen's go-ahead.
- 2026-12-14: Renamed the 26 jobs created by the Loxo import with a "(Loxo archive)" suffix so they can't be mistaken for
  live searches (e.g. Light "Account Executive" next to the live Light AE / Senior AE (London) role). Name only; stage,
  team and applications unchanged. Log: state/loxo/jobs_rename_log.jsonl. Live jobs untouched. The 3 remaining Loxo
  placements (Moritz Krah, Alice Meier, Natalie Schleiz) are left for Praveen and Nav to decide.
- 2026-12-21: Praveen's Company-mismatch decisions (tab 2, 50 rows): 38 already matched Spott; 3 "can't verify" left;
  applied from LinkedIn: Jhovany Rodriguez → Predictice (Oct 2026) + LinkedIn /in/jhovany-r/, Pierre de Nanteuil →
  Magnific (Nov 2026, Seismic ended Sep 2026), Karl Pairault "Leading FinTech" → Revolut. Waiting on job titles: Granit
  Alaj (Aeon), Florian Heister (adjoe), Sandro Helmberger (DataGuard), Tristan Corpe (Visa), Isabella Tasiopoulou
  (Dotlife). Daniel Schröder flagged: his Spott LinkedIn is a different Daniel Schröder. Log state/review_mismatch_2026-12-21.jsonl.
- 2026-12-21: Corrected misheard company names in 24 notes of 16 candidates (97 replacements, verified), e.g. Yamida →
  jameda, Finoa → Fonoa, Tayah → Teya, Quist → Qwist, Accurate → AKUR8, Rionic → Reonic, Circle → CerQlar, Liquid →
  LIQID, Noxie → Nexi, Seralla → Serrala, Clarna → Klarna. Old text kept in state/note_company_spelling_2026-12-21.jsonl.
- 2026-12-21 (cont.): full row-by-row check of tab 2 against Spott. Also aligned Isabella Tasiopoulou (Dotfile made current;
  "dotlife" = Dotfile), Tristan Corpe (current Tink role → Visa) and Pierre de Nanteuil (Seismic ended Sep 2026).
  46 of 50 rows now match. Open: Granit Alaj (Aeon), Florian Heister (adjoe), Sandro Helmberger (DataGuard) need a job
  title; Daniel Schröder's LinkedIn points to a different person.
- 2026-12-21: Company websites (tab 4) without Praveen/Nav: 30 confirmed by contacts' email domains + 80 verified by two
  sources (LinkedIn company page + the site itself) written; 34 junk "crunchbase.com" values replaced or cleared (Regate
  cleared: now Qonto). Dotfile is a Spott global company (locked). Left empty: 15 unverified (namesakes/no evidence) and
  the 7 demo companies. Flags: RIOT record is a Brazilian agency (likely wrong company); Najar/Welii and
  Arrakis/Arrakis Technologies look like duplicates. Log state/websites_written.jsonl.

## 2026-12-23 — Gaps filled from Loxo and CVs; Drive CV check
- `scripts/fill_gaps.py`: only adds a value where Spott has none; never replaces anything.
  - Locations: 356 added. Current job: 333 added as a work experience, marked "From Loxo (record last updated …); dates unknown". LinkedIn: 8 added. Phone: 1 added.
  - 5 Loxo emails not added: each already belongs to another Spott record, so these are probably duplicate records (Hoyar, Tuanui Tipene, Soujanya Priya Kandula, Arnaud Maisonneuve, Ellison Elias).
  - CV phone numbers are not used. PDF text runs digits together: 14 bad numbers were added, then removed. All 14 records were checked and match their original numbers.
  - 62 CV-vs-Spott LinkedIn/email differences are listed only, in state/review/contact_differences.csv. Nothing was changed.
- Drive CV folder, file by file against the file names attached in Spott:
  - Current CVs: 565 of 566 attached. The one missing, "Dennis Gotz", is a Metaview call note for a non-GTM freelancer and was skipped on purpose.
  - The "older than 2y" HOLD folder: 243 files not imported, as the runbook says.
  - 5 Loxo CVs uploaded to Drive on 25 Nov: 2 were already attached; 3 have now been attached (Karl Sjöborg, Mats Ögren, Daniel Lübcke). Their contact details were already in Spott.
- Loxo email activity: only 1 of the 772 Loxo people without an email has their own address in it (Timo Brouwer).

## 2026-12-24 — Metaview → Spott ongoing sync
- Spott's own Google Meet sync already attaches an AI summary note to the candidate for Nav's calls (source onlineMeeting), but only when the person is already in Spott.
- `scripts/metaview_sync.py` + `METAVIEW_SYNC.md`: a daily scheduled run checks the last 10 days of Metaview candidate calls. It adds a note only where Spott has none from that day, and flags anyone not in Spott. It never creates records.
- First check (calls since the 23 Nov export): 9 calls, 8 already on their records, 1 not in Spott: Sarath (Juicebox Integral project, stage "Interested").
- 2026-12-24: Sarath M (sarathmsalim@gmail.com, linkedin.com/in/sarathms97) was created at Praveen's request: Paris, NVIDIA (contract via Dassault Systèmes), owner Navin, on the Integral Founding Deployment Strategist job at Long List. Spott's meeting note attached itself once the record existed.
- The daily sync now also creates candidates for unmatched calls that have an email and a full name. It never adds anyone to jobs or lists.
