import { HostAnalysis } from "@/components/analyses/HostAnalysis";
import { AnalysisFrame } from "@/components/analyses/HostScope";
export default async function AnalysisPage({
  params,
  searchParams,
}: {
  params: Promise<{ projectId: string; siteId: string; analysisId: string }>;
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const path = await params;
  const q = await searchParams;
  const workspaceId =
    Object.keys(q).length === 1 && typeof q.workspace_id === "string" ? q.workspace_id : "";
  const scope = { ...path, workspaceId };
  return (
    <AnalysisFrame title="Analysis">
      <HostAnalysis key={JSON.stringify(scope)} scope={scope} />
    </AnalysisFrame>
  );
}
