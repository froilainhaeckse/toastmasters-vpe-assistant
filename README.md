# Toastmasters VPE Assistant

The Toastmasters VPE Assistant helps a Vice President Education turn exported
easySpeak club data into practical follow-up actions. It combines the current
member list with meeting-role history to show participation statistics, surface
members who may need outreach, and organize transparent role-experience and
development suggestions for unfilled roles at upcoming club meetings.

## How it works

The assistant reads easySpeak HTML exports from `data/raw/`:

- Put member-list exports in `data/raw/Mitglieder/`. The newest valid HTML
  member-list export is used as the authoritative current membership source.
  Files containing `Rollen nach Treffen` are never treated as membership lists.
  The importer validates member profile and status markers before selecting a
  snapshot and fails clearly if no valid snapshot is available.
- To import registration dates, also put member-list exports containing an
  **Anmeldedatum** column in either `data/raw/` or `data/raw/Mitglieder/`.
  Their filenames must contain both `Mitgliederliste` and `Anmeldedatum`.
  These exports enrich the authoritative member list only; they never add
  current members.
- Put **Rollen nach Treffen** exports anywhere below `data/raw/`. Nested
  directories are scanned recursively; multiple exports are combined and
  duplicate role assignments are ignored.

The parser expects HTML exports, not CSV files. The folder locations and
filename filters above are enforced by the code.

Running the processing step refreshes the generated files in
`data/processed/`:

- `members.csv` contains the current members, their active/inactive status, and
  their easySpeak registration date when available. It also stores the stable
  easySpeak profile ID when the export provides one.
- `roles.csv` contains the consolidated role history.

Do not edit these CSV files by hand; refresh the source exports and run the
processing step again instead. The reports read the raw exports and processed
member data, so add new easySpeak exports before using a report.

Member identity handling is centralised during import. The parser removes
known easySpeak display artefacts such as enumeration prefixes, checkmarks,
invisible formatting characters, and repeated whitespace. When available,
the stable profile ID from the easySpeak link is preferred; otherwise the
case-insensitive normalised full name is used. Records with conflicting
profile IDs are kept separate and reported as an import warning. Re-run
`python main.py` after applying this fix so existing processed CSV files are
rebuilt with the stable IDs and consolidated role assignments.
The processing output also reports how many records were processed, identities
consolidated, conflicts found, and role assignments that could not be linked to
the current member export.

## Requirements and setup

The project requires **Python 3.12 or newer** and uses PyYAML for the club
configuration file.

```bash
git clone <repository-url>
cd toastmasters-vpe-assistant
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
```

On Windows, activate the environment with `.venv\Scripts\activate` instead.
Run the commands below from the repository root.

## Using the assistant

Use it as part of the regular VPE workflow:

1. Export the latest member list and role-history pages from easySpeak, then
   save them in the directories above.
2. Process the exports to update the local member list and role history.
3. Review inactivity and the contact radar to decide who to invite, encourage,
   re-engage, or thank.
4. Before planning a meeting, review the recommendations for its open roles.
   Experienced members are listed separately from development opportunities,
   with historical counts, time since role assignments, relevant experience,
   upcoming assignments, and adjacent-meeting context. These are starting
   points for a personal invitation, not automatic assignments.
5. After meetings, add the newest role export and repeat the process so the
   next set of reports reflects the latest participation.

Only active members are included in inactivity, contact-radar, and role
recommendation results. Members with a role planned for a future meeting are
not shown in the contact radar's **Reaktivierung** category. Recommendations
do not calculate suitability scores or impose automatic eligibility rules.
Role-specific development guidelines in `config/club.yaml` distinguish basic
and preferred experience for development suggestions; recorded experience in
the selected role is enough for the separate rotation category. Members
already assigned at the target meeting are shown separately, and the same
person can appear in more than one open-role shortlist.

## Commands

- `python main.py /help` shows all available commands.
- `python main.py` or `python main.py run` parses the raw easySpeak exports, checks the newest regular `data/raw/Mitglieder/*.html` export against `data/processed/members.csv`, and writes processed CSV files. It also combines every `*Mitgliederliste*Anmeldedatum*.html` export in `data/raw/` and `data/raw/Mitglieder/`, so newly added members and their registration dates are included.
- `python main.py /stats` shows a compact overview of all active members,
  including historical roles, speeches, evaluations, last recorded role, and
  upcoming assignments.
- `python main.py /stats "Member Name"` shows detailed statistics for one
  member. The name may be a case-insensitive partial match; multiple matches
  produce a compact overview. The detailed view separates historical counts
  from upcoming assignments and shows planned development milestones.
  Statistics use the existing processed member data, so run `python main.py`
  after importing a new EasySpeak member export.
- `python main.py /stats --role ROLE` shows role-specific statistics for all
  active members, including historical assignment count, last assignment,
  days since that assignment, and the next upcoming assignment. Supported
  canonical role keys include `speaker`, `evaluator`, `table_topics_master`,
  `toastmaster`, `timer`, `grammarian`, `listener`, `ah_counter`, `camera`,
  `humorist`, `president`, `meet_and_greet`, and `general_evaluator`.
  `tt_master` is accepted as a convenience alias for
  `table_topics_master`.
- `python main.py /inactivity` lists members by inactivity.
- `python main.py /radar` lists active members in grouped contact categories based on easySpeak role history.
- `python main.py /radar --top 5` shows the highest-priority outreach cases as an action list.
- `python main.py /focus` is a shortcut for the top outreach priorities.
- `python main.py /newcomers` lists everyone who joined within the last 365 days and whether they have completed their first speech.
- `python main.py /development` shows each active member's entry date, first speech, evaluation, Table Topics Master, Toastmaster, and role activity, ordered by newest entry date first.
- `python main.py /recommendations` suggests members for each upcoming meeting. Members
  already assigned at a meeting are shown separately from the primary suggestions.
  Each open role has separate experienced-member and development-opportunity
  tables. Recommendations show all matching candidates, use the guidelines in
  `config/club.yaml`, and do not calculate scores or resolve conflicts. By
  default this shows only the next meeting and the five development-focused
  roles. Use `--role ROLE` for one role, `--date YYYY-MM-DD` for a specific
  upcoming meeting, `--include-supporting` to include configured supporting
  roles, and `--all` to show every candidate instead of the configured display
  limit. The role scope, display limit, and guest-placeholder name patterns
  are configurable under `recommendations` in `config/club.yaml`. Rotation
  candidates are sorted by time since their last assignment of that role;
  development candidates are sorted by preferred before basic guideline level,
  then alphabetically by member name. Both groups prioritize members with a
  recorded role within `recommendations.recent_activity_days` (90 days by
  default), followed by less recently active members and then members without
  recorded role activity. This describes recorded role participation, not
  attendance.
- `python main.py /coverage` checks whether expected club meetings are represented
  in the imported role-history exports.
- `python main.py /coverage --from 2026-01-01 --to 2026-06-30` checks an explicit
  inclusive date range. Future dates are excluded from historical coverage checks;
  an explicitly requested range may include today.

## Meeting coverage configuration

Club-specific meeting rules are stored in `config/club.yaml`. The configuration
supports multiple historical schedule periods, weekdays, regular monthly
occurrences, optional occurrences, cancelled dates, and additional meetings.
`schedule_start` is the earliest date for which the configured schedule is
known; this prevents the first schedule period from being assumed indefinitely
into the past.

For example:

```yaml
schedule_start: "2026-01-01"

meeting_schedule:
  - valid_from: null
    valid_until: "2026-02-28"
    weekday: tuesday
    occurrences: [2, 4]
  - valid_from: "2026-03-01"
    valid_until: null
    weekday: tuesday
    occurrences: [1, 3]
    optional_occurrences: [5]

meeting_exceptions:
  cancelled: ["2026-04-07"]
  additional: ["2026-03-10"]
```

When no date range is supplied, `/coverage` uses the earliest historical meeting
date found in the role-table headers, bounded by `schedule_start`, and the latest
historical source date. This is a source-data bound, not proof that EasySpeak
exports cover every date in between. The report excludes future meetings and,
by default, today's meeting.

The report distinguishes meetings with recorded roles, source dates with no
recognised roles, expected meetings absent from the source exports, optional
meetings, cancelled meetings, and additional meetings. A missing role-data
warning does not prove that the meeting did not take place; it identifies a
date that needs manual investigation.

## Limitations and work in progress

- The parser depends on EasySpeak's HTML structure and expected German role and
  column labels. Changes to exported HTML may require code changes.
- Coverage relies on meeting dates in EasySpeak role-table column headers. The
  export filename and page title identify the export snapshot, not a complete
  coverage interval.
- Role counts include only role labels currently recognised by `roles.py`.
- Recommendations are heuristics. They do not confirm availability, send
  invitations, or prevent a person from appearing in multiple role shortlists.
- There is no EasySpeak API integration, web interface, or persistent database;
  exports and generated CSV files are local working data.
- The export workflow and the follow-up process around recommendations still
  need to be tailored to the club using the tool.

## Tests

```bash
python3 -m unittest discover -s tests
```
