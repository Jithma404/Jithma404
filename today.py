#!/usr/bin/env python3
"""
Auto-updating Neofetch-style GitHub Profile SVG generator for Jithma404.
Queries the GitHub GraphQL API for live repository, commit, star, follower,
and lines-of-code statistics, then renders dark_mode.svg.
"""

from __future__ import annotations

import datetime
import hashlib
import html
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

# ==============================================================================
# PROFILE CONFIGURATION — Customize your Neofetch details here
# ==============================================================================
PROFILE_CONFIG: dict[str, Any] = {
    "username": os.environ.get("USER_NAME", "Jithma404"),
    "prompt": "jithma@404",
    # Optional: set your birth date as "YYYY-MM-DD" to show your exact age uptime.
    # Leave empty ("") to automatically show your GitHub account uptime instead.
    "birthday": "",
    "os": "Windows 11, Linux",
    "host": "SLIIT - Faculty of Computing",
    "kernel": "CS / AI-ML & Robotics Developer",
    "ide": "VS Code, Arduino IDE",
    "languages_programming": "Python, C++, Java",
    "languages_computer": "HTML, CSS, JSON, Markdown",
    "languages_real": "English",
    "hobbies_software": "AI / ML, Automation, Game Dev",
    "hobbies_hardware": "Arduino, Smart Robotics",
    # Contact section (leave empty string "" to hide a row)
    "contact": [
        ("GitHub", "github.com/Jithma404"),
        ("LinkedIn", "in/jithma-bhathila-28b64439b"),
        # ("Email.Personal", "your.email@gmail.com"),
        # ("Discord", "your_discord"),
    ],
}

# Repositories to exclude from LOC counting (e.g. forks or large vendor repos)
EXCLUDED_REPOS: set[str] = set()

GRAPHQL_ENDPOINT = "https://api.github.com/graphql"
ROOT_DIR = Path(__file__).resolve().parent
CACHE_DIR = ROOT_DIR / "cache"
SVG_PATH = ROOT_DIR / "dark_mode.svg"
LINE_WIDTH = 60
LEFT_COL_WIDTH = 37
RIGHT_COL_WIDTH = 20  # 37 + 3 (" | ") + 20 = 60

# Dark hacker hooded figure ASCII art (41 columns wide, 28 lines tall)
# Use {g}...{/g} tags around segments to highlight in hacker green (#3fb950).
ASCII_ART_LINES: list[str] = [
    r"             .::::::::::::::.            ",
    r"          .:##################:.         ",
    r"        .:######MMMMMMMMMM######:.       ",
    r"       :#####MMMMMMMMMMMMMMMM#####:      ",
    r"      :####MMMMMM##########MMMM####:     ",
    r"     :####MMMM#              #MMMM###:   ",
    r"    :####MMM#                  #MMM###:  ",
    r"   :####MMM#    .-.      .-.    #MMM###: ",
    r"   :###MMM#    ( {g}o{/g} )    ( {g}o{/g} )    #MMM##: ",
    r"   :###MMM#     `-'  /\  `-'     #MMM##: ",
    r"   :###MMM#         /  \         #MMM##: ",
    r"   :###MMMM#        `--'        #MMMM##: ",
    r"   :####MMMM#    .::::::::.    #MMMM###: ",
    r"    :####MMMM#   `::::::::'   #MMMM###:  ",
    r"     :####MMMM#              #MMMM###:   ",
    r"      :#####MMMM#          #MMMM####:    ",
    r"     .:######MMMMMM######MMMMMM######:.  ",
    r"   .:#######MMMMMMMMMMMMMMMMMM########:. ",
    r"  .:#####MM####################MM######:.",
    r" .:###MMM#     \          /     #MMM###:.",
    r" :##MMMM#       \   /\   /       #MMMM#::",
    r" :#MMMM#         \ /  \ /        #MMMM##:",
    r" :#MMMM#          \/  \/         #MMMM##:",
    r" :#MMMM#         | {g}404{/g} |        #MMMM##:",
    r" :#MMMM#         |_____|        #MMMM##:",
    r" :#MMMM#                        #MMMM##:",
    r" `#MMMM##########################MMMM##'",
    r"  `####################################' ",
]


def get_token() -> str:
    """Return GitHub API token from environment variables."""
    return os.environ.get("ACCESS_TOKEN") or os.environ.get("GITHUB_TOKEN") or ""


def graphql_request(query: str, variables: dict[str, Any], token: str) -> dict[str, Any]:
    """Execute a GitHub GraphQL request with retry and backoff."""
    payload = json.dumps({"query": query, "variables": variables}).encode("utf-8")
    headers = {
        "Authorization": f"bearer {token}",
        "Content-Type": "application/json",
        "User-Agent": "Jithma404-Profile-Stats",
    }

    last_err: Exception | None = None
    for attempt in range(4):
        req = urllib.request.Request(GRAPHQL_ENDPOINT, data=payload, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                if "errors" in data:
                    raise RuntimeError(f"GraphQL errors: {data['errors']}")
                return data["data"]
        except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError) as err:
            last_err = err
            time.sleep(2 ** attempt)
    raise RuntimeError(f"GraphQL request failed after retries: {last_err}")


def fetch_user_overview(username: str, token: str) -> dict[str, Any]:
    """Fetch user ID, account creation date, followers, and repo counts."""
    query = """
    query($login: String!) {
      user(login: $login) {
        id
        createdAt
        followers {
          totalCount
        }
        ownedRepos: repositories(ownerAffiliations: [OWNER]) {
          totalCount
        }
        contributedRepos: repositoriesContributedTo(
          contributionTypes: [COMMIT, PULL_REQUEST, ISSUE, REPOSITORY]
        ) {
          totalCount
        }
      }
    }
    """
    return graphql_request(query, {"login": username}, token)["user"]


def fetch_all_repositories(username: str, token: str) -> list[dict[str, Any]]:
    """Paginate through all repositories the user owns, collaborates on, or belongs to."""
    query = """
    query($login: String!, $cursor: String) {
      user(login: $login) {
        repositories(
          first: 50
          ownerAffiliations: [OWNER, COLLABORATOR, ORGANIZATION_MEMBER]
          after: $cursor
        ) {
          pageInfo {
            hasNextPage
            endCursor
          }
          nodes {
            nameWithOwner
            isFork
            owner {
              login
            }
            stargazers {
              totalCount
            }
            defaultBranchRef {
              name
            }
          }
        }
      }
    }
    """
    repos: list[dict[str, Any]] = []
    cursor: str | None = None
    while True:
        data = graphql_request(query, {"login": username, "cursor": cursor}, token)
        repo_conn = data["user"]["repositories"]
        repos.extend(repo_conn["nodes"])
        if not repo_conn["pageInfo"]["hasNextPage"]:
            break
        cursor = repo_conn["pageInfo"]["endCursor"]
    return repos


def fetch_repo_loc_and_commits(
    owner: str, name: str, user_id: str, token: str
) -> tuple[int, int, int]:
    """Fetch commit count, additions, and deletions authored by user_id on default branch."""
    query = """
    query($owner: String!, $name: String!, $userId: ID!, $cursor: String) {
      repository(owner: $owner, name: $name) {
        defaultBranchRef {
          target {
            ... on Commit {
              history(first: 100, author: {id: $userId}, after: $cursor) {
                totalCount
                pageInfo {
                  hasNextPage
                  endCursor
                }
                edges {
                  node {
                    additions
                    deletions
                  }
                }
              }
            }
          }
        }
      }
    }
    """
    commits = 0
    additions = 0
    deletions = 0
    cursor: str | None = None

    while True:
        data = graphql_request(
            query,
            {"owner": owner, "name": name, "userId": user_id, "cursor": cursor},
            token,
        )
        branch_ref = (data.get("repository") or {}).get("defaultBranchRef")
        if not branch_ref or not branch_ref.get("target"):
            break
        history = branch_ref["target"].get("history")
        if not history:
            break
        commits = history["totalCount"]
        for edge in history["edges"]:
            node = edge["node"]
            additions += node.get("additions", 0)
            deletions += node.get("deletions", 0)
        if not history["pageInfo"]["hasNextPage"]:
            break
        cursor = history["pageInfo"]["endCursor"]

    return commits, additions, deletions


def fetch_total_contribution_commits(username: str, created_at: str, token: str) -> int:
    """Sum total commit contributions across all years since account creation."""
    query = """
    query($login: String!, $from: DateTime!, $to: DateTime!) {
      user(login: $login) {
        contributionsCollection(from: $from, to: $to) {
          totalCommitContributions
          restrictedContributionsCount
        }
      }
    }
    """
    start_year = int(created_at[:4])
    current_year = datetime.datetime.now(datetime.timezone.utc).year
    total = 0
    for year in range(start_year, current_year + 1):
        data = graphql_request(
            query,
            {
                "login": username,
                "from": f"{year}-01-01T00:00:00Z",
                "to": f"{year}-12-31T23:59:59Z",
            },
            token,
        )
        cc = data["user"]["contributionsCollection"]
        total += cc["totalCommitContributions"] + cc["restrictedContributionsCount"]
    return total


def load_cache(cache_file: Path) -> dict[str, dict[str, int]]:
    """Load per-repository cached commit and LOC counts."""
    if cache_file.exists():
        try:
            return json.loads(cache_file.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return {}
    return {}


def save_cache(cache_file: Path, data: dict[str, dict[str, int]]) -> None:
    """Persist per-repository cached stats."""
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cache_file.write_text(json.dumps(data, indent=2, sort_keys=True), encoding="utf-8")


def collect_github_stats(username: str, token: str) -> dict[str, Any]:
    """Gather all GitHub statistics needed for the Neofetch SVG."""
    overview = fetch_user_overview(username, token)
    user_id = overview["id"]
    created_at = overview["createdAt"]
    followers = overview["followers"]["totalCount"]
    owned_repos_count = overview["ownedRepos"]["totalCount"]
    contributed_repos_count = overview["contributedRepos"]["totalCount"]

    repos = fetch_all_repositories(username, token)
    cache_hash = hashlib.sha256(username.encode("utf-8")).hexdigest()[:12]
    cache_file = CACHE_DIR / f"{cache_hash}.json"
    repo_cache = load_cache(cache_file)

    stars = 0
    total_additions = 0
    total_deletions = 0
    repo_commits_sum = 0

    for repo in repos:
        nwo = repo["nameWithOwner"]
        is_owner = repo["owner"]["login"].lower() == username.lower()
        if is_owner:
            stars += repo["stargazers"]["totalCount"]

        if nwo in EXCLUDED_REPOS or not repo.get("defaultBranchRef"):
            continue

        try:
            c, add, rem = fetch_repo_loc_and_commits(
                repo["owner"]["login"],
                nwo.split("/", 1)[1],
                user_id,
                token,
            )
            repo_cache[nwo] = {"commits": c, "additions": add, "deletions": rem}
        except RuntimeError:
            cached = repo_cache.get(nwo, {"commits": 0, "additions": 0, "deletions": 0})
            c, add, rem = cached["commits"], cached["additions"], cached["deletions"]

        repo_commits_sum += c
        total_additions += add
        total_deletions += rem

    save_cache(cache_file, repo_cache)

    contribution_commits = fetch_total_contribution_commits(username, created_at, token)
    commits = max(contribution_commits, repo_commits_sum)

    return {
        "created_at": created_at,
        "repos": owned_repos_count,
        "contributed": max(contributed_repos_count, owned_repos_count),
        "stars": stars,
        "commits": commits,
        "followers": followers,
        "additions": total_additions,
        "deletions": total_deletions,
        "loc": max(0, total_additions - total_deletions),
    }


def format_uptime(start_date_str: str, suffix: str = "") -> str:
    """Format elapsed years, months, and days from an ISO date string."""
    clean = start_date_str[:10]
    start = datetime.date.fromisoformat(clean)
    today = datetime.date.today()

    years = today.year - start.year
    months = today.month - start.month
    days = today.day - start.day

    if days < 0:
        months -= 1
        prev_month_end = today.replace(day=1) - datetime.timedelta(days=1)
        days += prev_month_end.day
    if months < 0:
        years -= 1
        months += 12

    def plural(val: int, unit: str) -> str:
        return f"{val} {unit}" if val == 1 else f"{val} {unit}s"

    text = f"{plural(years, 'year')}, {plural(months, 'month')}, {plural(days, 'day')}"
    return f"{text}{suffix}"


def build_dot_leader(key_text: str, value_text: str, total_width: int = LINE_WIDTH) -> str:
    """Return a dot-leader string (' .... ') padding between key and value."""
    used = len(key_text) + len(value_text) + 2
    dot_count = max(2, total_width - used)
    return " " + ("." * dot_count) + " "


def render_kv_line(y: int, key: str, value: str, x: int = 375) -> str:
    """Render a single Neofetch key-value line with dot leaders."""
    key_label = f"{key}:"
    dots = build_dot_leader(key_label, value, LINE_WIDTH)
    return (
        f'<text x="{x}" y="{y}" xml:space="preserve">'
        f'<tspan class="key">{html.escape(key_label)}</tspan>'
        f'<tspan class="dots">{html.escape(dots)}</tspan>'
        f'<tspan class="value">{html.escape(value)}</tspan>'
        f"</text>"
    )


def render_section_header(y: int, title: str, x: int = 375) -> str:
    """Render a section divider line matching Neofetch headers."""
    dashes = "─" * max(4, LINE_WIDTH - len(title) - 1)
    return (
        f'<text x="{x}" y="{y}" xml:space="preserve">'
        f'<tspan class="header">{html.escape(title)} </tspan>'
        f'<tspan class="dots">{dashes}</tspan>'
        f"</text>"
    )


def render_ascii_art() -> list[str]:
    """Render the left-pane hooded hacker ASCII art lines."""
    elements: list[str] = []
    start_y = 44
    step_y = 17
    for idx, raw_line in enumerate(ASCII_ART_LINES):
        y = start_y + idx * step_y
        parts = raw_line.split("{g}")
        spans: list[str] = []
        for part_idx, part in enumerate(parts):
            if part_idx == 0:
                if part:
                    spans.append(html.escape(part))
            else:
                green_text, _, rest = part.partition("{/g}")
                spans.append(f'<tspan class="addColor">{html.escape(green_text)}</tspan>')
                if rest:
                    spans.append(html.escape(rest))
        elements.append(
            f'<text x="26" y="{y}" class="ascii" xml:space="preserve">{"".join(spans)}</text>'
        )
    return elements


def render_svg(stats: dict[str, Any]) -> str:
    """Build the complete dark hacker Neofetch SVG document."""
    birthday = PROFILE_CONFIG["birthday"].strip()
    if birthday:
        uptime_str = format_uptime(birthday)
    else:
        uptime_str = format_uptime(stats["created_at"], " (GitHub)")

    right_lines: list[str] = []
    y = 44
    step = 23

    # Header
    right_lines.append(render_section_header(y, PROFILE_CONFIG["prompt"]))
    y += step

    # System specs
    specs = [
        ("OS", PROFILE_CONFIG["os"]),
        ("Uptime", uptime_str),
        ("Host", PROFILE_CONFIG["host"]),
        ("Kernel", PROFILE_CONFIG["kernel"]),
        ("IDE", PROFILE_CONFIG["ide"]),
    ]
    for k, v in specs:
        right_lines.append(render_kv_line(y, k, v))
        y += step

    y += 14  # section gap

    # Languages
    langs = [
        ("Languages.Programming", PROFILE_CONFIG["languages_programming"]),
        ("Languages.Computer", PROFILE_CONFIG["languages_computer"]),
        ("Languages.Real", PROFILE_CONFIG["languages_real"]),
    ]
    for k, v in langs:
        right_lines.append(render_kv_line(y, k, v))
        y += step

    y += 14  # section gap

    # Hobbies
    hobbies = [
        ("Hobbies.Software", PROFILE_CONFIG["hobbies_software"]),
        ("Hobbies.Hardware", PROFILE_CONFIG["hobbies_hardware"]),
    ]
    for k, v in hobbies:
        right_lines.append(render_kv_line(y, k, v))
        y += step

    y += 14  # section gap

    # Contact
    contacts = [(k, v) for k, v in PROFILE_CONFIG["contact"] if v.strip()]
    if contacts:
        right_lines.append(render_section_header(y, "- Contact"))
        y += step
        for k, v in contacts:
            right_lines.append(render_kv_line(y, k, v))
            y += step
        y += 14

    # GitHub Stats
    right_lines.append(render_section_header(y, "- GitHub Stats"))
    y += step

    repos_val = f"{stats['repos']:,} (Contributed: {stats['contributed']:,})"
    stars_val = f"{stats['stars']:,}"
    commits_val = f"{stats['commits']:,}"
    followers_val = f"{stats['followers']:,}"

    repos_dots = build_dot_leader("Repos:", repos_val, LEFT_COL_WIDTH)
    stars_dots = build_dot_leader("Stars:", stars_val, RIGHT_COL_WIDTH)
    right_lines.append(
        f'<text x="375" y="{y}" xml:space="preserve">'
        f'<tspan class="key">Repos:</tspan>'
        f'<tspan class="dots">{repos_dots}</tspan>'
        f'<tspan class="value">{repos_val}</tspan>'
        f'<tspan class="dots"> | </tspan>'
        f'<tspan class="key">Stars:</tspan>'
        f'<tspan class="dots">{stars_dots}</tspan>'
        f'<tspan class="value">{stars_val}</tspan>'
        f"</text>"
    )
    y += step

    commits_dots = build_dot_leader("Commits:", commits_val, LEFT_COL_WIDTH)
    followers_dots = build_dot_leader("Followers:", followers_val, RIGHT_COL_WIDTH)
    right_lines.append(
        f'<text x="375" y="{y}" xml:space="preserve">'
        f'<tspan class="key">Commits:</tspan>'
        f'<tspan class="dots">{commits_dots}</tspan>'
        f'<tspan class="value">{commits_val}</tspan>'
        f'<tspan class="dots"> | </tspan>'
        f'<tspan class="key">Followers:</tspan>'
        f'<tspan class="dots">{followers_dots}</tspan>'
        f'<tspan class="value">{followers_val}</tspan>'
        f"</text>"
    )
    y += step

    loc_str = f"{stats['loc']:,}"
    add_str = f"{stats['additions']:,}++"
    del_str = f"{stats['deletions']:,}--"
    loc_full_value = f"{loc_str} ( {add_str}, {del_str} )"
    loc_dots = build_dot_leader("Lines of Code on GitHub:", loc_full_value, LINE_WIDTH)
    right_lines.append(
        f'<text x="375" y="{y}" xml:space="preserve">'
        f'<tspan class="key">Lines of Code on GitHub:</tspan>'
        f'<tspan class="dots">{loc_dots}</tspan>'
        f'<tspan class="value">{loc_str} ( </tspan>'
        f'<tspan class="addColor">{add_str}</tspan>'
        f'<tspan class="value">, </tspan>'
        f'<tspan class="delColor">{del_str}</tspan>'
        f'<tspan class="value"> )</tspan>'
        f"</text>"
    )

    svg_height = max(532, y + 32)
    ascii_block = "\n    ".join(render_ascii_art())
    info_block = "\n    ".join(right_lines)

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="950" height="{svg_height}" viewBox="0 0 950 {svg_height}">
  <style>
    .bg {{
      fill: #161b22;
      stroke: #30363d;
      stroke-width: 1.5;
    }}
    text {{
      font-family: ui-monospace, SFMono-Regular, 'Cascadia Mono', 'Segoe UI Mono', Consolas, 'Liberation Mono', Menlo, monospace;
      font-size: 14.5px;
    }}
    .ascii {{
      font-size: 13px;
      fill: #c9d1d9;
    }}
    .header {{
      fill: #e6edf3;
      font-weight: 700;
    }}
    .key {{
      fill: #ffa657;
    }}
    .dots {{
      fill: #6e7681;
    }}
    .value {{
      fill: #c9d1d9;
    }}
    .addColor {{
      fill: #3fb950;
    }}
    .delColor {{
      fill: #f85149;
    }}
  </style>
  <rect class="bg" x="1" y="1" width="948" height="{svg_height - 2}" rx="10" />
  <g id="ascii-art">
    {ascii_block}
  </g>
  <g id="neofetch-info">
    {info_block}
  </g>
</svg>
"""


def main() -> int:
    username = PROFILE_CONFIG["username"]
    token = get_token()

    # Initial fallback seed matching public info visible before the first Actions run
    fallback_stats = {
        "created_at": "2025-01-01T00:00:00Z",
        "repos": 6,
        "contributed": 6,
        "stars": 6,
        "commits": 127,
        "followers": 0,
        "additions": 0,
        "deletions": 0,
        "loc": 0,
    }

    render_only = "--render-only" in sys.argv
    if render_only or not token:
        if not render_only:
            print(
                "No ACCESS_TOKEN or GITHUB_TOKEN set; rendering dark_mode.svg with fallback stats.",
                file=sys.stderr,
            )
        stats = fallback_stats
    else:
        stats = collect_github_stats(username, token)

    svg_content = render_svg(stats)
    SVG_PATH.write_text(svg_content, encoding="utf-8")
    print(f"Generated {SVG_PATH} for {username}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
