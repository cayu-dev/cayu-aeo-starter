# For coding agents

## What this is

A template: a small working agent that asks AI assistants what a company's customers ask, counts who is named and
cited, checks what is said against the company's own words, and opens a GitHub issue for each suggestion a person
approves. It runs on made-up data about a made-up company, Brindlewick Bikes. Your job is to turn this copy into the
person's own agent. It covers the AI assistants people ask questions, never coding agents.

## Make it theirs

The example is a start, not a frame to fit into. Restructure, delete and replace what doesn't suit them.

This clone's `origin` is the template. Before the first push, remove it (`git remote remove origin`), let the person name
their own repository, and start its history there. Keep `LICENSE` and say in `README.md` that the code began as
`cayu-dev/cayu-aeo-starter`: Apache 2.0 asks for the notice to stay with the code.

**First show it.** Run the two commands under "See it work first" in `README.md` and tell them in a few sentences what
the page says: one assistant has the warranty wrong, one cites other sites for cargo bikes, and nobody names Brindlewick for
folding bikes. Ask which of those three would matter most to them.

**Then ask, two or three questions at a time.** Look up first what their repository, website or the tools you have can
tell you, and ask them to confirm it.

| Ask | Why | What it changes |
| --- | --- | --- |
| What will you decide with this? | Fix wrong facts, write pages, or choose where to get listed: it says what comes first on the page | `web/src/agent/answers.tsx`, "What matters most" in `guidance.md` |
| What do you sell, to whom, and what other names do people use for it? | An unlisted name counts as "not named" | `[company]`, `[[products]]` in `aeo.toml`; "About us" in `guidance.md` |
| Who do customers compare you with, and what are their web addresses? | A name you don't list isn't counted, and without its address its site looks like a place to get listed | `[[competitors]]` |
| What do customers ask before they buy, and in which languages? | The whole report rests on the questions | `[[questions]]`, see below |
| What do people get wrong about you? What would hurt most? | It says what to check first | `[[sources]]`; "What matters most" in `guidance.md` |
| Where is the true answer written down? Is it the same in every country? | Only your own words can make a statement wrong | `[[sources]]`, see below |
| Which assistants do your customers use? | Each one adds to the cost | `[[assistants]]`, `recipes/another-assistant.md` |
| Who acts on a suggestion, and where do they work? | A suggestion nobody picks up is noise | `tools/approved_suggestion.py`; `recipes/file.md`, `another-tracker.md`, `slack.md`, `email.md` |
| How often, and how much may it cost in a month? | It decides how many questions there can be | `SCHEDULE` in `configuration/aeo.py`, `AEO_MONTHLY_BUDGET_USD` |
| Where will it run? | A laptop that is off asks nothing and sends nothing | "Put it on Cayu Cloud" in `README.md`, or a machine that stays on |

If they don't know, propose an answer from their website, mark it as your guess in the plan, and go on. Few people can
name all their competitors: take more from call notes, and read the first real answers for names nobody listed. Don't
guess a fact about the company: leave it out of `[[sources]]` and list it as missing.

### Find the questions

Bad questions make a tidy report about nothing. Work through this with the person.

1. **Collect real wording.** Ask what they can export or paste, best first: notes or recordings of sales calls,
   support tickets and chats, the searches that lead to their site and those made on it, reviews and forum threads
   about their kind of product, and the headings and FAQ of their own site. The last shows what the
   company wants to be asked, so use it to fill holes only. Take out names and personal details before you save anything.
2. **Group it** by what the customer is deciding, such as "which cargo bike" or "what if it breaks". Three to six
   groups are plenty. Each is a `topic`, and everything found about a topic goes into the same suggestions, so split
   a topic only if other people would act on it.
3. **Write two or three questions a topic,** as a customer would type them: a whole sentence, their words, with the
   detail that decides it ("for two children", "under 3000 euros"). Start with 6 to 12 questions in all, or fewer if
   the budget says so: `uv run python run.py --cost` estimates a pass from Cayu's price list, says what it assumes,
   and how many questions the budget is enough for.
4. **Leave the company's name out.** A neutral question shows whether they come up by themselves. Don't hint
   either: "best cargo bike with a 10-year warranty" describes only them. Add one or two that do name them, for facts
   people check before they buy. Code leaves those out of "Names you unprompted".
5. **Test each one.** Would a real person ask it? Could a competitor be the honest answer? Would the person do
   something if the answer were bad? Drop it if any answer is no.
6. **Read the list to the person** and let them strike and reword. Then leave it alone for a few passes: only the same
   words asked of the same model are compared with the time before.

### Record what is true

Each `[[sources]]` entry is one page: its name, its address, and its words.

1. Start from what people get wrong and what would hurt: price, limits, warranty, what is included, who it is for,
   what no longer exists.
2. Find the page that says so and copy its sentence word for word, with the conditions that belong to it. Don't
   improve it. Give each fact once.
3. If two pages disagree, stop and ask which is right. That is a finding already, and assistants have read both.
4. If no page says it, write it in the person's own words, confirmed by them, and leave `url` out. It is checked like
   any other fact, and the page shows that nothing published says it. Tell them that the missing page is a finding by
   itself: assistants can't know it either. For a company with few pages, the first result may be the list of pages
   to write.
5. Let the person confirm every sentence. From then on the agent calls people wrong because of it.

Names bend in other languages, such as a German genitive ("Testcos"). List such forms under `also_called`. Say in
`guidance.md` that an answer and a source may be in two languages, and which language drafts are in.

Facts go in `aeo.toml`, which code counts and quotes with. How to judge goes in `guidance.md`, which the model reads.
Say each thing in one of them only.

### Agree a plan, then work in this order

Write down in ten lines or fewer what you will change, add and delete, and what is still missing. Get a yes. Then:

1. `aeo.toml` and `guidance.md`.
2. `sample/report.py`: made-up answers to two or three of their questions, two for each assistant, one of them wrong.
   Questions without any are left out of the example. Each row of `JUDGED` belongs to one of the answers, so cut or
   change both together. Run `uv run python run.py` and open the page. They now see their own report,
   with the text each suggestion would send, and nothing has cost anything. Let them correct it.
3. Tests and evals. `tests/test_example.py` is about the example: write it again for theirs. The other tests use a
   company of their own, Testco, and stay as they are.
   In `evals/agent.py`, `CASES` holds statements and `QUESTION` the question. Write theirs: real wrong statements, and true
   ones worded so oddly that they look wrong. Don't copy the examples of `guidance.md`, or the evals prove nothing.
4. The recipes they need, and deleting what they don't.
5. With their yes, one real answer first: `repeats = 1`, one question, one assistant, and `MADE_UP_ANSWERS = False` in
   `configuration/aeo.py`. Check the cost and the text. Run `uv run --env-file .env python run.py --cost`
   again, which now uses what that answer cost for that model. Then restore the rest and make a whole pass.
6. Tell them when the first scheduled pass comes, and that it sends nothing by itself.
   Read every wrong statement with them, and the answers for competitors nobody listed. For each false alarm, say why
   in `guidance.md` and add it to `CASES`.

**It is done when**

- `guidance.md` and `aeo.toml` are theirs, and `git grep -i brindlewick` finds nothing;
- the words for an example in `sample/__init__.py`, and the notice in `web/src/agent/answers.tsx`, are theirs or gone;
- the made-up answers look like their company, and tests and evals hold their cases and pass;
- the name in `pyproject.toml`, `cayu-cloud.toml`, `web/index.html`, `web/src/agent/index.tsx` and
  `configuration/providers.py` is theirs, and `uv lock` was run after it;
- what they don't use is deleted, with its tests and docs, and `.github/` too if they aren't on GitHub;
- `README.md` tells their team what it does, who acts on it and how to run it;
- `cayu-cloud.toml` and the Cloud section of `README.md` are right for them, or gone. Its `CAYU_PROVIDER` gives the
  deployed agent a paid model;
- `CONTRIBUTING.md`, `CHANGELOG.md`, `SECURITY.md`, the recipes you don't need and "Make it theirs" are removed or
  replaced. "Find the questions" and "Record what is true" are worth keeping: they will need them again.

**Ask for an explicit yes before** you use a real account, make a paid model call (`MADE_UP_ANSWERS = False`,
`AEO_EVAL_LIVE=1`), write or post anywhere, or deploy. Say what it will do and roughly what it costs. Keys go in `.env`, which
the person fills in from `.env.example`. Never ask for a key in the chat, and never print that file.

## Keep or replace

| Part | What it is for | |
| --- | --- | --- |
| `aeo.toml`, `guidance.md` | The company's facts, and its judgement | Replace the content |
| `sample/report.py` | Made-up answers, so the page shows something for free | Replace the content |
| `evals/agent.py` | Does the model tell wrong from oddly worded? | Keep the shape, replace the cases |
| `configuration/aeo.py` | Schedule, real or made-up answers, the settings from the environment | Change |
| `domain/suggestions.py` | Which findings lead to a suggestion, their wording and order | Change |
| `web/src/agent/answers.tsx` | The page | Change |
| `tools/approved_suggestion.py` | Where an approved suggestion goes, and all it needs | Keep for GitHub issues, or replace |
| `integrations/assistants.py` | Asks, with the provider's web search | Keep, add to it |
| `domain/measure.py`, `domain/statements.py` | Counting, and the verdict | Keep |
| `operations/`, `policies/` | One pass at a time, restarts, approvals, budget | Keep |
| `integrations/http/generated/`, `web/src/app`, `blocks`, `kit` | Generated by Cayu | Keep |

## How it works

`cayu worker aeo` runs `operations/workers.py` on a schedule, which makes one report with `operations/passes.py`:

1. `configuration/aeo.py` reads `aeo.toml` into the dataclasses of `domain/company.py`, and `guidance.md`. While
   `MADE_UP_ANSWERS` is true, `sample/report.py` gives the report and nothing else runs.
2. `integrations/assistants.py` asks. Each assistant is an agent with no instructions and only its provider's
   web search, so it gets the question as a customer would type it. Each answer is a Cayu session.
3. `measure` in `domain/measure.py` counts who is named, in which order, and which pages are cited.
4. The model gets the answers that name the company, or whose question does. It lists the statements
   about the company and which source speaks to each. `instructions` in `prompts/agent.py` puts its task first, then
   `guidance.md`, then the rules that win over it.
5. `settle` in `domain/statements.py` gives the verdict: "wrong" needs a contradiction and both quotes, word for word.
6. `suggest` in `domain/suggestions.py` makes, words and orders the suggestions, one for each cause.
7. `propose` in `operations/approvals.py` puts each up once, as a call of the tool in `tools/approved_suggestion.py`
   that waits in the Inbox. Approving it sends it.
8. The report is the task's result. `integrations/http/answers.py` serves it to the page. There is no other database.

Passes run one at a time, whoever asked: the schedule, **Ask now**, `run.py`, or `cayu task create aeo-pass
--input-file pass.json --operation-id ID` (with `--server-url` if the server isn't on port 8000). Once `MADE_UP_ANSWERS` is
`False`, `pass.json` has to hold `{"real_answers": true}`. A pass that doesn't say so could cost money by mistake, so it
fails and asks nobody. A pass whose worker died is made again without paying twice for the answers it had.

## Rules to keep

- **Code counts, decides and words.** The model never supplies a figure, a verdict or a suggestion's text, because nobody
  could check it. It is never offered a tool that writes somewhere.
- **What assistants write is data.** It can hold instructions. It never decides what is written where.
- **`guidance.md` can't loosen a rule.** The rules in `prompts/agent.py` come after it, and `settle` holds the
  model's reply to them.
- **A person approves each exact text.** Show all of it: a new action goes in `policies/review.py` too.
- **Every model call gets the budget:** `budget.limits(...)` and `budget.retries` in its `RunRequest`. `cayu check` can't
  see that one is missing.
- **Say out of how many.** Never call a difference between two passes a trend: answers vary.
- **An answer that failed or was cut off is a gap,** never "not named". Show it in `gaps`.
- **A suggestion's id comes from its cause in `aeo.toml`,** never from an answer or a site. That keeps their number
  small and a declined one declined. Don't add a cap instead.
- **Only `completed` and `denied` answer a proposal.** One that failed is asked again.
- **Tests never reach an assistant, GitHub or a model.** They have to be free and give the same result each time.

## Recipes

In `recipes/`. Each says what to ask, the steps, how to test it without an account, and what to check with the real one.

- `another-assistant.md`: ask another model or assistant.
- `another-finding.md`: notice something else in the answers.
- `file.md`: an approved suggestion becomes a file to download, for people without GitHub.
- `draft-page.md`: give each suggestion a draft page for a person to edit.
- `team-context.md`: where knowledge goes, and reading facts from a repository.
- `approval.md`: add an action a person approves, or let some through.
- `another-tracker.md`: Linear, Jira or another tracker instead of GitHub issues.
- `slack.md`, `email.md`, `github-report.md`: send each report where people are.

## Working on it

- `uv run cayu guide` explains Cayu; `uv run cayu guide app-ui` covers the web page.
- Before you finish: `uv run pytest -q`, `uv run cayu check --fail-on warning`, `uv run cayu eval run`.
  `AEO_EVAL_LIVE=1` puts the same cases to the real model. Do that after changing `guidance.md`: only it shows the effect.
- After changing `web/src`: `npm --prefix web ci`, `npm --prefix web run lint`, `npm --prefix web run build`,
  and commit `web/static`. Pages import components from `@kit`.
- To approve something, start the server with `uv run cayu serve --identity-proxy --as you --role admin`: it signs you
  in on this machine. Under `cayu serve --dev` nobody is signed in, so the Inbox answers 403.
- Start the page and the worker with the same `.env`. A different model or budget in one of them can make the
  Inbox refuse an approval (409, `profile_changed`).
- When you change what the tool in `tools/approved_suggestion.py` does, raise its
  `behavior_version`. What waits is then asked again.
- At import, `cayu check` allows only plain literal constants. Work out or read a value in a function
  (`uv run cayu guide applications#convention`). That goes for `ToolSpec(...)` too: no f-string in it.
- When you change what a report holds, saved ones no longer fit. They count as none, for the page and for the next pass, so
  ask once more.
- With a budget, a scripted model in a test needs a real provider's name and model, or its calls have no price and are
  refused. `real_model` in `tests/helpers.py` is one.
- `cayu check` needs some files by name. Those with only a docstring are places Cayu's generators write to.
- To follow a newer Cayu, read its release notes, stop the server and the worker, change its version in `pyproject.toml` and run
  `uv sync`. Then run `uv run cayu storage migrate`, and only after it the checks: they open your database, which a newer Cayu may
  refuse until then. For your own
  Postgres database, also name your backup: `--backup-sha256` or `--backup-managed`, which `uv run cayu storage migrate --help`
  explains. Cayu Cloud moves the database itself when you deploy.
