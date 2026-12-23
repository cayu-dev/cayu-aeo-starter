import { execFileSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import { expect, test } from "@playwright/test";

/** THE AGENT'S OWN. What the first page says before anything was asked, also at /answers. */
test("the first page explains how to get a first report", async ({ page }) => {
  await page.route("**/app/answers", (route) => route.fulfill({ json: state({}) }));
  await page.goto("/answers");
  await expect(page).toHaveURL(/\/$/);
  await expect(page.getByRole("heading", { level: 1, name: "What AI assistants say about you" })).toBeVisible();
  await expect(page.getByText("There is no report to show")).toBeVisible();
  await expect(page.getByRole("button", { name: "Ask now" })).toBeEnabled();
});

test("made-up answers say so, with what is wrong first", async ({ page }) => {
  const project = fileURLToPath(new URL("../..", import.meta.url));
  const script = "import json; from sample.report import sample_report; print(json.dumps(sample_report()))";
  const report = JSON.parse(execFileSync("uv", ["run", "--no-sync", "python", "-c", script], { cwd: project, encoding: "utf-8" }));
  let now = report;
  await page.route("**/app/answers", (route) => route.fulfill({ json: state({ report: now }) }));
  await page.goto("/");
  await expect(page.getByText("an example written by hand")).toBeVisible();
  const improve = page.getByRole("region", { name: "What to improve" });
  for (const said of [report.suggestions[0].title, report.suggestions[0].statements[0].quote]) await expect(improve.getByText(said).first()).toBeVisible();
  const agree = report.statements.filter((item: { verdict: string }) => item.verdict === "agrees").length;
  await expect(page.getByText(`your own words: ${agree} of ${report.statements.length}.`)).toBeVisible();
  await improve.getByText("The text that would be sent").first().click();
  await expect(improve.getByText("**Do**").first()).toBeVisible();

  // Nothing found, but not everything was looked at.
  now = { ...report, suggestions: [], gaps: ["OpenAI didn't answer."] };
  await page.reload();
  await expect(improve.getByText("Some things are not")).toBeVisible();
  await expect(improve.getByText("Nothing to suggest")).toBeHidden();
});

const UNSURE = "your request may have gone through";
const state = (more: object) => ({ report: null, asking: false, problem: null, last: null, ...more });

test("a lost answer to Ask now isn't called a failure, and clears once a pass has ended", async ({ page }) => {
  let now = state({});
  const asked: unknown[] = [];
  await page.route("**/app/answers", (route) => route.fulfill({ json: now }));
  await page.route("**/app/answers/ask", (route) => {
    asked.push(route.request().postDataJSON());
    return route.abort();
  });
  await page.goto("/answers");
  const ask = page.getByRole("button", { name: "Ask now" });
  await ask.click();
  await expect(page.getByText(UNSURE)).toBeVisible();
  await expect(ask).toBeDisabled();
  await page.getByRole("button", { name: "I checked the report" }).click();
  await expect(page.getByText(UNSURE)).toBeHidden();

  // The pass ends before the next look: the page reads again and shows it instead of the message.
  await page.route("**/app/answers/ask", (route) => {
    asked.push(route.request().postDataJSON());
    now = state({ last: "task_1", problem: "GitHub said no" });
    return route.abort();
  });
  await ask.click();
  await expect(page.getByText("Asking failed the last time: GitHub said no")).toBeVisible();
  await expect(page.getByText(UNSURE)).toBeHidden();
  await expect(ask).toBeEnabled();
  expect(asked).toEqual([{ after: null }, { after: null }]);
});

test("a refused Ask now says why and can be tried again", async ({ page }) => {
  await page.route("**/app/answers", (route) => route.fulfill({ json: state({}) }));
  await page.route("**/app/answers/ask", (route) => route.fulfill({ status: 409, json: { detail: "Nothing new was asked." } }));
  await page.goto("/answers");
  await page.getByRole("button", { name: "Ask now" }).click();
  await expect(page.getByText("Nothing new was asked.")).toBeVisible();
  await expect(page.getByRole("button", { name: "Ask now" })).toBeEnabled();
});
