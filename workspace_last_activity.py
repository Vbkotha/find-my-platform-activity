#!/usr/bin/env python3
"""
List every Lifebit Platform workspace you belong to, grouped by organisation,
with the last time you were active in each one.

Built on the same REST API and auth scheme that cloudos-cli uses
(https://github.com/lifebit-ai/cloudos-cli): an `apikey` header against
<platform-url>/api/...

Usage
-----
    pip install requests            # or: pip install cloudos-cli
    python workspace_last_activity.py --email you@lifebit.ai --apikey <TOKEN>
    # optional: --url https://<your-instance>  --output workspaces.csv  --debug

The API key can also be passed with the CLOUDOS_APIKEY environment variable,
which keeps it out of your shell history.

How "last time I was on the workspace" is worked out
----------------------------------------------------
The public API that cloudos-cli uses has no "last visited" field per workspace.
This script therefore takes the most recent of:
  * any last-access style field found on your membership record
    (lastAccess, lastLogin, lastVisitedAt, ... if the platform returns one),
  * your most recent job in that workspace       (GET /api/v2/jobs?user.id=me),
  * your most recent interactive session there   (GET /api/v3/interactive-sessions?onlyOwnerSessions=true).
The CSV shows each source in its own column, so you can see where the date came from.
Browsing a workspace without running anything leaves no trace in these sources.
"""

import argparse
import csv
import json
import os
import sys
from datetime import datetime, timezone

import requests
from requests.adapters import HTTPAdapter
from urllib3.util import Retry

DEFAULT_URL = "https://cloudos.lifebit.ai"

# Endpoints tried, in order, to list the workspaces (called "teams" in the API)
# the user belongs to. cloudos-cli itself never lists workspaces, so the exact
# route can vary between platform versions; the first one that answers with a
# list of workspaces is used. Override with --workspaces-endpoint if needed.
WORKSPACE_ENDPOINTS = [
    "/api/v1/users/me/teams",
    "/api/v1/teams?userId={user_id}",
    "/api/v1/teams",
    "/api/v2/teams",
]

# Keys in /users/me that may already hold the memberships.
ME_MEMBERSHIP_KEYS = ["teams", "workspaces", "memberships", "teamMemberships"]

LAST_ACCESS_KEYS = [
    "lastAccess", "lastAccessAt", "lastAccessedAt", "lastLogin", "lastLoginAt",
    "lastVisit", "lastVisitAt", "lastVisitedAt", "lastSeen", "lastSeenAt",
    "lastActivity", "lastActivityAt", "lastActiveAt",
]

DEBUG = False


def log(msg):
    print(msg, file=sys.stderr)


def debug(msg):
    if DEBUG:
        log(f"[debug] {msg}")


def make_session(apikey):
    s = requests.Session()
    retry = Retry(total=5, backoff_factor=1, status_forcelist=[429, 500, 502, 503, 504],
                  allowed_methods=["GET"])
    s.mount("https://", HTTPAdapter(max_retries=retry))
    s.mount("http://", HTTPAdapter(max_retries=retry))
    s.headers.update({"apikey": apikey, "Content-type": "application/json"})
    return s


def get_json(session, url, params=None, verify=True):
    r = session.get(url, params=params, verify=verify, timeout=60)
    debug(f"GET {r.url} -> {r.status_code}")
    if r.status_code >= 400:
        return None, r.status_code
    try:
        return r.json(), r.status_code
    except ValueError:
        return None, r.status_code


# --------------------------------------------------------------------------- #
# Parsing helpers (tolerant of the shape differences between API versions)
# --------------------------------------------------------------------------- #
def oid(obj):
    if isinstance(obj, dict):
        return obj.get("_id") or obj.get("id")
    return obj if isinstance(obj, str) else None


def parse_ts(value):
    if not value:
        return None
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(value / 1000 if value > 1e12 else value, tz=timezone.utc)
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def latest(*dts):
    dts = [d for d in dts if d]
    return max(dts) if dts else None


def extract_list(payload, preferred_keys):
    """Return the first list of dicts found in payload."""
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict):
        for k in preferred_keys:
            if isinstance(payload.get(k), list):
                return payload[k]
        for v in payload.values():
            if isinstance(v, list) and v and isinstance(v[0], dict):
                return v
    return []


def normalise_workspace(item):
    """Turn a team / membership record into a flat workspace dict."""
    team = item.get("team") if isinstance(item.get("team"), dict) else item
    org = (team.get("organisation") or team.get("organization")
           or item.get("organisation") or item.get("organization") or {})
    if not isinstance(org, dict):
        org = {"_id": org}
    last_access = latest(*[parse_ts(item.get(k)) for k in LAST_ACCESS_KEYS],
                         *[parse_ts(team.get(k)) for k in LAST_ACCESS_KEYS])
    return {
        "workspace_id": oid(team),
        "workspace_name": team.get("name") or team.get("label") or "",
        "organisation_id": oid(org) or "",
        "organisation_name": org.get("name") or org.get("label") or "",
        "role": item.get("role") or item.get("roles") or team.get("role") or "",
        "membership_last_access": last_access,
    }


# --------------------------------------------------------------------------- #
# API calls
# --------------------------------------------------------------------------- #
def get_me(session, base, verify):
    me, status = get_json(session, f"{base}/api/v1/users/me", verify=verify)
    if me is None:
        sys.exit(f"Could not read /api/v1/users/me (HTTP {status}). Check the API key and --url.")
    return me


def get_workspaces(session, base, me, verify, endpoint_override=None):
    user_id = oid(me)
    for key in ME_MEMBERSHIP_KEYS:
        items = me.get(key)
        if isinstance(items, list) and items and isinstance(items[0], dict):
            debug(f"Workspaces taken from users/me['{key}']")
            return [normalise_workspace(i) for i in items]

    endpoints = [endpoint_override] if endpoint_override else WORKSPACE_ENDPOINTS
    for ep in endpoints:
        url = base + ep.format(user_id=user_id)
        payload, status = get_json(session, url, verify=verify)
        if payload is None:
            continue
        items = extract_list(payload, ["teams", "workspaces", "memberships", "items", "data"])
        ws = [normalise_workspace(i) for i in items if isinstance(i, dict)]
        ws = [w for w in ws if w["workspace_id"]]
        if ws:
            debug(f"Workspaces taken from {ep}")
            if DEBUG:
                debug("First raw record: " + json.dumps(items[0], default=str)[:1500])
            return ws
    sys.exit("Could not find an endpoint that lists your workspaces. Rerun with --debug, "
             "then pass the right route with --workspaces-endpoint "
             "(open the platform's workspace switcher with the browser dev tools Network tab "
             "to see which call it makes).")


def get_org_names(session, base, org_ids, verify):
    """Best effort: fill in organisation names that were returned only as ids."""
    names = {}
    for org_id in org_ids:
        for ep in (f"/api/v1/organisations/{org_id}", f"/api/v1/organizations/{org_id}"):
            payload, _ = get_json(session, base + ep, verify=verify)
            if isinstance(payload, dict) and payload.get("name"):
                names[org_id] = payload["name"]
                break
    return names


def last_job(session, base, team_id, user_id, verify):
    params = {"teamId": team_id, "user.id": user_id, "archived.status": "false",
              "page": 1, "limit": 10}
    best = None
    for archived in ("false", "true"):
        params["archived.status"] = archived
        payload, _ = get_json(session, f"{base}/api/v2/jobs", params=params, verify=verify)
        for job in extract_list(payload, ["jobs"]):
            owner = oid(job.get("user"))
            if owner and user_id and owner != user_id:
                continue
            best = latest(best, parse_ts(job.get("updatedAt")), parse_ts(job.get("createdAt")),
                          parse_ts(job.get("endTime")), parse_ts(job.get("startTime")))
    return best


def last_session(session, base, team_id, verify):
    params = {"teamId": team_id, "page": 1, "limit": 100, "onlyOwnerSessions": "true"}
    best = None
    for archived in ("false", "true"):
        params["archived.status"] = archived
        payload, _ = get_json(session, f"{base}/api/v3/interactive-sessions",
                              params=params, verify=verify)
        for s in extract_list(payload, ["sessions"]):
            best = latest(best, *[parse_ts(s.get(k)) for k in
                                  ("updatedAt", "createdAt", "lastStartedAt", "startedAt",
                                   "stoppedAt", "lastSavedAt")])
    return best


# --------------------------------------------------------------------------- #
def fmt(dt):
    return dt.strftime("%Y-%m-%d %H:%M UTC") if dt else ""


def main():
    global DEBUG
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--email", required=True, help="Your platform email address")
    p.add_argument("--apikey", default=os.environ.get("CLOUDOS_APIKEY"),
                   help="Lifebit API token (or set CLOUDOS_APIKEY)")
    p.add_argument("--url", default=os.environ.get("CLOUDOS_URL", DEFAULT_URL),
                   help=f"Platform URL (default {DEFAULT_URL})")
    p.add_argument("--output", default="my_workspaces.csv", help="CSV output path")
    p.add_argument("--workspaces-endpoint",
                   help="API route that lists your workspaces, e.g. /api/v1/teams?userId={user_id}")
    p.add_argument("--no-ssl-verify", action="store_true")
    p.add_argument("--debug", action="store_true", help="Print every API call and its status")
    args = p.parse_args()
    DEBUG = args.debug
    if not args.apikey:
        p.error("--apikey or CLOUDOS_APIKEY is required")

    base = args.url.rstrip("/")
    verify = not args.no_ssl_verify
    session = make_session(args.apikey)

    me = get_me(session, base, verify)
    user_id = oid(me)
    me_email = (me.get("email") or "").lower()
    if me_email and me_email != args.email.lower():
        sys.exit(f"The API key belongs to {me_email}, not {args.email}. "
                 "Use a token generated by the account you want to report on.")
    log(f"Authenticated as {me_email or args.email} (user id {user_id})")

    workspaces = get_workspaces(session, base, me, verify, args.workspaces_endpoint)
    log(f"Found {len(workspaces)} workspace(s). Checking activity in each...")

    missing = {w["organisation_id"] for w in workspaces
               if w["organisation_id"] and not w["organisation_name"]}
    org_names = get_org_names(session, base, missing, verify) if missing else {}

    rows = []
    for i, w in enumerate(workspaces, 1):
        log(f"  [{i}/{len(workspaces)}] {w['workspace_name'] or w['workspace_id']}")
        job_dt = last_job(session, base, w["workspace_id"], user_id, verify)
        sess_dt = last_session(session, base, w["workspace_id"], verify)
        overall = latest(w["membership_last_access"], job_dt, sess_dt)
        role = w["role"]
        rows.append({
            "organisation": w["organisation_name"] or org_names.get(w["organisation_id"], "")
                            or w["organisation_id"] or "(no organisation)",
            "organisation_id": w["organisation_id"],
            "workspace": w["workspace_name"],
            "workspace_id": w["workspace_id"],
            "role": ", ".join(role) if isinstance(role, list) else role,
            "last_active": fmt(overall),
            "days_since_active": (datetime.now(timezone.utc) - overall).days if overall else "",
            "last_membership_access": fmt(w["membership_last_access"]),
            "last_job": fmt(job_dt),
            "last_interactive_session": fmt(sess_dt),
        })

    # Group by organisation, most recently used first.
    rows.sort(key=lambda r: r["last_active"], reverse=True)
    rows.sort(key=lambda r: (r["organisation"].lower(), r["last_active"] == ""))

    with open(args.output, "w", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0].keys()) if rows else ["organisation"])
        writer.writeheader()
        writer.writerows(rows)

    current = None
    for r in rows:
        if r["organisation"] != current:
            current = r["organisation"]
            print(f"\n== {current} ==")
        print(f"  {r['workspace'][:45]:45}  {r['last_active'] or 'no activity found':22}  {r['workspace_id']}")
    log(f"\nWrote {len(rows)} rows to {args.output}")


if __name__ == "__main__":
    main()
