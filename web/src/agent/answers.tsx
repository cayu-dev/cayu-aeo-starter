import * as React from "react";
import { queryOptions, useQuery, useQueryClient } from "@tanstack/react-query";
import { Navigate } from "react-router";
import { z } from "zod";
import { type Requester, isApiError, queryContentProps, watchInterval } from "@kit/data";
import { ChartIcon } from "@kit/icons";
import { AppPageHeader, AppPageSection, AppPageTitle } from "@kit/layouts/app";
import { AsyncContent, useAction } from "@kit/patterns";
import {
  Alert,
  Button,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
  defineStatuses,
} from "@kit/ui";
import type { AppArea } from "../app/area";
import { useAreaApi, useWhoami } from "../app/services";

const counted = z.object({ name: z.string(), answers: z.number() });
const answer = z.object({ text: z.string(), citations: z.array(z.string()), problem: z.string().nullable() });
const cell = z.object({
  question: z.string(),
  assistant: z.string(),
  names_us: z.boolean(),
  asked: z.number(),
  answered: z.number(),
  mentioned: z.number(),
  positions: z.array(z.number()),
  cited_us: z.number(),
  searched: z.number(),
  competitors: z.array(counted),
  own_pages: z.array(counted),
  other_sites: z.array(counted),
  before: z.object({ asked_at: z.string(), answered: z.number(), mentioned: z.number(), cited_us: z.number() }).nullable(),
  changed: z.boolean(),
  answers: z.array(answer),
});
const statement = z.object({
  verdict: z.enum(["wrong", "agrees", "not checked"]),
  question: z.string(),
  assistant: z.string(),
  quote: z.string(),
  source: z.string().nullable(),
  source_quote: z.string().nullable(),
  source_url: z.string().nullable(),
});
const suggestion = z.object({
  id: z.string(),
  title: z.string(),
  why: z.string(),
  do: z.string(),
  questions: z.array(z.object({ ask: z.string(), detail: z.string() })),
  // The wrong statements it would correct.
  statements: z.array(statement),
  sites: z.array(z.object({ name: z.string(), questions: z.number() })),
  // What would be sent, while nobody is asked about it. The Inbox shows it once someone is.
  text: z.string().nullable(),
  proposal: z.object({ status: z.string(), reason: z.string().nullable(), url: z.string().nullable() }).nullable(),
});
const answers = z.object({
  report: z
    .object({
      company: z.string(),
      asked_at: z.string(),
      repeats: z.number(),
      sample: z.boolean(),
      assistants: z.array(
        z.object({
          name: z.string(),
          model: z.string(),
          answered: z.number(),
          // Answers to questions that don't name the company, and how many of those name it.
          unprompted: z.number(),
          mentioned: z.number(),
          cited_us: z.number(),
        }),
      ),
      cells: z.array(cell),
      statements: z.array(statement),
      not_about_us: z.number(),
      sites: z.array(z.object({ name: z.string(), answers: z.number(), competitor: z.string().nullable() })),
      suggestions: z.array(suggestion),
      gaps: z.array(z.string()),
      notes: z.array(z.string()),
      approving: z.string(),
    })
    .nullable(),
  asking: z.boolean(),
  last: z.string().nullable(),
  problem: z.string().nullable(),
});
type Answers = z.infer<typeof answers>;
type Report = NonNullable<Answers["report"]>;
type Cell = Report["cells"][number];

function answersApi(request: Requester) {
  return {
    read: (signal?: AbortSignal) => request("answers", { signal, schema: answers }),
    ask: (after: string | null) => request("answers/ask", { method: "POST", body: { after } }),
  };
}

const decisions = defineStatuses<string>({
  pending_approval: { label: "Waiting for you", tone: "waiting" },
  unsettled: { label: "Approved, being sent", tone: "waiting" },
  completed: { label: "Approved", tone: "success" },
  denied: { label: "Declined", tone: "neutral" },
  failed: { label: "It couldn't be sent. You are asked again the next time", tone: "danger" },
  expired: { label: "Not answered in time. You are asked again the next time", tone: "neutral" },
  closed: { label: "Withdrawn. You are asked again the next time", tone: "neutral" },
  not_asked: { label: "Not put to you yet. You are asked the next time", tone: "neutral" },
  blocked: { label: "Couldn't be put to you. You are asked again the next time", tone: "danger" },
});

/** THE AGENT'S OWN. The first page: what assistants say about the company, from `GET /app/answers`. */
export const answersArea: AppArea = {
  id: "answers",
  label: "Answers",
  icon: ChartIcon,
  path: "/",
  routes: () => [
    { index: true, Component: AnswersPage },
    { path: "answers", element: <Navigate to="/" replace /> },
  ],
};

function AnswersPage() {
  const api = useAreaApi(answersApi);
  const query = useQuery(queryOptions({ queryKey: ["answers"], queryFn: ({ signal }) => api.read(signal), refetchInterval: watchInterval<Answers>() }));
  const { mayChange } = useWhoami();
  const queryClient = useQueryClient();
  const ask = useAction();
  const data = query.data;
  const [askedAfter, setAskedAfter] = React.useState<string | null>(null);
  const askNow = (after: string | null) =>
    ask.run(async () => {
      setAskedAfter(after);
      try {
        await api.ask(after);
      } catch (error) {
        void queryClient.invalidateQueries({ queryKey: ["answers"] });
        // Without an answer the pass may be queued, or even finished, so the person looks before asking again.
        if (!isApiError(error) || error.kind === "unknown-outcome")
          return {
            status: "error",
            retryable: false,
            message: "No answer came back, so your request may have gone through. Check the report below before you ask again.",
          };
        return { status: "error", retryable: true, message: error.message };
      }
      await queryClient.invalidateQueries({ queryKey: ["answers"] });
      return { status: "success" };
    });
  // A pass that is running, or that ended since, settles what happened to a request nobody answered.
  const { blocked, acknowledge } = ask;
  const settled = data !== undefined && (data.asking || data.last !== askedAfter);
  React.useEffect(() => {
    if (blocked && settled) acknowledge();
  }, [blocked, settled, acknowledge]);
  return (
    <div className="flex flex-col gap-page-section" data-origin="own">
      <AppPageHeader
        description={data?.report ? `Asked on ${date(data.report.asked_at)}, each question ${times(data.report.repeats)}.` : undefined}
        actions={
          mayChange ? (
            <Button variant="outline" disabled={ask.busy || ask.blocked || !data || data.asking} onClick={() => data && void askNow(data.last)}>
              {data?.asking ? "Asking…" : "Ask now"}
            </Button>
          ) : undefined
        }
      >
        <AppPageTitle>What AI assistants say about {data?.report?.company ?? "you"}</AppPageTitle>
      </AppPageHeader>
      {ask.result?.status === "error" ? <Alert variant={ask.blocked ? "warning" : "destructive"}>{ask.result.message}</Alert> : null}
      {ask.blocked ? (
        <Button variant="outline" className="self-start" onClick={ask.acknowledge}>
          I checked the report
        </Button>
      ) : null}
      {data?.problem ? <Alert variant="destructive">Asking failed the last time: {data.problem}</Alert> : null}
      <AsyncContent
        {...queryContentProps(query, "Couldn't load the answers.")}
        {...(data && !data.report && !query.isError ? { state: "empty" as const } : {})}
        emptyTitle="There is no report to show"
        emptyDescription="Start the worker as the README says, then choose Ask now. A report from before the agent's code was changed may not show here: ask once more."
      >
        {data?.report ? <ReportView report={data.report} /> : null}
      </AsyncContent>
    </div>
  );
}

function ReportView({ report }: { report: Report }) {
  const unchecked = report.statements.filter((item) => item.verdict === "not checked");
  const answered = report.assistants.reduce((all, item) => all + item.answered, 0);
  const agrees = report.statements.filter((item) => item.verdict === "agrees").length;
  const questions = [...new Set(report.cells.map((item) => item.question))];
  return (
    <div className="flex flex-col gap-page-section">
      {report.sample ? (
        <Alert>
          This agent asks AI assistants what your customers ask, compares the answers with what you say is true, and suggests what to fix. Everything below is
          an example written by hand: no assistant was asked. To make it yours, paste the prompt in the README into your coding agent.
        </Alert>
      ) : null}
      {report.gaps.length ? <Alert variant="warning">Some things are not known: {report.gaps.join(" ")}</Alert> : null}
      {report.notes.map((note) => (
        <Alert key={note}>{note}</Alert>
      ))}
      <AppPageSection title="What to improve" description={report.approving}>
        {report.suggestions.length ? (
          report.suggestions.map((item) => <SuggestionCard key={item.id} item={item} />)
        ) : (
          <p>{report.gaps.length ? "Nothing in what is known. Some things are not: see above." : "Nothing to suggest."}</p>
        )}
      </AppPageSection>
      <AppPageSection
        title="How often you come up"
        description="Answers vary, so a difference from the last time can be chance. A person asking in an assistant's own app can also get another answer."
      >
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Assistant</TableHead>
              <TableHead className="text-right whitespace-normal">Names you unprompted</TableHead>
              <TableHead className="text-right whitespace-normal">Cites your pages</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {report.assistants.map((item) => (
              <TableRow key={item.name}>
                <TableCell className="whitespace-normal">
                  {item.name} <span className="text-muted-foreground">{item.model}</span>
                </TableCell>
                <TableCell className="text-right tabular-nums">{outOf(item.mentioned, item.unprompted)}</TableCell>
                <TableCell className="text-right tabular-nums">{outOf(item.cited_us, item.answered)}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
        <p className="text-sm text-muted-foreground">Unprompted: in answers to questions that don't name you.</p>
      </AppPageSection>
      <AppPageSection
        title="Sites assistants cite"
        description="In answers to questions that don't name you, by number of answers. Being listed there may get you named. Whether it does, nobody can tell from this."
      >
        {report.sites.length ? <Sites sites={report.sites} answered={report.assistants.reduce((all, item) => all + item.unprompted, 0)} /> : <p>None.</p>}
      </AppPageSection>
      <AppPageSection title="What was right, and what wasn't checked">
        <p className="text-sm">
          Statements that agree with your own words: {report.statements.length ? `${agrees} of ${report.statements.length}` : "Not known"}. Answers that say
          nothing about you, so there was nothing to check: {answered ? `${report.not_about_us} of ${answered}` : "Not known"}.
        </p>
        {unchecked.length ? (
          <details className="text-sm">
            <summary className="cursor-pointer text-muted-foreground">
              {unchecked.length} of {report.statements.length} statements not checked, because nothing you say covers it
            </summary>
            <ul className="list-disc pt-2 pl-5">
              {numbered(unchecked).map(({ item, number }) => (
                <li key={number} className="break-words">
                  {item.assistant}: “{item.quote}”
                </li>
              ))}
            </ul>
          </details>
        ) : null}
      </AppPageSection>
      <AppPageSection title="Question by question" description="In brackets: in how many of the answers. A count that changed has the last one beside it.">
        {questions.map((question) => (
          <QuestionCard key={question} question={question} cells={report.cells.filter((item) => item.question === question)} />
        ))}
      </AppPageSection>
    </div>
  );
}

function SuggestionCard({ item }: { item: Report["suggestions"][number] }) {
  return (
    <Card>
      <CardHeader>
        <CardTitle className="break-words">{item.title}</CardTitle>
        <CardDescription>{item.why}</CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-3 text-sm">
        {numbered(item.statements).map(({ item: wrong, number }) => (
          <WrongStatement key={number} item={wrong} />
        ))}
        <p>{item.do}</p>
        <div>
          <p className="font-medium">Questions it would affect</p>
          <ul className="list-disc pl-5">
            {item.questions.map((question) => (
              <li key={question.ask} className="break-words">
                {question.ask} <span className="text-muted-foreground">{question.detail}</span>
              </li>
            ))}
          </ul>
        </div>
        {item.sites.length ? (
          <details>
            <summary className="cursor-pointer text-muted-foreground">Cited in these answers</summary>
            <ul className="list-disc pt-2 pl-5">
              {item.sites.map((site) => (
                <li key={site.name} className="break-words">
                  {site.name}, in {site.questions} of {item.questions.length} {item.questions.length === 1 ? "question" : "questions"}
                </li>
              ))}
            </ul>
          </details>
        ) : null}
        {item.text ? (
          <details>
            <summary className="cursor-pointer text-muted-foreground">The text that would be sent</summary>
            <p className="pt-2 break-words whitespace-pre-line">{item.text}</p>
          </details>
        ) : null}
        {item.proposal ? (
          <div className="flex flex-wrap items-center gap-3">
            <decisions.Badge status={item.proposal.status} />
            {item.proposal.status === "pending_approval" ? (
              <a className="underline underline-offset-4" href="/cayu/inbox">
                Approve or decline in the Inbox
              </a>
            ) : null}
            {item.proposal.url ? (
              <a className="underline underline-offset-4" href={item.proposal.url} target="_blank" rel="noreferrer">
                Open it
              </a>
            ) : null}
            {item.proposal.reason ? <span className="text-muted-foreground">{item.proposal.reason}</span> : null}
          </div>
        ) : null}
      </CardContent>
    </Card>
  );
}

const FIRST = 10;

function Sites({ sites, answered }: { sites: Report["sites"]; answered: number }) {
  const list = (some: Report["sites"]) => (
    <ul className="list-disc pl-5 text-sm">
      {some.map((site) => (
        <li key={site.name} className="break-words">
          {site.name}, in {site.answers} of {answered} answers
          {site.competitor ? <span className="text-muted-foreground"> (the site of {site.competitor})</span> : null}
        </li>
      ))}
    </ul>
  );
  return (
    <>
      {list(sites.slice(0, FIRST))}
      {sites.length > FIRST ? (
        <details className="text-sm">
          <summary className="cursor-pointer text-muted-foreground">The other {sites.length - FIRST}</summary>
          {list(sites.slice(FIRST))}
        </details>
      ) : null}
    </>
  );
}

function WrongStatement({ item }: { item: Report["statements"][number] }) {
  return (
    <div className="grid gap-3 border-l-2 pl-3 sm:grid-cols-2">
      <figure className="flex flex-col gap-1">
        <figcaption className="text-muted-foreground">{item.assistant} said</figcaption>
        <blockquote className="break-words">“{item.quote}”</blockquote>
      </figure>
      <figure className="flex flex-col gap-1">
        <figcaption className="text-muted-foreground">
          You say ({item.source_url ? <Link href={item.source_url}>{item.source}</Link> : `${item.source}, on no page of yours yet`})
        </figcaption>
        <blockquote className="break-words">“{item.source_quote}”</blockquote>
      </figure>
    </div>
  );
}

function QuestionCard({ question, cells }: { question: string; cells: Cell[] }) {
  return (
    <Card>
      <CardHeader>
        <CardTitle className="break-words">{question}</CardTitle>
      </CardHeader>
      <CardContent className="grid gap-6 text-sm lg:grid-cols-2">
        {cells.map((item) => (
          <div key={item.assistant} className="flex min-w-0 flex-col gap-3">
            <p className="font-medium">{item.assistant}</p>
            <Facts item={item} />
            <details>
              <summary className="cursor-pointer text-muted-foreground">Read the answers</summary>
              <ol className="flex flex-col gap-4 pt-2">
                {numbered(item.answers).map(({ item: each, number }) => (
                  <li key={number} className="flex flex-col gap-1">
                    {each.problem ? <p className="text-muted-foreground">Not counted: {each.problem}</p> : null}
                    <p className="break-words whitespace-pre-line">{each.text}</p>
                    {each.citations.map((url) => (
                      <Link key={url} href={url}>
                        {url}
                      </Link>
                    ))}
                  </li>
                ))}
              </ol>
            </details>
          </div>
        ))}
      </CardContent>
    </Card>
  );
}

function Facts({ item }: { item: Cell }) {
  const { before } = item;
  const last = (count: number) => (before && item.changed ? ` (on ${date(before.asked_at)}: ${count} of ${before.answered})` : "");
  // Without an answer nothing is known, which is not the same as not being named.
  const known = (value: string) => (item.answered ? value : "Not known");
  const list = (items: { name: string; answers: number }[]) =>
    known(items.map((each) => `${each.name} (${each.answers} of ${item.answered})`).join(", ") || "None");
  const facts = [
    ["Answered", `${item.answered} of ${item.asked}, ${item.searched} of them after a web search`],
    // A question that names the company says nothing about whether it comes up by itself.
    ...(item.names_us ? [] : [["Names you", `${known(`${item.mentioned} of ${item.answered}`)}${last(before?.mentioned ?? 0)}`]]),
    ...(item.positions.length && !item.names_us ? [["Your place", `${item.positions.map(ordinal).join(", ")} of the companies named`]] : []),
    ["Cites you", `${known(`${item.cited_us} of ${item.answered}`)}${last(before?.cited_us ?? 0)}`],
    ...(item.own_pages.length ? [["Your pages", list(item.own_pages)]] : []),
    ["Competitors", list(item.competitors)],
    ["Other sites", list(item.other_sites)],
  ];
  return (
    <dl className="grid grid-cols-[max-content_minmax(0,1fr)] gap-x-4 gap-y-1">
      {facts.map(([name, value]) => (
        <div key={name} className="contents">
          <dt className="text-muted-foreground">{name}</dt>
          <dd className="break-words">{value}</dd>
        </div>
      ))}
    </dl>
  );
}

/** Addresses come from assistants' answers, so only web addresses become links. */
function Link({ href, children }: { href: string; children: React.ReactNode }) {
  if (!/^https?:\/\//i.test(href)) return <span className="break-all">{children}</span>;
  return (
    <a className="break-all underline underline-offset-4" href={href} target="_blank" rel="noreferrer nofollow">
      {children}
    </a>
  );
}

/** Two answers can say the same, so what tells them apart is their place in the report. */
const numbered = <T,>(items: T[]) => items.map((item, number) => ({ item, number }));
const ordinal = (place: number) => `${place}${{ one: "st", two: "nd", few: "rd" }[ordinals.select(place) as string] ?? "th"}`;
const ordinals = new Intl.PluralRules("en", { type: "ordinal" });
const outOf = (count: number, all: number) => (all ? `${count} of ${all} answers` : "Not known");
const times = (count: number) => (count === 1 ? "once" : `${count} times`);
const date = (at: string) => new Date(at).toLocaleDateString("en-US", { day: "numeric", month: "short", year: "numeric" });
