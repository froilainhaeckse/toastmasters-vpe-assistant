# Toastmasters VPE Assistant

The Toastmasters VPE Assistant helps a Vice President Education turn exported
easySpeak club data into practical follow-up actions. It combines the current
member list with meeting-role history to show participation statistics, surface
members who may need outreach, and suggest suitable people for unfilled roles
at upcoming club meetings.

## How it works

The assistant reads easySpeak HTML exports from `data/raw/`:

- Put member-list exports in `data/raw/Mitglieder/`. The newest file named
  `Mitgliederliste_DDMMYYYY.html` is used as the current membership source.
- To import registration dates, also put member-list exports containing an
  **Anmeldedatum** column in either `data/raw/` or `data/raw/Mitglieder/`.
  Their filenames must contain both `Mitgliederliste` and `Anmeldedatum`.
- Put **Rollen nach Treffen** exports directly in `data/raw/`. Multiple
  exports are combined, and duplicate role assignments are ignored.

The parser expects HTML exports, not CSV files. The repository does not record
the exact EasySpeak menu or button sequence used to create these exports, so
that click-by-click part still needs to be filled in for the club using the
tool. The filename patterns and destination folders above are the parts
enforced by the code.

Running the processing step refreshes the generated files in
`data/processed/`:

- `members.csv` contains the current members, their active/inactive status, and
  their easySpeak registration date when available.
- `roles.csv` contains the consolidated role history.

Do not edit these CSV files by hand; refresh the source exports and run the
processing step again instead. The reports read the raw exports and processed
member data, so add new easySpeak exports before using a report.

## Requirements and setup

The project requires **Python 3.12 or newer** and has no runtime dependencies
listed in `pyproject.toml`.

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
4. Before planning a meeting, review the recommendations for its open key
   roles. The suggestions favour development opportunities, fair rotation, and
   recent engagement; they are starting points for a personal invitation, not
   automatic assignments.
5. After meetings, add the newest role export and repeat the process so the
   next set of reports reflects the latest participation.

Only active members are included in inactivity, contact-radar, and role
recommendation results. Members with a role planned for a future meeting are
not shown in the contact radar's **Reaktivierung** category. Recommendations
prioritize an appropriate next development step, newer members, and rotation.
They also apply experience requirements for some roles: Evaluator requires at
least two completed speeches, including one in the last 24 months; Toastmaster
and General Evaluator require broader experience. Members with older
participation can remain eligible, but may be ranked below currently active
members. Recommendations omit people already assigned to that meeting, but
the same person can appear in more than one open-role shortlist.

## Commands

- `python main.py /help` shows all available commands.
- `python main.py` or `python main.py run` parses the raw easySpeak exports, checks the newest regular `data/raw/Mitglieder/*.html` export against `data/processed/members.csv`, and writes processed CSV files. It also combines every `*Mitgliederliste*Anmeldedatum*.html` export in `data/raw/` and `data/raw/Mitglieder/`, so newly added members and their registration dates are included.
- `python main.py /stats "Member Name"` shows role statistics and development milestones for one member.
- `python main.py /inactivity` lists members by inactivity.
- `python main.py /radar` lists active members in grouped contact categories based on easySpeak role history.
- `python main.py /radar --top 5` shows the highest-priority outreach cases as an action list.
- `python main.py /focus` is a shortcut for the top outreach priorities.
- `python main.py /newcomers` lists everyone who joined within the last 365 days and whether they have completed their first speech.
- `python main.py /development` shows each active member's entry date, first speech, evaluation, Table Topics Master, Toastmaster, and role activity, ordered by newest entry date first.
- `python main.py /recommendations` suggests members for each upcoming meeting. Members
  already signed up for a meeting are excluded, and each suggested member appears in
  the shortlist for open roles. Recommendations are shown only for roles with open
  slots; they are not automatic assignments and do not resolve conflicts.

## Limitations and work in progress

- The parser depends on EasySpeak's HTML structure and expected German role and
  column labels. Changes to exported HTML may require code changes.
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
