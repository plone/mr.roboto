import pickle
import re
import requests

COMMENT_URL_RE = re.compile(r"https://github.com/(.+)/pull/(\d+)#issuecomment-(\d+)")

PULL_REQUEST_URL_RE = re.compile(r"https://github.com/(.+/.+)/pull/(\d+)")


class GithubRateLimitError(RuntimeError):
    """GitHub throttled a direct HTTP request."""


def get_github(url, **kwargs):
    response = requests.get(url, **kwargs)
    if getattr(response, "status_code", None) == 429:
        raise GithubRateLimitError(
            f"GitHub returned 429 for {url}; "
            f"Retry-After={response.headers.get('Retry-After')}, "
            f"X-RateLimit-Reset={response.headers.get('X-RateLimit-Reset')}"
        )
    return response


def get_pickled_data(filename):
    return pickle.loads(open(filename, "br").read())


def plone_versions_targeted(repo, branch, request):
    sources = get_pickled_data(request.registry.settings["sources_file"])
    try:
        return sources[(repo, branch)]
    except KeyError:
        return []


def shorten_pull_request_url(url):
    """Turn https://github.com/plone/plone.app.registry/pull/20 into
    plone.app.registry#20

    This way log messages can be easier to parse visually.

    Fallback to returning the full URL if the shortening does not work.
    """
    re_result = PULL_REQUEST_URL_RE.match(url)
    if re_result:
        groups = re_result.groups()
        return f"{groups[0]}#{groups[1]}"
    return url


def shorten_comment_url(url):
    """Turn https://github.com/plone/plone.api/pull/402#commitcomment-29038192
    into
    plone.api#402-29038192

    This way log messages can be easier to parse visually.

    Fallback to returning the full URL if the shortening does not work.
    """
    re_result = COMMENT_URL_RE.match(url)
    if re_result:
        return "{}#{}-{}".format(*re_result.groups())
    return url


def get_info_from_commit(commit, repo, token):
    diff_url = f"https://api.github.com/repos/{repo}/commits/{commit['id']}"
    diff = get_github(
        diff_url,
        headers={
            "Accept": "application/vnd.github.diff",
            "Authorization": f"Bearer {token}",
        },
    ).content

    files = [f"A {f}" for f in commit["added"]]
    files.extend(f"M {f}" for f in commit["modified"])
    files.extend(f"D {f}" for f in commit["removed"])

    encoded_message = commit["message"].encode("ascii", "ignore").decode()
    short_commit_msg = encoded_message.split("\n")[0][:60]
    name = commit["committer"]["name"]
    email = commit["committer"]["email"]
    reply_to = f"{name} <{email}>"

    return {
        "diff": diff,
        "files": files,
        "short_commit_msg": short_commit_msg,
        "full_commit_msg": encoded_message,
        "reply_to": reply_to,
        "sha": commit["id"],
    }


def is_skip_commit_message(message):
    """Check if the commit message has a mark to CI skip mark"""
    if "[ci-skip]" in message:
        return True
    if "[ci skip]" in message:
        return True
    return False
