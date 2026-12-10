// @vitest-environment node
import { expect, it } from "vitest";
import { directoryPage, pickerPage, pickerQuery } from "@/lib/analysis-picker-contract";

const workspace_id = "aaaaaaaa-0000-4000-8000-000000000001";
const analysis_id = "bbbbbbbb-0000-4000-8000-000000000002";
const row = {
  workspace_id,
  analysis_id,
  project_id: workspace_id,
  site_id: analysis_id,
  name: "Parcel review",
};
const query = new URLSearchParams({ workspace_id, analysis_id });
it("accepts only a fixed projection and one exact or paging selector", () => {
  expect(pickerQuery(query)?.toString()).toContain("view=identity-picker");
  for (const extra of [
    "&after=" + analysis_id,
    "&metadata=true",
    "&workspace_id=" + workspace_id,
  ]) {
    expect(pickerQuery(new URLSearchParams(query + extra))).toBeNull();
  }
});
it("rejects projection leaks, forged scopes, cursors and ambiguous duplicate entries", () => {
  const page = { items: [row], next_cursor: null, can_start_identity: false };
  expect(pickerPage(page, query)).toEqual(page);
  for (const bad of [
    { ...page, items: [{ ...row, metadata_json: {} }] },
    { ...page, items: [{ ...row, workspace_id: analysis_id }] },
    { ...page, items: [{ ...row, analysis_id: workspace_id }] },
    { ...page, next_cursor: analysis_id },
    { ...page, items: [row, row] },
  ])
    expect(pickerPage(bad, query)).toBeNull();
  expect(directoryPage({ items: [], next_cursor: null })).toEqual({ items: [], next_cursor: null });
  expect(
    directoryPage({
      items: [{ workspace_id, name: "Demo", can_start_identity: 1 }],
      next_cursor: null,
    }),
  ).toBeNull();
});
