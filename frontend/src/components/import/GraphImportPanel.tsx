"use client";

import React, { useState } from "react";
import { api, getErrorMessage } from "@/lib/api";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import type { GraphImportAccountView, GraphImportResult } from "@/types/api";
import { AlertCircle, CheckCircle2, FileJson, FileSpreadsheet, Upload } from "lucide-react";

const SAMPLE_BUNDLE = JSON.stringify(
  {
    accounts: [
      {
        account_id: "ACC_A",
        is_mule: true,
        account_age_days: 6,
        kyc_status: "PENDING",
        is_new_account: true,
      },
      {
        account_id: "ACC_B",
        is_mule: false,
        account_age_days: 540,
        kyc_status: "VERIFIED",
        is_new_account: false,
      },
      {
        account_id: "ACC_C",
        is_mule: false,
        account_age_days: 365,
        kyc_status: "VERIFIED",
        is_new_account: false,
      },
    ],
    devices: [{ device_id: "DEV_1", account_ids: ["ACC_A", "ACC_B"] }],
    beneficiaries: [{ beneficiary_id: "BEN_1", account_ids: ["ACC_A"] }],
    transfers: [
      {
        transaction_id: "TX_1",
        sender_account_id: "ACC_B",
        receiver_account_id: "ACC_A",
        amount: 48000,
        timestamp: "2026-09-14T09:00:00Z",
        device_id: "DEV_1",
        beneficiary_id: "BEN_1",
      },
      {
        transaction_id: "TX_2",
        sender_account_id: "ACC_A",
        receiver_account_id: "ACC_C",
        amount: 47500,
        timestamp: "2026-09-14T09:10:00Z",
        device_id: "DEV_1",
        beneficiary_id: "BEN_1",
      },
    ],
  },
  null,
  2
);

function pct(value: number | null | undefined): string {
  return typeof value === "number" && Number.isFinite(value)
    ? `${(value * 100).toFixed(1)}%`
    : "not reported";
}

function ComparisonCard({
  title,
  account,
  tone,
}: {
  title: string;
  account: GraphImportAccountView | null;
  tone: "danger" | "success";
}) {
  return (
    <div
      className={`rounded-lg border p-3 text-xs ${
        tone === "danger"
          ? "border-danger/25 bg-danger/[0.05]"
          : "border-success/25 bg-success/[0.05]"
      }`}
    >
      <p className="mb-2 font-semibold text-foreground">{title}</p>
      {!account ? (
        <p className="text-muted-foreground">No matching account in the imported graph.</p>
      ) : (
        <dl className="space-y-1 text-muted-foreground">
          <div className="flex justify-between gap-2">
            <dt>Account</dt>
            <dd className="font-mono text-foreground">{account.account_id}</dd>
          </div>
          <div className="flex justify-between gap-2">
            <dt>In / out</dt>
            <dd className="font-mono text-foreground">
              {account.incoming_count} / {account.outgoing_count}
            </dd>
          </div>
          <div className="flex justify-between gap-2">
            <dt>Retention</dt>
            <dd className="font-mono text-foreground">{pct(account.retention_ratio)}</dd>
          </div>
          <div className="flex justify-between gap-2">
            <dt>Heuristic score</dt>
            <dd className="font-mono text-foreground">{account.heuristic_score}</dd>
          </div>
          <div className="flex justify-between gap-2">
            <dt>Ground truth</dt>
            <dd className="text-foreground">
              {account.label === null ? "unlabelled" : account.label ? "mule / illicit" : "legitimate"}
            </dd>
          </div>
          {(account.account_age_days != null ||
            account.kyc_status != null ||
            account.is_new_account === true) && (
            <div className="flex justify-between gap-2">
              <dt>Onboarding</dt>
              <dd className="text-right text-foreground">
                {account.is_new_account ? "new account" : "existing account"}
                {" · "}
                {typeof account.account_age_days === "number"
                  ? `${account.account_age_days.toFixed(1)}d`
                  : "age n/a"}
                {" · "}
                KYC {account.kyc_status ?? "n/a"}
              </dd>
            </div>
          )}
          {account.reasons.length > 0 && (
            <div className="pt-1">
              <dt className="mb-1">Signals</dt>
              <dd className="flex flex-wrap gap-1">
                {account.reasons.map((reason) => (
                  <Badge key={reason} variant="outline">
                    {reason}
                  </Badge>
                ))}
              </dd>
            </div>
          )}
        </dl>
      )}
    </div>
  );
}

export function GraphImportPanel() {
  const [jsonText, setJsonText] = useState("");
  const [csvFiles, setCsvFiles] = useState<File[]>([]);
  const [busy, setBusy] = useState<"json" | "csv" | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<GraphImportResult | null>(null);

  async function submitJson() {
    if (!jsonText.trim()) {
      setError("Paste a graph bundle JSON or load the sample bundle first.");
      return;
    }
    let parsed: unknown;
    try {
      parsed = JSON.parse(jsonText);
    } catch (err) {
      setError(`Invalid JSON: ${err instanceof Error ? err.message : String(err)}`);
      return;
    }
    setBusy("json");
    setError(null);
    try {
      const res = await api.post<GraphImportResult>("/ingestion/graph-import", parsed);
      setResult(res.data);
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setBusy(null);
    }
  }

  async function submitCsv() {
    if (csvFiles.length === 0) {
      setError("Select CSV files named after accounts, devices, beneficiaries or transfers.");
      return;
    }
    setBusy("csv");
    setError(null);
    try {
      const form = new FormData();
      for (const file of csvFiles) form.append("files", file);
      const res = await api.post<GraphImportResult>("/ingestion/graph-import/csv", form, {
        headers: { "Content-Type": "multipart/form-data" },
      });
      setResult(res.data);
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setBusy(null);
    }
  }

  const evaluation = result?.evaluation;

  return (
    <Card className="p-4">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div>
          <h3 className="text-sm font-semibold text-foreground">
            Multi-entity graph import
          </h3>
          <p className="text-xs text-muted-foreground">
            Import accounts, devices, beneficiaries and labelled transfers. Evaluation metrics are
            computed from the supplied labels and an uncalibrated graph heuristic.
          </p>
        </div>
        <Button variant="outline" size="sm" onClick={() => setJsonText(SAMPLE_BUNDLE)}>
          Load sample bundle
        </Button>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <div className="space-y-2">
          <label htmlFor="graph-json" className="flex items-center gap-1.5 text-xs font-medium text-foreground">
            <FileJson className="h-3.5 w-3.5" aria-hidden="true" />
            Graph bundle JSON
          </label>
          <textarea
            id="graph-json"
            value={jsonText}
            onChange={(event) => setJsonText(event.target.value)}
            rows={10}
            spellCheck={false}
            placeholder='{"accounts": [...], "devices": [...], "beneficiaries": [...], "transfers": [...]}'
            className="w-full rounded-lg border border-border bg-background p-2.5 font-mono text-xs text-foreground focus:outline-none focus:ring-2 focus:ring-ring"
          />
          <Button size="sm" disabled={busy !== null} onClick={() => void submitJson()}>
            <Upload className="mr-1.5 h-3.5 w-3.5" aria-hidden="true" />
            {busy === "json" ? "Importing..." : "Import JSON graph"}
          </Button>
        </div>

        <div className="space-y-2">
          <label htmlFor="graph-csv" className="flex items-center gap-1.5 text-xs font-medium text-foreground">
            <FileSpreadsheet className="h-3.5 w-3.5" aria-hidden="true" />
            CSV tables (accounts / devices / beneficiaries / transfers)
          </label>
          <input
            id="graph-csv"
            type="file"
            accept=".csv,text/csv"
            multiple
            onChange={(event) => setCsvFiles(Array.from(event.target.files ?? []))}
            className="block w-full cursor-pointer rounded-lg border border-border bg-background p-2 text-xs text-muted-foreground file:mr-3 file:rounded-md file:border-0 file:bg-muted file:px-2.5 file:py-1 file:text-xs file:text-foreground"
          />
          {csvFiles.length > 0 && (
            <p className="text-2xs text-muted-foreground">
              Selected: {csvFiles.map((file) => file.name).join(", ")}
            </p>
          )}
          <Button size="sm" disabled={busy !== null} onClick={() => void submitCsv()}>
            <Upload className="mr-1.5 h-3.5 w-3.5" aria-hidden="true" />
            {busy === "csv" ? "Importing..." : "Import CSV tables"}
          </Button>
        </div>
      </div>

      {error && (
        <div className="mt-3 flex items-start gap-2 rounded-md border border-danger/25 bg-danger/[0.06] p-3 text-xs text-foreground">
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-danger" aria-hidden="true" />
          <span>{error}</span>
        </div>
      )}

      {result && (
        <div className="mt-4 space-y-4 border-t border-border pt-4">
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <CheckCircle2 className="h-4 w-4 text-success" aria-hidden="true" />
            <span className="text-foreground">
              Imported {result.counts.transactions_inserted} transactions (
              {result.counts.transactions_skipped} skipped), {result.counts.accounts} accounts,{" "}
              {result.counts.devices} device links, {result.counts.beneficiaries} beneficiary links.
            </span>
          </div>

          <div className="grid gap-2 sm:grid-cols-3">
            <div className="rounded-lg border border-border bg-muted/20 p-3">
              <p className="text-2xs text-muted-foreground">Precision</p>
              <p className="font-mono text-base text-foreground">{pct(evaluation?.precision)}</p>
            </div>
            <div className="rounded-lg border border-border bg-muted/20 p-3">
              <p className="text-2xs text-muted-foreground">Recall</p>
              <p className="font-mono text-base text-foreground">{pct(evaluation?.recall)}</p>
            </div>
            <div className="rounded-lg border border-border bg-muted/20 p-3">
              <p className="text-2xs text-muted-foreground">False-alert rate (FPR)</p>
              <p className="font-mono text-base text-foreground">
                {pct(evaluation?.false_alert_rate)}
              </p>
            </div>
          </div>

          <p className="text-2xs text-muted-foreground">
            {evaluation?.evaluated
              ? `Evaluated on ${evaluation.labelled_accounts} labelled accounts using the ${evaluation.method}. Confusion: TP ${evaluation.confusion.tp}, FP ${evaluation.confusion.fp}, TN ${evaluation.confusion.tn}, FN ${evaluation.confusion.fn}. ${
                  evaluation.threshold_calibrated
                    ? "Threshold is calibrated."
                    : "Threshold is not calibrated; treat the metrics as heuristic."
                }`
              : "No ground-truth labels were supplied, so precision, recall and FPR are unavailable."}
          </p>

          <div className="grid gap-3 md:grid-cols-2">
            <ComparisonCard
              title="Highest-scoring flagged account"
              account={result.comparison.flagged_example}
              tone="danger"
            />
            <ComparisonCard
              title="Legitimate comparison account"
              account={result.comparison.cleared_legitimate_example}
              tone="success"
            />
          </div>

          {result.accounts.length > 0 && (
            <div className="overflow-x-auto rounded-lg border border-border">
              <table className="w-full text-left text-xs">
                <thead className="bg-muted/30 text-2xs uppercase text-muted-foreground">
                  <tr>
                    <th className="px-3 py-2">Account</th>
                    <th className="px-3 py-2">In / out</th>
                    <th className="px-3 py-2">Retention</th>
                    <th className="px-3 py-2">Score</th>
                    <th className="px-3 py-2">Onboarding</th>
                    <th className="px-3 py-2">Label</th>
                    <th className="px-3 py-2">Signals</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border">
                  {result.accounts.map((account) => (
                    <tr key={account.account_id}>
                      <td className="px-3 py-2 font-mono text-foreground">{account.account_id}</td>
                      <td className="px-3 py-2 font-mono">
                        {account.incoming_count} / {account.outgoing_count}
                      </td>
                      <td className="px-3 py-2 font-mono">{pct(account.retention_ratio)}</td>
                      <td className="px-3 py-2 font-mono">{account.heuristic_score}</td>
                      <td className="px-3 py-2 text-muted-foreground">
                        {account.kyc_status ||
                        account.account_age_days != null ||
                        account.is_new_account === true
                          ? `${account.is_new_account ? "New" : "Existing"} · ${account.kyc_status ?? "KYC n/a"}${typeof account.account_age_days === "number" ? ` · ${account.account_age_days.toFixed(1)}d` : ""}`
                          : "—"}
                      </td>
                      <td className="px-3 py-2">
                        {account.label === null ? "—" : account.label ? "Mule" : "Legit"}
                      </td>
                      <td className="px-3 py-2 text-muted-foreground">
                        {account.reasons.join(", ") || "—"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}
    </Card>
  );
}
