# Bitbucket Cloud

Bitbucket has no official command line tool. Use a Bitbucket connector if one is set up; otherwise its REST API with `curl`.

- **Sign-in:** the user creates an API token with pull request scope and puts it in `BITBUCKET_TOKEN` (with their email in `BITBUCKET_USER`). Never ask for the token in chat or write it to a file.
- **Check first:** the PR template in `.bitbucket/` or the repository settings, if any, and that `curl -sf -u "$BITBUCKET_USER:$BITBUCKET_TOKEN" https://api.bitbucket.org/2.0/user` works.
- **Open:** push the branch, then POST to `https://api.bitbucket.org/2.0/repositories/<workspace>/<repo>/pullrequests` a JSON body with `title`, `description` (the text of `.flow/pr.md`), `source.branch.name`, `destination.branch.name` and `"draft": true`. Build the body with a script from the file, not by pasting text into the command. The guard asks before the call, since it changes what other people see.
- **Stacked:** set `destination.branch.name` to the branch of the PR below. Check it again after that one merges.
- **Checks:** `GET .../commit/<sha>/statuses` lists the build results for the head commit.
- **Comments:** `GET .../pullrequests/<id>/comments`.
- **Video or image:** Bitbucket has no upload in this API. Ask the user to drag the file into the PR. Never commit recordings.
- **Diagram:** check that a `mermaid` block renders in the PR preview; if it does not, describe the flow in a short list instead.
- **Data Center (self-hosted):** the API lives under `<server>/rest/api/1.0/projects/<key>/repos/<slug>/pull-requests` and has different fields; read the server's API docs before the first call.
