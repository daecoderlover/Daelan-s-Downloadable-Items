import os
import subprocess
import xml.etree.ElementTree as ET
import urllib.request
import json

REPO = os.environ["GITHUB_REPOSITORY"]
OWNER, REPO_NAME = REPO.split("/")
TOKEN = os.environ["GH_TOKEN"]
EVENT_NAME = os.environ["EVENT_NAME"]
BRANCH = os.environ["TARGET_BRANCH"]
WF_NAME = os.environ.get("WF_NAME", "Manual")
WF_STATUS = os.environ.get("WF_STATUS", "success")
RUN_URL = os.environ.get("RUN_URL", "")

CONFIG_PATH = os.path.join(os.path.dirname(__file__), "config.xml")


def wf_matches(rule_wf, wf_name):
    """Match a config.xml workflow rule against the real GitHub Actions run name.

    Exact names drift (e.g. config says "CodeQL", run name is "CodeQL Advanced"),
    so fall back to case-insensitive substring matching; "any" matches everything.
    """
    rule_wf = (rule_wf or "any").strip()
    if rule_wf in ("any", "*", ""):
        return True
    wf_name = (wf_name or "").strip().lower()
    rule = rule_wf.lower()
    return rule in wf_name or wf_name.startswith(rule)


def check_graphql(res):
    if isinstance(res, dict) and res.get("errors"):
        raise RuntimeError("GraphQL error(s): " + "; ".join(e.get("message", "unknown") for e in res["errors"]))


def gh_api(endpoint, method="GET", data=None):
    url = "https://api." + "github.com" + endpoint if endpoint.startswith("/") else endpoint
    req = urllib.request.Request(url, method=method)
    req.add_header("Authorization", f"token {TOKEN}")
    req.add_header("Accept", "application/vnd.github+json")
    req.add_header("User-Agent", "daelan-bot")
    if data:
        req.add_header("Content-Type", "application/json")
        req.data = json.dumps(data).encode("utf-8")
    try:
        with urllib.request.urlopen(req) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        err_body = e.read().decode("utf-8")
        print(f"GITHUB API ERROR {e.code} on {url}: {err_body}")
        raise


def get_codeql_details():
    try:
        alerts = gh_api(f"/repos/{REPO}/code-scanning/alerts?state=open&per_page=5")
        if not alerts:
            return "Workflow failed (check syntax or build logs)."
        lines = []
        for a in alerts:
            rule = a.get("rule", {}).get("description", "Security/Syntax issue")
            path = a.get("most_recent_instance", {}).get("location", {}).get("path", "unknown file")
            lines.append(f"`{path}`: {rule}")
        return "; ".join(lines)
    except Exception:
        return "Syntax error or dangerous code flagged during CodeQL scan."


def post_issue(issue_num, body):
    num_str = str(issue_num).strip().lower()

    if num_str in ("", "0", "auto"):
        title = f"🤖 daelan-bot: {WF_NAME} ({WF_STATUS})" if WF_NAME != "Manual" else f"🤖 daelan-bot Announcement ({BRANCH})"
        res = gh_api(f"/repos/{REPO}/issues", method="POST", data={
            "title": title,
            "body": body
        })
        print(f"Created brand-new Issue #{res['number']}")
    else:
        gh_api(f"/repos/{REPO}/issues/{num_str}/comments", method="POST", data={"body": body})
        print(f"Commented on Issue #{num_str}")


def post_discussion(disc_num, body):
    num_str = str(disc_num).strip().lower()

    if num_str in ("", "0", "auto"):
        query_repo = """
        query($owner: String!, $repo: String!) {
          repository(owner: $owner, name: $repo) {
            id
            discussionCategories(first: 1) {
              nodes { id }
            }
          }
        }
        """
        res = gh_api("/graphql", method="POST", data={
            "query": query_repo,
            "variables": {"owner": OWNER, "repo": REPO_NAME}
        })
        check_graphql(res)
        repo_data = res["data"]["repository"]
        repo_id = repo_data["id"]
        cat_id = next(iter(repo_data["discussionCategories"]["nodes"]))["id"]
        title = f"📦 {WF_NAME} — {BRANCH}" if WF_NAME != "Manual" else f"📢 daelan-bot Update ({BRANCH})"

        create_mut = """
        mutation($repoId: ID!, $catId: ID!, $title: String!, $body: String!) {
          createDiscussion(input: {repositoryId: $repoId, categoryId: $catId, title: $title, body: $body}) {
            discussion { id number }
          }
        }
        """
        created = gh_api("/graphql", method="POST", data={
            "query": create_mut,
            "variables": {
                "repoId": repo_id,
                "catId": cat_id,
                "title": title,
                "body": body
            }
        })
        check_graphql(created)
        new_d = created["data"]["createDiscussion"]["discussion"]
        print(f"Created brand-new Discussion #{new_d['number']}")
    else:
        query_id = """
        query($owner: String!, $repo: String!, $num: Int!) {
          repository(owner: $owner, name: $repo) {
            discussion(number: $num) { id }
          }
        }
        """
        res = gh_api("/graphql", method="POST", data={
            "query": query_id,
            "variables": {"owner": OWNER, "repo": REPO_NAME, "num": int(num_str)}
        })
        check_graphql(res)
        disc_id = res["data"]["repository"]["discussion"]["id"]

        mutation = """
        mutation($id: ID!, $body: String!) {
          addDiscussionComment(input: {discussionId: $id, body: $body}) {
            comment { id }
          }
        }
        """
        gh_api("/graphql", method="POST", data={
            "query": mutation,
            "variables": {"id": disc_id, "body": body}
        })
        print(f"Commented on Discussion #{num_str}")


def execute_action(target_type, number, branch, raw_msg, attach_file):
    details = get_codeql_details() if "codeql" in WF_NAME.lower() else f"Status: {WF_STATUS}"
    body = (
        raw_msg.strip()
        .replace("{branch}", branch)
        .replace("{workflow}", WF_NAME)
        .replace("{status}", WF_STATUS)
        .replace("{run_url}", RUN_URL)
        .replace("{details}", details)
    )

    if attach_file.strip():
        file_url = f"https://github.com/{REPO}/blob/{branch}/{attach_file.strip()}"
        body += f"\n\n📎 **Attached File:** [`{attach_file.strip()}`]({file_url})"

    if target_type == "Issues":
        post_issue(number, body)
    elif target_type == "Discussions":
        post_discussion(number, body)
    elif target_type == "Compare Branches":
        compare_url = f"https://github.com/{REPO}/compare/main...{branch}"
        full_msg = f"{body}\n\n🔀 **Compare Branches:** [main ↔ {branch}]({compare_url})"
        post_discussion(number, full_msg)


def save_to_xml(branch, target_type, number, message, attach_file):
    tree = ET.parse(CONFIG_PATH)
    root = tree.getroot()
    rule = ET.SubElement(root, "rule", id=f"custom-{os.environ.get('GITHUB_RUN_NUMBER', '1')}", workflow="any", status="any")
    ET.SubElement(rule, "branch").text = branch
    ET.SubElement(rule, "type").text = target_type
    ET.SubElement(rule, "number").text = str(number)
    ET.SubElement(rule, "attach_file").text = attach_file
    ET.SubElement(rule, "message").text = message
    ET.indent(tree, space="    ")
    tree.write(CONFIG_PATH, encoding="utf-8", xml_declaration=True)


def main():
    if EVENT_NAME == "workflow_dispatch":
        target_type = os.environ["INPUT_TYPE"]
        number = os.environ["INPUT_NUMBER"]
        message = os.environ["INPUT_MESSAGE"]
        attach_file = os.environ["INPUT_ATTACH"]
        save_flag = os.environ["INPUT_SAVE"]

        if save_flag == "true":
            save_to_xml(BRANCH, target_type, number, message, attach_file)

        execute_action(target_type, number, BRANCH, message, attach_file)
    else:
        tree = ET.parse(CONFIG_PATH)
        for rule in tree.getroot().findall("rule"):
            r_wf = rule.attrib.get("workflow", "any")
            r_status = rule.attrib.get("status", "any")
            r_branch = (rule.findtext("branch") or "all").strip()

            if not wf_matches(r_wf, WF_NAME):
                continue
            if r_status not in ("any", WF_STATUS):
                continue
            if r_branch not in ("all", BRANCH):
                continue

            # CodeQL runs on every push: a clean scan must not spam a new Discussion.
            # Only failures are reported, and they go to Issues via the codeql-alert rule.
            if WF_STATUS == "success" and "codeql" in WF_NAME.lower() and r_wf == "any":
                print(f"Skipping success announcement for noisy workflow: {WF_NAME}")
                continue

            execute_action(
                rule.findtext("type").strip(),
                rule.findtext("number").strip(),
                BRANCH,
                rule.findtext("message") or "",
                rule.findtext("attach_file") or ""
            )


if __name__ == "__main__":
    main()
