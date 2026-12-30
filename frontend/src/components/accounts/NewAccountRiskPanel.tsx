"use client";

import React from "react";
import Link from "next/link";
import { BarChart3, FolderPlus, RefreshCw, Share2, UserPlus } from "lucide-react";
import { useAccounts } from "@/hooks/api";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/empty-state";
import { ErrorState } from "@/components/ui/loading-state";
import { Skeleton } from "@/components/ui/skeleton";
import { RiskBadge } from "@/components/ui/RiskBadge";
import { InfoHint } from "@/components/ui/tooltip";

function isKycReview(status?: string | null): boolean {
  return ["pending", "not_started", "incomplete", "failed", "rejected", "review"].includes(
    String(status ?? "").trim().toLowerCase()
  );
}

function formatDrivers(reasons?: string[]): string {
  if (!reasons || reasons.length === 0) return "No active onboarding signal";
  return reasons.join(" · ");
}

export function NewAccountRiskPanel({ limit = 6 }: { limit?: number }) {
  const query = useAccounts({ page: 1, pageSize: limit, newAccountOnly: true });
  const rows = query.data?.items ?? [];
  const total = query.data?.total ?? 0;

  return (
    <Card className="min-w-0">
      <CardHeader className="flex flex-row items-start justify-between gap-3 pb-3">
        <div className="min-w-0 flex-1">
          <div className="flex items-center gap-2">
            <UserPlus className="h-4 w-4 text-muted-foreground" aria-hidden="true" />
            <CardTitle>New-Account Fraud &amp; Onboarding Risk</CardTitle>
            <InfoHint
              label="About onboarding risk"
              text="New-account flags combine persisted account age and KYC state with scam/KYC behavioural signals from ml/signals.py. Drivers are explainable reason codes, not a fraud probability."
            />
          </div>
          <CardDescription>
            Newly active accounts with onboarding/KYC metadata and transaction-derived risk drivers.
          </CardDescription>
        </div>
        <div className="flex shrink-0 items-center gap-2">
          <Badge variant={total > 0 ? "warning" : "secondary"}>{total} new account{total === 1 ? "" : "s"}</Badge>
          <Button
            variant="outline"
            size="sm"
            className="gap-1.5"
            onClick={() => void query.refetch()}
            disabled={query.isFetching}
          >
            <RefreshCw className={`h-3.5 w-3.5 ${query.isFetching ? "animate-spin" : ""}`} aria-hidden="true" />
            Refresh
          </Button>
        </div>
      </CardHeader>
      <CardContent className="space-y-3">
        {query.isLoading ? (
          <div className="space-y-2">
            {[0, 1, 2].map((index) => (
              <Skeleton key={index} className="h-20 w-full" />
            ))}
          </div>
        ) : query.isError ? (
          <ErrorState
            title="New-account risk could not be loaded"
            message={query.error instanceof Error ? query.error.message : "Please retry."}
            onRetry={() => void query.refetch()}
          />
        ) : rows.length === 0 ? (
          <EmptyState
            icon={UserPlus}
            title="No newly onboarded accounts flagged yet"
            description="Import or seed onboarding metadata (account_age_days, kyc_status, is_new_account) to surface new-account risk drivers."
            className="py-6"
          />
        ) : (
          <ul className="divide-y divide-border overflow-hidden rounded-lg border border-border">
            {rows.map((account) => {
              const drivers = account.risk_drivers ?? account.scam_reason_codes ?? [];
              const kycReview = account.kyc_review_required || isKycReview(account.kyc_status);
              const ageText =
                typeof account.account_age_days === "number"
                  ? `${account.account_age_days.toFixed(1)} days old`
                  : "age not reported";
              return (
                <li
                  key={account.account_id}
                  className="flex flex-col gap-2.5 px-3 py-3 sm:flex-row sm:items-start sm:justify-between"
                >
                  <div className="min-w-0 flex-1 space-y-1.5">
                    <div className="flex flex-wrap items-center gap-2">
                      <Link
                        href={`/accounts?search=${encodeURIComponent(account.account_id)}`}
                        className="font-mono text-[13px] font-semibold text-foreground hover:text-link hover:underline"
                      >
                        {account.account_id}
                      </Link>
                      <RiskBadge level={account.risk_level} />
                      {account.is_new_account && <Badge variant="warning">New account</Badge>}
                      <Badge variant={kycReview ? "destructive" : "success"}>
                        KYC {account.kyc_status ?? "unknown"}
                      </Badge>
                      <span className="text-2xs text-muted-foreground">{ageText}</span>
                    </div>
                    <p className="text-xs text-muted-foreground">
                      <span className="text-foreground/80">Drivers:</span> {formatDrivers(drivers)}
                    </p>
                    <p className="text-2xs text-muted-foreground">
                      Composite index{" "}
                      <span className="font-mono text-foreground/80">
                        {typeof account.composite_risk_score === "number"
                          ? account.composite_risk_score.toFixed(1)
                          : "—"}
                      </span>
                      {" · "}
                      Onboarding risk{" "}
                      <span className="font-mono text-foreground/80">
                        {typeof account.onboarding_risk_score === "number"
                          ? account.onboarding_risk_score.toFixed(3)
                          : "—"}
                      </span>
                      {" · "}
                      Scam score{" "}
                      <span className="font-mono text-foreground/80">
                        {typeof account.scam_score === "number" ? account.scam_score.toFixed(3) : "—"}
                      </span>
                    </p>
                  </div>
                  <div className="flex shrink-0 flex-wrap items-center gap-1.5">
                    <Link
                      href={`/graph?account=${encodeURIComponent(account.account_id)}`}
                      className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-border px-2.5 text-xs font-medium text-foreground transition-colors hover:bg-hover"
                      title="Inspect this account in the 2-hop graph"
                    >
                      <Share2 className="h-3.5 w-3.5" aria-hidden="true" />
                      2-hop graph
                    </Link>
                    <Link
                      href={`/cases?account_id=${encodeURIComponent(account.account_id)}`}
                      className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-border px-2.5 text-xs font-medium text-foreground transition-colors hover:bg-hover"
                      title="Open this account in the case workbench"
                    >
                      <FolderPlus className="h-3.5 w-3.5" aria-hidden="true" />
                      Open case
                    </Link>
                    <Link
                      href="/data-import#graph-import-comparison"
                      className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-border px-2.5 text-xs font-medium text-muted-foreground transition-colors hover:bg-hover hover:text-foreground"
                      title="View flagged-vs-legitimate comparison and evaluation cards"
                    >
                      <BarChart3 className="h-3.5 w-3.5" aria-hidden="true" />
                      Import comparison
                    </Link>
                  </div>
                </li>
              );
            })}
          </ul>
        )}
      </CardContent>
    </Card>
  );
}
