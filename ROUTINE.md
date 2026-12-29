# Routine

Paste this as the routine's prompt at claude.ai/code/routines:

> Run `./run.sh` from the main branch and follow CLAUDE.md. If it prints `RESULT: PUSHED.`, reply with one line: the fetch time and any new gaps. Do nothing else.

Settings:

- Repository: this one, with "Allow unrestricted branch pushes" on.
- Network access: allow `forecast.weather.gov`, `skirose.com` and `donnerlakeinn.com`.
- Schedule: daily, 4:47 am, America/Los_Angeles.
