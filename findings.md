# Findings

What went wrong, why, and what now prevents it. An entry is closed by a guard and a test that fails if the fault returns; `python -m harness check` holds every entry to that.

## F-1 A module that returned a literal verdict and a literal number was backed and exported
Found: 2026-12-22, probe on a throwaway project
Cause: the experiment stated its own verdict; the harness compared nothing
Guard: HAR-22
Test: test_a_stated_verdict_backs_nothing_without_evidence_that_derives_it
Status: closed

## F-2 A module that returned what the result file already held defeated the rerun
Found: 2026-12-22, probe on a throwaway project
Cause: an experiment could open `results/`
Guard: HAR-20
Test: test_run_refuses_what_it_did_not_see_the_experiment_read
Status: closed

## F-3 A result file rewritten with a matching hash passed verify without the rerun
Found: 2026-12-22, probe on a throwaway project
Cause: nothing but the payload hash tied a result file to a run
Guard: HAR-23
Test: test_ledger_chains_runs_and_a_file_run_did_not_write_fails
Status: closed

## F-4 An undeclared file decided a verdict while the declared input was never opened
Found: 2026-12-22, probe on a throwaway project
Cause: `INPUTS` was a declaration that nothing compared with the files actually read
Guard: HAR-20
Test: test_run_refuses_what_it_did_not_see_the_experiment_read, test_run_wants_every_input_opened_and_no_undeclared_file_anywhere
Status: closed

## F-5 A design record was rewritten after its result without a trace
Found: 2026-12-22, probe on a throwaway project
Cause: the design gate read the record only before the module existed
Guard: HAR-23, HAR-29
Test: test_design_changed_after_the_run_and_a_relabelled_pilot_fail, test_a_changed_plan_needs_its_rationale_before_the_next_run
Status: closed

## F-6 The experiment chose the operator and the threshold of its own verdict
Found: 2026-12-22, external review of the harness
Cause: the evidence leaf carried `op` and a threshold path; only the comparison was checked
Guard: HAR-22
Test: test_derive_hand_cases
Status: closed

## F-7 The watcher did not see subprocesses, deletes, renames or files outside the project, and could be cleared from inside the run
Found: 2026-12-22, external review of the harness
Cause: only the `open` audit event was read, and reads outside the root were dropped
Guard: HAR-20
Test: test_watch_sees_deletes_renames_python_writes_and_programs
Status: closed

## F-8 One opened input was enough for a run that listed many
Found: 2026-12-22, external review of the harness
Cause: the rule asked for at least one opened input
Guard: HAR-20
Test: test_run_wants_every_input_opened_and_no_undeclared_file_anywhere
Status: closed

## F-9 A value that was not finite became a clean "not tested"
Found: 2026-12-22, external review of the harness
Cause: the payload cleaner turned NaN into null, and null meant not tested
Guard: HAR-1
Test: test_run_wants_every_input_opened_and_no_undeclared_file_anywhere
Status: closed

## F-10 A comment after a destructive command exempted it from the shell guard
Found: 2026-12-22, external review of the harness
Cause: the exemption for harness commands was a substring test
Guard: HAR-25
Test: test_bash_guard_reads_the_command_not_a_substring
Status: closed

## F-11 The shell guard refused commands that only quoted a guarded path in test text
Found: 2026-12-22, three hook denials in one session
Cause: shell verbs were matched inside heredoc bodies and quoted data
Guard: HAR-25
Test: test_bash_guard_reads_the_command_not_a_substring
Status: closed

## F-12 The prompt router named all eight skills for a task notification
Found: 2026-12-22, in session
Cause: every prompt was routed, and a keyword list matches long text easily
Guard: HAR-25
Test: test_router_names_the_skills_a_prompt_matches, test_router_asks_for_the_stage_when_a_prompt_touches_many
Status: closed

## F-13 A skill named by the router could be skipped
Found: 2026-12-22, author's request
Cause: the router can name a skill but no hook can load one
Guard: HAR-25
Test: test_hooks_refuse_edits_until_the_stage_and_the_skill_have_proof, test_commands_wait_for_their_skill_and_a_commit_for_a_clean_check
Status: closed

## F-14 A stop hook that blocks can loop
Found: 2026-12-22, survey of public repositories (anthropics/claude-code issue 54360)
Cause: the flag that marks an active stop hook is not reliable when other hook output comes between two stops
Guard: HAR-25
Test: test_handover_blocks_numbers_without_a_location_and_unchecked_work
Status: closed

## F-15 The citation check reported real references as unresolved
Found: 2026-12-22, first run on a project
Cause: Crossref keeps subtitles apart, not every DOI is registered at Crossref, and a rate-limited registry was read as a missing identifier
Guard: HAR-32
Test: test_references_need_an_identifier_that_resolves_to_the_cited_title
Status: closed

## F-16 A refuted experiment could be left out of the claims file altogether
Found: 2026-12-22, external review of the harness
Cause: the reporting rule covered only results that a claim in the paper already named
Guard: HAR-27
Test: test_a_confirmatory_result_cannot_be_left_out_of_the_claims
Status: closed

## F-17 An agent stopped another session's run with a kill by name
Found: 2026-12-22, in session
Cause: nothing separated "the process I started" from "every process that matches a name"
Guard: HAR-25
Test: test_the_shell_guard_refuses_a_kill_by_name
Status: closed

## F-18 The rule against a placebo without variance also refused placebos that repeat a deterministic step
Found: 2026-12-22, while applying the rule to a project
Cause: the rule asked for a standard error above zero; an exact repeat has none and must be exactly zero
Guard: HAR-4
Test: test_control_tolerances_hand_computed
Status: closed

## F-19 Faults were fixed without a record, so nothing held the fix in place
Found: 2026-12-22, author's request
Cause: the flow had no stage for a fault; a fix lived only in the session that made it
Guard: HAR-37
Test: test_findings_are_held_to_their_guard_and_test, test_the_handover_asks_for_a_finding_when_a_reply_admits_a_fault
Status: closed

## F-20 A module that computes nothing and reports a consistent value, count and controls is still backed
Found: 2026-12-22, probe on a throwaway project
Cause: the harness checks that a verdict follows from the reported value, not that the value was measured
Status: accepted: only a review of the module's code, or unit-level records computed by the harness, can close this; the second is not built

## F-21 The records that say a skill was invoked are files the same user can create
Found: 2026-12-22, external review of the harness
Cause: a hook has no secret; the shell guard refuses commands that name the records, which a determined command avoids
Status: accepted: the gate proves an honest session invoked the skill, not that a hostile one did

## F-22 The commit gate of one project refused a commit made in another repository
Found: 2026-12-22, hook denial while committing the framework from a project session
Cause: the gate ran the project's check for every command that contained `git commit`, wherever the command went first
Guard: HAR-25
Test: test_the_commit_gate_judges_commits_in_this_project_only
Status: closed
