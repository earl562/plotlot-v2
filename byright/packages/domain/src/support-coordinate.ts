const LANE_COUNTIES = {
  miami: "miami-dade",
  "miami-gardens": "miami-dade",
  "unincorporated-miami-dade": "miami-dade",
  "fort-lauderdale": "broward",
  miramar: "broward",
  hollywood: "broward",
  "west-palm-beach": "palm-beach",
  "boca-raton": "palm-beach",
  "unincorporated-palm-beach-loxahatchee": "palm-beach",
  charlotte: "mecklenburg",
  gastonia: "gaston",
} as const

export function countyForLane(municipalityLane: string): string | undefined {
  return Object.entries(LANE_COUNTIES).find(([lane]) => lane === municipalityLane)?.[1]
}
