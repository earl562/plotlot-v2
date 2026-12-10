export const SUPPORTED_COUNTIES = [
  "miami-dade",
  "broward",
  "palm-beach",
  "mecklenburg",
  "gaston",
  "san-diego",
] as const

export const STATE_CODES = ["FL", "NC", "CA"] as const

export const LEAD_SOURCE_TYPES = [
  "direct-mail",
  "broker",
  "wholesaler",
  "mls-listing",
  "referral",
  "county-list",
  "manual-import",
  "fixture",
] as const

export const LEAD_STATUSES = [
  "new",
  "researching",
  "contacted",
  "warm",
  "offer-ready",
  "under-contract",
  "dead",
  "archived",
] as const

export const LEAD_STAGES = [
  "intake",
  "acquisition",
  "site-feasibility",
  "comping",
  "valuation",
  "offer-strategy",
  "financing",
] as const

export const MOTIVATION_SIGNALS = [
  "absentee-owner",
  "older-improvement",
  "estate-context",
  "high-days-on-market",
  "price-reduction",
  "seller-open-to-terms",
] as const

export const TRUST_LABELS = ["fixture", "live", "calculated", "review"] as const

export const PERMISSION_CLASSES = ["auto", "network", "review", "private", "external"] as const

export const AGENT_NAMES = [
  "Orchestrator",
  "Intake Agent",
  "Lead Acquisition Agent",
  "Seller Strategy Agent",
  "Jurisdiction Agent",
  "Parcel Facts Agent",
  "Zoning Agent",
  "Constraints Agent",
  "Comping Agent",
  "Valuation Agent",
  "Deal Structure Agent",
  "Financing Package Agent",
  "Report Agent",
] as const

export const OFFER_STRATEGY_KINDS = [
  "price-reduction",
  "seller-financing",
  "seller-participation",
  "option-control",
  "under-contract",
  "walk-away",
] as const

export const SOURCE_PURPOSES = [
  "parcel-identity",
  "jurisdiction",
  "property-information",
  "zoning",
  "setbacks",
  "lot-dimensions",
  "flood-zone",
  "constraints",
  "land-comps",
  "resale-comps",
  "evidence",
  "recorder",
  "live-listing-review",
] as const

export const SUPPORT_GATE_KEYS = [
  "parcel-identity",
  "jurisdiction-detection",
  "property-information",
  "zoning-facts",
  "setbacks",
  "lot-dimensions",
  "flood-zone-status",
  "development-constraints",
  "max-allowed-units",
  "land-comp-source-path",
  "finished-resale-comp-source-path",
  "evidence-snapshot-capture",
  "web-workflow-rendering",
  "terminal-workflow-rendering",
  "adapter-tests",
] as const
