import type { LeadStatus } from "./schemas.js"

const statusTransitions: Record<LeadStatus, readonly LeadStatus[]> = {
  new: ["researching", "contacted", "archived"],
  researching: ["contacted", "warm", "offer-ready", "dead", "archived"],
  contacted: ["warm", "researching", "dead", "archived"],
  warm: ["offer-ready", "contacted", "dead", "archived"],
  "offer-ready": ["under-contract", "warm", "dead", "archived"],
  "under-contract": ["archived"],
  dead: ["archived"],
  archived: [],
}

export function canTransitionLeadStatus(from: LeadStatus, to: LeadStatus): boolean {
  return statusTransitions[from].includes(to)
}
