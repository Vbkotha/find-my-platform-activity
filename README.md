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

`GET /api/v1/teams` returns your membership record for every workspace you belong to, including `lastAccessAt`: the platform's own record of when you last used that workspace. The script reports it as `last_active`, with `days_since_active` next to it.

**The script makes no calls scoped to a workspace** (anything with `?teamId=...`). The platform counts those as you accessing the workspace and resets `lastAccessAt` to the current time, which would erase the date this script reports. It only calls `/api/v1/users/me` and `/api/v1/teams`, so you can run it as often as you like without changing the results. Don't add job or session lookups per workspace for the same reason.

## Finding the workspace-list route

cloudos-cli never lists workspaces, so the script tries a few likely routes. If none works, open the platform's workspace switcher with the browser dev tools Network tab open, find the call that returns your workspaces, and pass its path with `--workspaces-endpoint`. `{user_id}` in the path is replaced with your user ID.
