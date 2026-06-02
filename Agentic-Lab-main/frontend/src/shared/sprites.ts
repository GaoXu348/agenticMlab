import type { Agent } from "../domain/types";
import type { ScenarioEntry } from "../domain/runs";

export function spriteKeyForAgent(
  agent: Agent,
  scenario: ScenarioEntry | null,
): string {
  const profile = scenario?.agentProfiles?.[agent.id];
  if (profile?.spriteKey) return profile.spriteKey;
  return "Alex";
}

export function spriteUrlForAgent(
  agent: Agent,
  scenario: ScenarioEntry | null,
): string {
  return `/agent/${spriteKeyForAgent(agent, scenario)}_run.png`;
}
