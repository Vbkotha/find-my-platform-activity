# find-my-platform-activity

Lists every Lifebit Platform workspace you belong to, grouped by organisation, with the last time you were active in each. Use it to decide which workspaces to claim ownership of.

It uses the same REST API and `apikey` auth as [cloudos-cli](https://github.com/lifebit-ai/cloudos-cli).

## Usage

```bash
pip install -r requirements.txt
CLOUDOS_APIKEY=<your token> python workspace_last_activity.py --email you@lifebit.ai --output my_workspaces.csv
```

Options:

- `--url https://<instance>`: platform URL (default `https://cloudos.lifebit.ai`)
- `--apikey`: token, instead of the `CLOUDOS_APIKEY` environment variable
- `--workspaces-endpoint '/api/...'`: the route that lists your workspaces, if the built-in guesses don't work on your instance
- `--debug`: print every API call and its status

The script stops if the token belongs to a different email from `--email`.

## How "last active" is worked out

The API has no per-workspace "last visited" date, so the script takes the most recent of:

1. a last-access field on your membership record, if the platform returns one
2. your latest job in the workspace (`/api/v2/jobs`, filtered to your user)
3. your latest interactive session there (`/api/v3/interactive-sessions`, your sessions only)

The CSV has one column per source. Browsing a workspace without running anything leaves no trace, so "no activity found" means "check manually", not "unused".

## Finding the workspace-list route

cloudos-cli never lists workspaces, so the script tries a few likely routes. If none works, open the platform's workspace switcher with the browser dev tools Network tab open, find the call that returns your workspaces, and pass its path with `--workspaces-endpoint`. `{user_id}` in the path is replaced with your user ID.
