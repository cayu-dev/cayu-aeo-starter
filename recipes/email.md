# Send each report by email

Use it for people who don't open the page or Slack.

**Ask:** who gets it, from which address, and which mail service they have. Sending to a real address needs their yes.

The service has to let a program sign in to SMTP with a username and a password. Look that up in its current
documentation before you build this. Microsoft 365 is turning that sign-in off by default: an administrator can still turn
it on for an existing organization, and Microsoft plans to remove it altogether.

The code below works on port 587 (STARTTLS) and on no other. For a service that has only port 465, use
`smtplib.SMTP_SSL` with port 465 and the same `context`, and leave out `starttls`. The second test below then has to look at
that instead.

Tell them when the first one comes: at the next `SCHEDULE`. A pass by **Ask now** or `run.py` sends nothing, so that is
how to look at a real report first.

## Steps

1. In `configuration/aeo.py`, beside `SCHEDULE`:

   ```python
   # Who gets each report by email, from which address, through which server, and the page's address.
   EMAIL_TO = ("team@example.com",)
   EMAIL_FROM = "aeo@example.com"
   SMTP_HOST = "smtp.example.com"
   PAGE_URL = "http://127.0.0.1:8000"
   ```

2. Add `integrations/email_report.py`:

   ```python
   """Sends a report by email, at most once: a mail server can't be asked what it already sent."""

   from __future__ import annotations

   import asyncio
   import os
   import smtplib
   import ssl
   from email.message import EmailMessage
   from typing import Any

   from cayu.tasks import TaskStepStore, TaskStepUnresolved, task_steps

   from configuration.aeo import EMAIL_FROM, EMAIL_TO, PAGE_URL, SMTP_HOST
   from domain.report import summary


   def letter(report: dict[str, Any], missed: list[str]) -> EmailMessage:
       mail = EmailMessage()
       mail["Subject"] = f"What AI assistants say about {report['company']}"
       mail["From"], mail["To"] = EMAIL_FROM, ", ".join(EMAIL_TO)
       late = f"\nNot sent before: the reports of {', '.join(missed)}. What they suggested and still holds is above." if missed else ""
       mail.set_content(f"{summary(report)}{late}\n\nRead the report: {PAGE_URL}\n")
       return mail


   def send(mail: EmailMessage) -> None:
       with smtplib.SMTP(SMTP_HOST, 587, timeout=60) as server:
           # Without a context, Python accepts any certificate and would give the password to anyone in between.
           server.starttls(context=ssl.create_default_context())
           server.login(os.environ["SMTP_USERNAME"], os.environ["SMTP_PASSWORD"])
           if refused := server.send_message(mail):
               raise smtplib.SMTPException(f"{len(refused)} of {len(EMAIL_TO)} addresses were refused")


   async def email_report(steps: TaskStepStore, task_id: str, report: dict[str, Any], missed: list[str]) -> str | None:
       """Send it, and return why it may not have arrived, if so: the report is kept either way."""

       if not (os.environ.get("SMTP_USERNAME") and os.environ.get("SMTP_PASSWORD")):
           return "The report wasn't sent by email: the mail account isn't set."
       try:
           await task_steps(steps, task_id).act_once("email", lambda claim: asyncio.to_thread(send, letter(report, missed)))
       except TaskStepUnresolved:
           return "An earlier try to send this report by email was cut off, so it may not have arrived."
       except (OSError, smtplib.SMTPException) as error:
           return f"The report may not have been sent by email ({type(error).__name__})."
       return None
   ```

3. In `operations/passes.py`, import `email_report` and, in `handle_pass`, after `report = await run_pass(...)`
   and inside the same `else`:

   ```python
           missed = (await latest_report(app) or {}).get("not_emailed", [])
           if occurrence:  # A pass that someone asked for by hand is only on the page.
               problem = await email_report(app.task_step_store, task.id, report, missed)
               missed = [*missed, report["asked_at"][:10]] if problem else []
               report["notes"] += [problem] if problem else []
           report["not_emailed"] = missed
   ```

   One that fails shows on the page, and the next one says which report is missing. The text needs no model.

4. Add `SMTP_USERNAME=` and `SMTP_PASSWORD=` to `.env.example`. The person fills in `.env`.

## Test it without an account

In `tests/test_agent.py`, with `import ssl`, `from email.message import EmailMessage` and
`from integrations.email_report import email_report, send`:

```python
def test_a_report_is_emailed_at_most_once(company, monkeypatch, tmp_path):
    monkeypatch.setenv("SMTP_USERNAME", "someone")
    monkeypatch.setenv("SMTP_PASSWORD", "not-a-password")
    sent = []

    def send(mail):
        sent.append(mail)
        if len(sent) == 2:
            raise ConnectionError

    monkeypatch.setattr("integrations.email_report.send", send)
    # Steps are kept in the database, which the in-memory stores of the other tests don't have.
    monkeypatch.setattr("configuration.storage.LOCAL_DATABASE_PATH", tmp_path / "cayu.db")
    monkeypatch.delenv("CAYU_DATABASE_URL", raising=False)
    app, _, _ = build(session_store=None, task_store=None)

    async def exercise():
        async with app:
            await run_now(app)
            assert not sent  # Asked for by hand.
            monkeypatch.setattr("operations.passes.task_occurrence", lambda task: (PASS, task.created_at))
            first = await run_now(app)
            again = await email_report(app.task_step_store, first.id, first.result, [])  # As a restarted pass would.
            broken = await run_now(app)
            return again, broken, await email_report(app.task_step_store, broken.id, broken.result, [])

    again, broken, retried = asyncio.run(exercise())
    assert again is None and len(sent) == 2 and "Testco" in sent[0]["Subject"]
    assert len(broken.result["not_emailed"]) == 1  # A name of its own: a Slack post that succeeds doesn't clear it.
    assert any("may not have been sent" in note for note in broken.result["notes"]) and "may not have arrived" in retried


def test_the_mail_server_proves_who_it_is_before_it_gets_the_password(monkeypatch):
    monkeypatch.setenv("SMTP_USERNAME", "someone")
    monkeypatch.setenv("SMTP_PASSWORD", "not-a-password")
    did = []

    class Server:
        def __init__(self, *_, **__): ...
        def __enter__(self): return self
        def __exit__(self, *_): ...
        def login(self, *_): did.append("login")
        def send_message(self, mail): return {}

        def starttls(self, *, context=None):
            assert context.verify_mode is ssl.CERT_REQUIRED and context.check_hostname is True
            did.append("verified")

    monkeypatch.setattr("smtplib.SMTP", Server)
    send(EmailMessage())
    assert did == ["verified", "login"]
```

Add `SMTP_PASSWORD` to the names that `nothing_configured` in `tests/conftest.py` removes, so that no other test sends mail.

## Check with the real one

Send one to the person themselves first and look in the spam folder. On Cayu Cloud set both values as secrets
(`uv run cayu cloud env set --help`), and `PAGE_URL` to the agent's address there.
