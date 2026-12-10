import { HostDirectory } from "@/components/analyses/HostDirectory";
import { AnalysisFrame } from "@/components/analyses/HostScope";
export default function AnalysesPage() {
  return (
    <AnalysisFrame title="Analyses">
      <HostDirectory />
    </AnalysisFrame>
  );
}
