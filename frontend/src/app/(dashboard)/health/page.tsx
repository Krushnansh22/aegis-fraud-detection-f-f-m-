"use client";

import React from "react";
import { usePipelineHealth } from "@/hooks/api";
import { serviceStatus } from "@/lib/status";
import { PageHeader } from "@/components/ui/page-header";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { StatusBadge } from "@/components/ui/status-badge";
import { ErrorState } from "@/components/ui/loading-state";
import {
  AlertTriangle,
  Info,
  RefreshCw,
  ShieldAlert,
} from "lucide-react";

const ACRONYMS: Record<string, string> = {
  api: "API",
  db: "DB",
  gnn: "GNN",
  id: "ID",
  ja3: "JA3",
  llm: "LLM",
  sha: "SHA",
  sql: "SQL",
  tls: "TLS",
  ttl: "TTL",
  url: "URL",
};

function humanize(key: string) {
  const parts = key.replace(/_/g, " ").split(" ").filter(Boolean);
  if (parts.length === 0) return key;
  const words = parts.map((part) => {
    const lower = part.toLowerCase();
    if (ACRONYMS[lower]) return ACRONYMS[lower];
    return lower;
  });
  const first = words[0];
  words[0] = first.charAt(0).toUpperCase() + first.slice(1);
  return words.join(" ");
}

function displayString(value: unknown): string {
  if (typeof value === "object" && value !== null) return JSON.stringify(value);
  return String(value);
}

function DetailValue({ value, depth = 0 }: { value: unknown; depth?: number }) {
  if (value === null || value === undefined || value === "") {
    return <span className="text-muted-foreground">not reported</span>;
  }
  if (typeof value === "boolean") {
    return <span>{value ? "Yes" : "No"}</span>;
  }
  if (Array.isArray(value)) {
    return value.length ? (
      <span className="break-words font-mono">{value.map(displayString).join(", ")}</span>
    ) : (
      <span className="text-muted-foreground">none</span>
    );
  }
  if (typeof value === "object") {
    const entries = Object.entries(value as Record<string, unknown>);
    if (entries.length === 0) return <span className="text-muted-foreground">not reported</span>;
    if (depth >= 4) {
      return <span className="break-all font-mono text-2xs">{JSON.stringify(value)}</span>;
    }
    return <KeyValueRows entries={entries} depth={depth + 1} />;
  }
  return <span className="break-all font-mono">{String(value)}</span>;
}

function KeyValueRows({
  entries,
  depth = 0,
}: {
  entries: [string, unknown][];
  depth?: number;
}) {
  return (
    <dl className="divide-y divide-border/70">
      {entries.map(([key, value]) => (
        <div key={key} className="grid grid-cols-[minmax(0,2fr)_minmax(0,3fr)] gap-3 py-2 text-xs">
          <dt className="text-muted-foreground">{humanize(key)}</dt>
          <dd className="min-w-0 text-right text-foreground">
            <DetailValue value={value} depth={depth} />
          </dd>
        </div>
      ))}
    </dl>
  );
}

function ServiceDetails({ details }: { details: [string, unknown][] }) {
  const primitive = details.filter(
    ([, value]) => value === null || typeof value !== "object" || Array.isArray(value)
  );
  const nested = details.filter(
    ([, value]) => value !== null && typeof value === "object" && !Array.isArray(value)
  );
  return (
    <div className="min-w-0 text-xs text-muted-foreground">
      {primitive.length > 0 && (
        <p className="flex flex-wrap gap-x-4 gap-y-1">
          {primitive.map(([key, value]) => (
            <span key={key} className="inline-block max-w-full break-words">
              {humanize(key)}: <span className="text-foreground"><DetailValue value={value} /></span>
            </span>
          ))}
        </p>
      )}
      {nested.map(([key, value]) => (
        <div
          key={key}
          className="mt-2 rounded-md border border-border/60 bg-muted/20 px-3 py-1.5"
        >
          <p className="pb-1 text-2xs font-medium uppercase tracking-wide text-muted-foreground">
            {humanize(key)}
          </p>
          <DetailValue value={value} depth={1} />
        </div>
      ))}
    </div>
  );
}

const TONE_TEXT: Record<string, string> = {
  ok: "text-success",
  bad: "text-danger",
};

export default function SystemHealthPage() {
  const query = usePipelineHealth();
  const health = query.data;

  const services = health ? Object.entries(health.services ?? {}) : [];
  const degraded = health?.degraded_services ?? [];
  const overall = serviceStatus(health?.status);

  const gnnKey = services.find(([name]) => name.toLowerCase().includes("gnn"))?.[0] ?? null;
  const ja3Key = services.find(([name]) => name.toLowerCase().includes("ja3"))?.[0] ?? null;

  return (
    <div className="space-y-6">
      <PageHeader
        title="System Health"
        description="Live status of the services that power detection, event processing and data storage."
        badge={
          query.isLoading ? (
            <span className="inline-flex h-6 items-center rounded-full border border-border bg-muted px-2.5 font-mono text-xs text-muted-foreground">CHECKING</span>
          ) : (
            <StatusBadge status={overall.label} />
          )
        }
      >
        <Button
          variant="outline"
          size="sm"
          onClick={() => void query.refetch()}
          disabled={query.isFetching}
          className="gap-1.5"
        >
          <RefreshCw className={`h-4 w-4 ${query.isFetching ? "animate-spin" : ""}`} aria-hidden="true" />
          Re-check
        </Button>
      </PageHeader>

      {query.isError && (
        <ErrorState
          title="System health could not be loaded"
          message={query.error instanceof Error ? query.error.message : "Please retry."}
          onRetry={() => void query.refetch()}
        />
      )}

      {query.isLoading && !health && (
        <div className="grid gap-4 md:grid-cols-2">
          <Skeleton className="h-48 w-full" />
          <Skeleton className="h-48 w-full" />
        </div>
      )}

      {health && (
        <>
          {degraded.length > 0 && (
            <div className="rounded-xl border border-warning/25 bg-warning/10 p-4">
              <div className="flex items-center gap-2 text-sm font-medium text-warning">
                <ShieldAlert className="h-4 w-4" aria-hidden="true" />
                Degraded services
              </div>
              <p className="mt-1 text-xs text-warning">{degraded.map(humanize).join(", ")}</p>
              <p className="mt-2 text-xs text-muted-foreground">
                These components are excluded or fall back deterministically. They are not counted as
                healthy.
              </p>
            </div>
          )}

          <Card className="overflow-hidden">
            <CardHeader>
              <CardTitle>Pipeline services</CardTitle>
              <CardDescription>{services.length} components reported by the readiness check.</CardDescription>
            </CardHeader>
            <div className="divide-y divide-border border-t border-border">
              {services.map(([name, service]) => {
                const status = serviceStatus(String(service.status ?? ""));
                const details = Object.entries(service).filter(
                  ([key, value]) => key !== "status" && value !== null && value !== undefined
                );
                return (
                  <div key={name} className="grid items-start gap-x-6 gap-y-1 px-5 py-3 md:grid-cols-[220px_140px_minmax(0,1fr)]">
                    <p className="text-[13px] font-medium text-foreground">{humanize(name)}</p>
                    <p className={`flex items-center gap-1.5 text-xs font-medium ${TONE_TEXT[status.tone] ?? "text-warning"}`}>
                      <span
                        className={`h-1.5 w-1.5 rounded-full ${status.tone === "ok" ? "bg-success" : status.tone === "bad" ? "bg-danger" : "bg-warning"}`}
                        aria-hidden="true"
                      />
                      {(status.label.charAt(0) + status.label.slice(1).toLowerCase()).replace(/_/g, " ")}
                    </p>
                    {details.length === 0 ? (
                      <p className="min-w-0 text-xs text-muted-foreground">No further detail reported.</p>
                    ) : (
                      <ServiceDetails details={details} />
                    )}
                  </div>
                );
              })}
            </div>
          </Card>

          {/* Optional layers: never invented, always flagged when absent. */}
          <Card>
            <CardHeader className="pb-3">
              <CardTitle className="flex items-center gap-2 text-sm">
                Optional intelligence layers
              </CardTitle>
              <CardDescription>
                GNN and JA3 states are reported by the pipeline health endpoint. Disabled layers are
                feature-flagged off and are not scored.
              </CardDescription>
            </CardHeader>
            <CardContent className="grid gap-3 text-xs sm:grid-cols-2">
              <LayerStatus label="GNN graph layer" keyName={gnnKey} services={health.services} />
              <LayerStatus label="JA3 fingerprint layer" keyName={ja3Key} services={health.services} />
              <div className="sm:col-span-2 flex items-start gap-2 rounded-md border border-border/50 bg-muted/20 p-2.5 text-2xs text-muted-foreground">
                <Info className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                <span>
                  When a layer is absent from this endpoint the UI shows &quot;Signal missing&quot; and the
                  fusion panel excludes it. That is a reported backend gap, not a zero score.
                </span>
              </div>
            </CardContent>
          </Card>

          <div className="grid gap-4 md:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle className="flex items-center gap-2 text-sm">
                                    Model registry
                </CardTitle>
              </CardHeader>
              <CardContent className="text-xs">
                <DetailValue value={health.model_registry_health ?? {}} />
              </CardContent>
            </Card>
            <Card>
              <CardHeader>
                <CardTitle className="flex items-center gap-2 text-sm">
                                    Audit chain
                </CardTitle>
                <CardDescription>
                  Tenant-isolated SHA-256 chain with optional Ed25519 signatures and external anchors.
                </CardDescription>
              </CardHeader>
              <CardContent className="text-xs">
                <DetailValue value={health.services?.audit_trail ?? {}} />
              </CardContent>
            </Card>
          </div>

          {health.intelligence_v2_status && (
            <Card>
              <CardHeader className="pb-3">
                <CardTitle className="text-sm">Intelligence engine v2</CardTitle>
                <CardDescription>
                  Score provenance reported by the backend. Unvalidated indexes are labelled as such.
                </CardDescription>
              </CardHeader>
              <CardContent className="grid gap-3 text-xs sm:grid-cols-2 lg:grid-cols-4">
                <div>
                  <p className="text-muted-foreground">Score type</p>
                  <p className="font-mono text-foreground">
                    {health.intelligence_v2_status.score_type || "not reported"}
                  </p>
                </div>
                <div>
                  <p className="text-muted-foreground">Validation</p>
                  <p className="font-mono">{health.intelligence_v2_status.validation_status || "not reported"}</p>
                </div>
                <div>
                  <p className="text-muted-foreground">Calibration</p>
                  <p className="font-mono">{health.intelligence_v2_status.calibration_status || "not reported"}</p>
                </div>
                <div>
                  <p className="text-muted-foreground">Excluded layers</p>
                  <p className="font-mono text-warning">
                    {health.intelligence_v2_status.excluded_layers?.length
                      ? health.intelligence_v2_status.excluded_layers.join(", ")
                      : "none reported"}
                  </p>
                </div>
              </CardContent>
            </Card>
          )}

          <p className="text-2xs text-muted-foreground">
            {health.system ?? "AEGIS"} · reported at request time. No uptime percentage or latency
            figure is shown unless it was actually measured.
          </p>
        </>
      )}
    </div>
  );
}

function LayerStatus({
  label,
  keyName,
  services,
}: {
  label: string;
  keyName: string | null;
  services: Record<string, { status?: string }>;
}) {
  const value = keyName ? services[keyName]?.status : undefined;
  const status = serviceStatus(value);
  return (
    <div className="flex items-center justify-between rounded-md border border-border/60 bg-muted/20 p-2.5">
      <span className="font-medium text-foreground">{label}</span>
      <span
        className={
          keyName
            ? status.tone === "ok"
              ? "font-mono text-2xs text-success"
              : "font-mono text-2xs text-warning"
            : "font-mono text-2xs text-risk-unknown"
        }
      >
        {keyName ? status.label : "Signal missing"}
      </span>
    </div>
  );
}
