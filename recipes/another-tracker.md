# Send approved suggestions to another tracker

Use it when the work isn't tracked in GitHub issues but in Linear, Jira, Asana or the like.

**Ask:** which project the suggestions go to, who looks at it, which fields a new item needs, and whether an
API key limited to that project can be made.

## Steps

1. Read the tracker's current API documentation for two calls: create an item, and find one by text. The second is
   what keeps a repeat from making a duplicate.
2. In `configuration/aeo.py`, replace `github_repository` with a constant for the project, such as
   `TRACKER_PROJECT = "WEB"`, and take `github_repository()` out of `app.py`. In `.env.example`, replace
   `AEO_GITHUB_REPOSITORY` and `GITHUB_TOKEN` with the tracker's key.
3. Change `tools/approved_suggestion.py`. Nothing else knows where suggestions go. Keep the names that its first lines
   list:
   - `TOOL` is a tool whose `run` looks for an item that holds `aeo:<suggestion_id>`, creates one with that text at the
     end if there is none, and returns `ToolResult(content=..., structured={"url": ...})`. The page links to `url`.
     When the tracker refuses, return `is_error=True` with its reason. The person is then asked again.
   - If the tracker can't be searched right after a write, declare `ToolEffect.EXTERNAL` instead of
     `ToolEffect.IDEMPOTENT`. An item that may or may not exist is then not made again by itself.
   - Give the tool a name of its own, in `name` and in `execution_profile_identity`. What waits from the old tool is
     then asked again.
   - `repository` becomes the project, in the `input_schema`, in `SHOWN` and in `arguments`.
   - `problem` makes one cheap read with the key and returns what is wrong, or `None`. Without it, people are asked
     to approve what can't be done.
   - `connect` does nothing if you use a key: Cayu Cloud then gets the key as a secret.
   - `WHAT_HAPPENS` is what the page says. Name the tracker.
   - `suggestion_text` writes Markdown. Convert it in `text` if the tracker wants another format, and cut it
     there if the tracker has a limit, so that the person approves what is sent. Keep `plain_text`,
     which stops an assistant's words from mentioning someone.

## Test it without an account

The tests in `tests/test_approvals.py` hold for any tracker: nothing before a yes, one item after it, none after a no,
asked again when it failed. In `tests/conftest.py`, take out the line of the `sent` fixture that names
`github_repository`, and add the tracker's key to the names that `nothing_configured` removes.

Replace `tests/test_approved_suggestion.py`: give the tool a small fake that keeps items in a list, run it twice for one
suggestion, and see one item. Test what `problem` says without a key and when the tracker refuses it.

In `tests/test_agent.py`, `test_a_setting_that_makes_no_sense_is_refused` has a case for the GitHub repository. Take it out.

## Check with the real one

In a test project, approve one suggestion and see the item. Run the tool for the same suggestion again and see
that there is still one.
