import { admittedOptions } from "@/lib/analysis-picker-server";
export const dynamic = "force-dynamic";
export const runtime = "nodejs";
export const GET = (request: Request) => admittedOptions(request, "directory");
