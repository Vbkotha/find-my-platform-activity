# find-my-platform-activity

Lists every Lifebit Platform workspace you belong to, grouped by organisation, with the last time you were active in each. Use it to decide which workspaces to claim ownership of.

It uses the same REST API and `apikey` auth as [cloudos-cli](https://github.com/lifebit-ai/cloudos-cli).

## Usage

```bash
pip install -r requirements.txt
CLOUDOS_APIKEY=<your token> python workspace_last_activity.py --email you@lifebit.ai --output my_workspaces.csv
```

### Two (or more) accounts

Give one email and one key per account, in the same order:

```bash
CLOUDOS_APIKEY_1=<token A> CLOUDOS_APIKEY_2=<token B> \
  python workspace_last_activity.py --email a@lifebit.ai --email b@example.com --output my_workspaces.csv
```

The output gets an `account` column. A workspace both accounts belong to appears once per account, so you can see which one used it last. If the accounts are on different platform instances, pass `--url` once per `--email`, in the same order.

Options:

- `--url https://<instance>`: platform URL (default `https://cloudos.lifebit.ai`); one for all accounts, or one per `--email`
- `--apikey`: token, instead of the environment variables; repeat it once per `--email`
- `--workspaces-endpoint '/api/...'`: the route that lists your workspaces, if the built-in guesses don't work on your instance
- `--debug`: print every API call and its status

The script stops if a token belongs to a different email from the `--email` it's paired with.

## How "last active" is worked out

The API has no per-workspace "last visited" date, so the script takes the most recent of:

1. a last-access field on your membership record, if the platform returns one
2. your latest job in the workspace (`/api/v2/jobs`, filtered to your user)
3. your latest interactive session there (`/api/v3/interactive-sessions`, your sessions only)

The CSV has one column per source. Browsing a workspace without running anything leaves no trace, so "no activity found" means "check manually", not "unused".

## Finding the workspace-list route

cloudos-cli never lists workspaces, so the script tries a few likely routes. If none works, open the platform's workspace switcher with the browser dev tools Network tab open, find the call that returns your workspaces, and pass its path with `--workspaces-endpoint`. `{user_id}` in the path is replaced with your user ID.
