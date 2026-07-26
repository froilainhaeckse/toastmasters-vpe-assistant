# Toastmasters VPE Assistant

Terminal commands:

- `python main.py /help` shows all available commands.
- `python main.py` or `python main.py run` parses the raw easySpeak exports, checks the newest `data/raw/Mitglieder/*.html` export against `data/processed/members.csv`, and writes processed CSV files.
- `python main.py /stats "Member Name"` shows role statistics for one member.
- `python main.py /inactivity` lists members by inactivity.
- `python main.py /radar` lists active members in grouped contact categories based on easySpeak role history.
- `python main.py /radar --top 5` shows the highest-priority outreach cases as an action list.
- `python main.py /focus` is a shortcut for the top outreach priorities.
- `python main.py /recommendations` suggests members for each upcoming meeting. Members
  already signed up for a meeting are excluded, and each suggested member appears in
  only one role for that meeting. Recommendations are shown only for roles with open
  slots.