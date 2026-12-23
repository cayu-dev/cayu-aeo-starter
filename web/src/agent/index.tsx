import type { AgentIdentity, AppArea, ShellParts } from "../app/area";
import { answersArea } from "./answers";
import { taskRunsArea } from "./task-runs";

/**
 * THE AGENT'S OWN. What the generated shell shows for this Agent: its name and its areas in
 * navigation order. An area of its own is an `AppArea` in this folder; listing it here adds it.
 * The shell adds the links to Cayu's Inbox and Developer dashboard.
 */
export const identity: AgentIdentity = {
  name: "AEO",
  group: "Agent",
  description: "Asks AI assistants what they say about your company",
};

export const areas: AppArea[] = [answersArea, taskRunsArea];

export const shell: ShellParts = {};
