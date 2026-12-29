"use client";

import React, { useCallback, useEffect, useMemo, useRef, useState, Suspense } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import * as d3 from "d3";
import {
  ArrowRight,
  Download,
  ExternalLink,
  Info,
  Maximize2,
  RefreshCw,
  RotateCcw,
  Search,
  Share2,
  ZoomIn,
  ZoomOut,
} from "lucide-react";
import { api, getErrorMessage, isDemoMode } from "@/lib/api";
import { MOCK_GRAPH_SUBGRAPH } from "@/lib/mockData";
import { RISK_FILTER_TIERS, riskMeta } from "@/lib/risk";
import { PageHeader } from "@/components/ui/page-header";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { RiskBadge } from "@/components/ui/RiskBadge";
import { Skeleton } from "@/components/ui/skeleton";
import { EmptyState } from "@/components/ui/empty-state";
import { ErrorState } from "@/components/ui/loading-state";
import { Dialog } from "@/components/ui/dialog";
import { useResolvedTheme, CHART_COLORS } from "@/hooks/useResolvedTheme";
import { formatNumber, formatStatusLabel } from "@/lib/format";
import { MuleClustersPanel } from "@/components/ml/MuleClustersPanel";

type NodeKind = "account" | "device" | "beneficiary" | "ip";

interface GraphNode extends d3.SimulationNodeDatum {
  id: string;
  kind?: NodeKind;
  label?: string;
  risk_level: string;
  risk_score: number;
}

interface GraphLink extends d3.SimulationLinkDatum<GraphNode> {
  source: string | GraphNode;
  target: string | GraphNode;
  amount: number;
  relation?: string;
  timestamp?: string | null;
  transaction_id?: string;
  transaction_type?: string | null;
}

const NODE_KIND_LABEL: Record<NodeKind, string> = {
  account: "Account",
  device: "Device",
  beneficiary: "Beneficiary",
  ip: "IP address",
};

const EDGE_RELATION_COLOR: Record<string, string> = {
  TRANSFERRED_TO: "#6366f1",
  USES_DEVICE: "#f59e0b",
  HAS_BENEFICIARY: "#10b981",
  USES_IP: "#ec4899",
};

function riskKey(level: string): string {
  const tier = riskMeta(level).tier;
  return tier === "ABSTAIN_HUMAN_REVIEW" ? "ABSTAIN_HUMAN_REVIEW" : tier;
}

function escapeXml(value: unknown): string {
  return String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&apos;");
}

function edgeEndpoint(endpoint: string | GraphNode): string {
  return typeof endpoint === "string" ? endpoint : endpoint.id;
}

function serializeGraphExport(
  payload: { nodes: GraphNode[]; edges: GraphLink[] },
  format: "json" | "graphml" | "gexf"
): string {
  const nodes = payload.nodes ?? [];
  const edges = payload.edges ?? [];
  if (format === "json") {
    return JSON.stringify(
      {
        nodes: nodes.map((node) => ({
          id: node.id,
          kind: node.kind ?? "account",
          label: node.label ?? node.id,
          risk_level: node.risk_level,
          risk_score: node.risk_score,
        })),
        edges: edges.map((edge) => ({
          source: edgeEndpoint(edge.source),
          target: edgeEndpoint(edge.target),
          amount: edge.amount ?? 0,
          relation: edge.relation ?? "TRANSFERRED_TO",
          timestamp: edge.timestamp ?? null,
        })),
      },
      null,
      2
    );
  }
  if (format === "graphml") {
    const nodeXml = nodes
      .map(
        (node) =>
          `    <node id="${escapeXml(node.id)}">` +
          `<data key="kind">${escapeXml(node.kind ?? "account")}</data>` +
          `<data key="label">${escapeXml(node.label ?? node.id)}</data>` +
          `<data key="risk_level">${escapeXml(node.risk_level)}</data>` +
          `<data key="risk_score">${escapeXml(node.risk_score)}</data>` +
          `</node>`
      )
      .join("\n");
    const edgeXml = edges
      .map(
        (edge, index) =>
          `    <edge id="e${index}" source="${escapeXml(edgeEndpoint(edge.source))}" target="${escapeXml(edgeEndpoint(edge.target))}">` +
          `<data key="relation">${escapeXml(edge.relation ?? "TRANSFERRED_TO")}</data>` +
          `<data key="amount">${escapeXml(edge.amount ?? 0)}</data>` +
          `<data key="timestamp">${escapeXml(edge.timestamp ?? "")}</data>` +
          `</edge>`
      )
      .join("\n");
    return (
      `<?xml version="1.0" encoding="UTF-8"?>\n` +
      `<graphml xmlns="http://graphml.graphdrawing.org/xmlns">\n` +
      `  <key id="kind" for="node" attr.name="kind" attr.type="string"/>\n` +
      `  <key id="label" for="node" attr.name="label" attr.type="string"/>\n` +
      `  <key id="risk_level" for="node" attr.name="risk_level" attr.type="string"/>\n` +
      `  <key id="risk_score" for="node" attr.name="risk_score" attr.type="double"/>\n` +
      `  <key id="relation" for="edge" attr.name="relation" attr.type="string"/>\n` +
      `  <key id="amount" for="edge" attr.name="amount" attr.type="double"/>\n` +
      `  <key id="timestamp" for="edge" attr.name="timestamp" attr.type="string"/>\n` +
      `  <graph id="subgraph" edgedefault="directed">\n${nodeXml}\n${edgeXml}\n  </graph>\n</graphml>\n`
    );
  }
  const nodeXml = nodes
    .map(
      (node) =>
        `      <node id="${escapeXml(node.id)}" label="${escapeXml(node.label ?? node.id)}">` +
        `<attvalues><attvalue for="kind" value="${escapeXml(node.kind ?? "account")}"/>` +
        `<attvalue for="risk_level" value="${escapeXml(node.risk_level)}"/>` +
        `<attvalue for="risk_score" value="${escapeXml(node.risk_score)}"/></attvalues></node>`
    )
    .join("\n");
  const edgeXml = edges
    .map(
      (edge, index) =>
        `      <edge id="e${index}" source="${escapeXml(edgeEndpoint(edge.source))}" target="${escapeXml(edgeEndpoint(edge.target))}">` +
        `<attvalues><attvalue for="relation" value="${escapeXml(edge.relation ?? "TRANSFERRED_TO")}"/>` +
        `<attvalue for="amount" value="${escapeXml(edge.amount ?? 0)}"/>` +
        `<attvalue for="timestamp" value="${escapeXml(edge.timestamp ?? "")}"/></attvalues></edge>`
    )
    .join("\n");
  return (
    `<?xml version="1.0" encoding="UTF-8"?>\n` +
    `<gexf xmlns="http://www.gexf.net/1.2draft" version="1.2">\n` +
    `  <graph mode="static" defaultedgetype="directed">\n` +
    `    <attributes class="node"><attribute id="kind" title="kind" type="string"/>` +
    `<attribute id="risk_level" title="risk_level" type="string"/>` +
    `<attribute id="risk_score" title="risk_score" type="double"/></attributes>\n` +
    `    <attributes class="edge"><attribute id="relation" title="relation" type="string"/>` +
    `<attribute id="amount" title="amount" type="double"/>` +
    `<attribute id="timestamp" title="timestamp" type="string"/></attributes>\n` +
    `    <nodes>\n${nodeXml}\n    </nodes>\n` +
    `    <edges>\n${edgeXml}\n    </edges>\n` +
    `  </graph>\n</gexf>\n`
  );
}

function downloadBlob(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  URL.revokeObjectURL(url);
}

function GraphContent() {
  const searchParams = useSearchParams();
  const demo = isDemoMode();
  const initialAccount = searchParams.get("account") || (demo ? "ACC_1025" : "");
  const theme = useResolvedTheme();
  const palette = CHART_COLORS[theme];

  const [accountId, setAccountId] = useState(initialAccount);
  const [currentCenter, setCurrentCenter] = useState(initialAccount);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [graphData, setGraphData] = useState<{
    nodes: GraphNode[];
    edges: GraphLink[];
    truncated?: boolean;
    warning?: string | null;
    hops?: number;
    source?: string;
  } | null>(null);
  const [selectedNode, setSelectedNode] = useState<GraphNode | null>(null);
  const [riskFilter, setRiskFilter] = useState("ALL");
  const [replayPercent, setReplayPercent] = useState(100);
  const [exporting, setExporting] = useState<string | null>(null);

  // Events with timestamps sorted chronologically for the replay slider.
  const replayTimeline = useMemo(() => {
    const stamps = (graphData?.edges ?? [])
      .map((edge) => edge.timestamp)
      .filter((stamp): stamp is string => Boolean(stamp))
      .map((stamp) => ({ stamp, ms: Date.parse(stamp) }))
      .filter((entry) => Number.isFinite(entry.ms))
      .sort((a, b) => a.ms - b.ms);
    return stamps;
  }, [graphData]);

  const replayCutoffMs = useMemo(() => {
    if (replayPercent >= 100 || replayTimeline.length === 0) return null;
    const index = Math.min(
      replayTimeline.length - 1,
      Math.max(0, Math.round((replayPercent / 100) * (replayTimeline.length - 1)))
    );
    return replayTimeline[index]?.ms ?? null;
  }, [replayPercent, replayTimeline]);

  const visibleEdges = useMemo(() => {
    const edges = graphData?.edges ?? [];
    if (replayCutoffMs === null) return edges;
    return edges.filter((edge) => {
      if (!edge.timestamp) return true;
      const ms = Date.parse(edge.timestamp);
      return !Number.isFinite(ms) || ms <= replayCutoffMs;
    });
  }, [graphData, replayCutoffMs]);

  const visibleNodeIds = useMemo(() => {
    const ids = new Set<string>();
    for (const edge of visibleEdges) {
      ids.add(typeof edge.source === "string" ? edge.source : edge.source.id);
      ids.add(typeof edge.target === "string" ? edge.target : edge.target.id);
    }
    if (graphData?.nodes) {
      for (const node of graphData.nodes) {
        if (node.id === currentCenter) ids.add(node.id);
      }
    }
    return ids;
  }, [visibleEdges, graphData, currentCenter]);

  const visibleNodes = useMemo(
    () => (graphData?.nodes ?? []).filter((node) => visibleNodeIds.has(node.id)),
    [graphData, visibleNodeIds]
  );

  const visibleGraph = useMemo(
    () => ({ nodes: visibleNodes, edges: visibleEdges }),
    [visibleNodes, visibleEdges]
  );

  const handleExport = useCallback(
    async (format: "json" | "graphml" | "gexf") => {
      if (!currentCenter) return;
      setExporting(format);
      try {
        if (demo) {
          const payload = graphData ?? {
            nodes: MOCK_GRAPH_SUBGRAPH.nodes as GraphNode[],
            edges: MOCK_GRAPH_SUBGRAPH.edges as GraphLink[],
          };
          const mime = format === "json" ? "application/json" : "application/xml";
          const blob = new Blob([serializeGraphExport(payload, format)], { type: mime });
          downloadBlob(blob, `subgraph_${currentCenter}.${format}`);
          return;
        }
        const res = await api.get(
          `/graph/subgraph/${encodeURIComponent(currentCenter)}/export`,
          { params: { format, limit: 200, hops: 2 }, responseType: "blob" }
        );
        downloadBlob(res.data as Blob, `subgraph_${currentCenter}.${format}`);
      } catch (err) {
        setError(getErrorMessage(err));
      } finally {
        setExporting(null);
      }
    },
    [currentCenter, demo, graphData]
  );

  const containerRef = useRef<HTMLDivElement | null>(null);
  const svgRef = useRef<SVGSVGElement | null>(null);
  const zoomBehaviorRef = useRef<d3.ZoomBehavior<SVGSVGElement, unknown> | null>(null);
  const simulationRef = useRef<d3.Simulation<GraphNode, GraphLink> | null>(null);
  const [canvasWidth, setCanvasWidth] = useState(900);
  const [zoomLevel, setZoomLevel] = useState(1);

  const fetchGraph = useCallback(async (id: string) => {
    const target = id.trim();
    if (!target) {
      setError("Enter an account ID to explore its network.");
      return;
    }
    setLoading(true);
    setError("");
    setSelectedNode(null);
    try {
      // 150 is a deliberate, conservative read; the endpoint caps at 500.
      const res = await api.get(`/graph/subgraph/${encodeURIComponent(target)}`, {
        params: { limit: 150, hops: 2 },
      });
      if (res.data?.nodes && res.data.nodes.length > 0) {
        setGraphData({
          nodes: res.data.nodes || [],
          edges: res.data.edges || [],
          truncated: Boolean(res.data.truncated),
          warning: res.data.warning ?? null,
          hops: res.data.hops ?? 2,
          source: res.data.source,
        });
      } else if (demo) {
        setGraphData({
          nodes: MOCK_GRAPH_SUBGRAPH.nodes as GraphNode[],
          edges: MOCK_GRAPH_SUBGRAPH.edges as GraphLink[],
          truncated: false,
          warning: null,
          hops: 2,
        });
      } else {
        setGraphData({ nodes: [], edges: [], truncated: false, warning: null, hops: 2 });
      }
      setReplayPercent(100);
      setCurrentCenter(target);
    } catch (err) {
      if (demo) {
        setGraphData({
          nodes: MOCK_GRAPH_SUBGRAPH.nodes as GraphNode[],
          edges: MOCK_GRAPH_SUBGRAPH.edges as GraphLink[],
          truncated: false,
          warning: null,
          hops: 2,
        });
      } else {
        setGraphData(null);
        setError(getErrorMessage(err));
      }
      setReplayPercent(100);
      setCurrentCenter(target);
    } finally {
      setLoading(false);
    }
  }, [demo]);

  useEffect(() => {
    if (initialAccount) void fetchGraph(initialAccount);
  }, [fetchGraph, initialAccount]);

  useEffect(() => {
    const el = containerRef.current;
    if (!el || typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver((entries) => {
      const width = entries[0]?.contentRect?.width;
      if (width && width > 0) setCanvasWidth(width);
    });
    observer.observe(el);
    return () => observer.disconnect();
  }, []);

  // Render D3 Simulation with theme-aware, accessible colours.
  useEffect(() => {
    if (!graphData || !svgRef.current || !containerRef.current) return;

    const width = canvasWidth || containerRef.current.clientWidth || 900;
    const height = 540;
    const svg = d3.select(svgRef.current);
    svg.selectAll("*").remove();

    const defs = svg.append("defs");
    for (const [relation, color] of Object.entries(EDGE_RELATION_COLOR)) {
      defs
        .append("marker")
        .attr("id", `arrow-${relation}`)
        .attr("viewBox", "0 -5 10 10")
        .attr("refX", 24)
        .attr("refY", 0)
        .attr("markerWidth", 5)
        .attr("markerHeight", 5)
        .attr("orient", "auto")
        .append("path")
        .attr("d", "M0,-5L10,0L0,5")
        .style("fill", color);
    }

    const g = svg.append("g");

    const zoom = d3
      .zoom<SVGSVGElement, unknown>()
      .scaleExtent([0.3, 3])
      .on("zoom", (event) => {
        g.attr("transform", event.transform);
        setZoomLevel(event.transform.k);
      });

    svg.call(zoom);
    zoomBehaviorRef.current = zoom;

    const simulation = d3
      .forceSimulation<GraphNode>(visibleGraph.nodes)
      .force(
        "link",
        d3.forceLink<GraphNode, GraphLink>(visibleGraph.edges).id((d) => d.id).distance(120)
      )
      .force("charge", d3.forceManyBody().strength(-360))
      .force("center", d3.forceCenter(width / 2, height / 2))
      .force("collision", d3.forceCollide().radius(38));

    const link = g
      .append("g")
      .attr("aria-hidden", "true")
      .selectAll("line")
      .data(visibleGraph.edges)
      .join("line")
      .style("stroke", (d) => EDGE_RELATION_COLOR[d.relation || "TRANSFERRED_TO"] ?? palette.axis)
      .attr("stroke-opacity", (d) => (d.relation && d.relation !== "TRANSFERRED_TO" ? 0.55 : 0.4))
      .attr("stroke-dasharray", (d) =>
        d.relation && d.relation !== "TRANSFERRED_TO" ? "4 3" : null
      )
      .attr("stroke-width", (d) =>
        d.relation && d.relation !== "TRANSFERRED_TO" ? 1.1 : 1.4
      )
      .attr("marker-end", (d) => `url(#arrow-${d.relation || "TRANSFERRED_TO"})`);

    link
      .append("title")
      .text(
        (d) =>
          `${d.relation || "TRANSFERRED_TO"}${d.amount ? ` · ${formatNumber(d.amount)}` : ""}${
            d.timestamp ? ` · ${d.timestamp}` : ""
          }`
      );

    const node = g
      .append("g")
      .selectAll("g")
      .data(visibleGraph.nodes)
      .join("g")
      .attr("cursor", "pointer")
      .attr("tabindex", 0)
      .attr("role", "button")
      .attr(
        "aria-label",
        (d) =>
          `${NODE_KIND_LABEL[d.kind || "account"]} ${d.label || d.id}, ${riskMeta(d.risk_level).label} risk`
      )
      .on("click", (event, d) => {
        event.stopPropagation();
        setSelectedNode(d);
      })
      .on("keydown", (event, d) => {
        if (event.key === "Enter" || event.key === " ") {
          event.preventDefault();
          setSelectedNode(d);
        }
      })
      .call(
        d3
          .drag<SVGGElement, GraphNode>()
          .on("start", (event, d) => {
            if (!event.active) simulation.alphaTarget(0.3).restart();
            d.fx = d.x;
            d.fy = d.y;
          })
          .on("drag", (event, d) => {
            d.fx = event.x;
            d.fy = event.y;
          })
          .on("end", (event, d) => {
            if (!event.active) simulation.alphaTarget(0);
            d.fx = null;
            d.fy = null;
          })
      );

    node
      .filter((d) => d.id === currentCenter)
      .append("circle")
      .attr("r", 25)
      .attr("fill", "none")
      .style("stroke", palette.primary)
      .attr("stroke-width", 2)
      .attr("stroke-dasharray", "4 3")
      .attr("opacity", 0.9);

    const kindColor: Record<string, string> = {
      device: EDGE_RELATION_COLOR.USES_DEVICE,
      beneficiary: EDGE_RELATION_COLOR.HAS_BENEFICIARY,
      ip: EDGE_RELATION_COLOR.USES_IP,
    };

    node.each(function (d) {
      const el = d3.select(this);
      const fill =
        d.kind && d.kind !== "account"
          ? kindColor[d.kind] ?? palette.axis
          : palette.risk[riskKey(d.risk_level)] ?? palette.risk.UNKNOWN;
      const opacity = () => {
        if (riskFilter === "ALL") return 1;
        return riskKey(d.risk_level) === riskFilter || d.id === currentCenter ? 1 : 0.25;
      };
      if (!d.kind || d.kind === "account") {
        el.append("circle")
          .attr("r", d.id === currentCenter ? 18 : 13)
          .style("fill", fill)
          .style("stroke", palette.tooltipBg)
          .attr("stroke-width", 2.5)
          .attr("opacity", opacity());
      } else {
        const size = d.id === currentCenter ? 30 : 22;
        el.append("rect")
          .attr("x", -size / 2)
          .attr("y", -size / 2)
          .attr("width", size)
          .attr("height", size)
          .attr("rx", d.kind === "device" ? 4 : 11)
          .style("fill", fill)
          .style("stroke", palette.tooltipBg)
          .attr("stroke-width", 2)
          .attr("opacity", opacity());
      }
    });

    node
      .append("text")
      .text((d) => d.label || d.id)
      .attr("x", 18)
      .attr("y", 4)
      .style("fill", palette.text)
      .style("font-size", "11px")
      .style("font-family", "var(--font-aegis-mono), ui-monospace, monospace")
      .style("paint-order", "stroke")
      .style("stroke", palette.tooltipBg)
      .style("stroke-width", "3px")
      .style("stroke-linejoin", "round")
      .style("opacity", (d) => {
        if (riskFilter === "ALL") return 1;
        return riskKey(d.risk_level) === riskFilter || d.id === currentCenter ? 1 : 0.35;
      })
      .attr("font-weight", (d) => (d.id === currentCenter ? "600" : "400"));

    const drag = d3
      .drag<SVGGElement, GraphNode>()
      .on("start", (event, d) => {
        if (!event.active) simulation.alphaTarget(0.3).restart();
        d.fx = d.x;
        d.fy = d.y;
      })
      .on("drag", (event, d) => {
        d.fx = event.x;
        d.fy = event.y;
      })
      .on("end", (event, d) => {
        if (!event.active) simulation.alphaTarget(0);
        d.fx = null;
        d.fy = null;
      });
    node.call(drag);

    simulation.on("tick", () => {
      link
        .attr("x1", (d) => (d.source as GraphNode).x!)
        .attr("y1", (d) => (d.source as GraphNode).y!)
        .attr("x2", (d) => (d.target as GraphNode).x!)
        .attr("y2", (d) => (d.target as GraphNode).y!);
      node.attr("transform", (d) => `translate(${d.x},${d.y})`);
    });

    simulationRef.current = simulation;

    return () => {
      simulation.stop();
      simulationRef.current = null;
      svg.selectAll("*").remove();
    };
  }, [graphData, visibleGraph, currentCenter, canvasWidth, palette, riskFilter]);

  const handleZoom = (factor: number) => {
    if (!svgRef.current || !zoomBehaviorRef.current) return;
    d3.select(svgRef.current).transition().duration(220).call(zoomBehaviorRef.current.scaleBy, factor);
  };

  const handleResetZoom = () => {
    if (!svgRef.current || !zoomBehaviorRef.current) return;
    d3.select(svgRef.current)
      .transition()
      .duration(260)
      .call(zoomBehaviorRef.current.transform, d3.zoomIdentity);
  };

  const handleFitView = () => {
    if (!svgRef.current || !zoomBehaviorRef.current || visibleNodes.length === 0) return;
    const width = canvasWidth || 900;
    const height = 540;
    const xs = visibleNodes.map((node) => node.x ?? width / 2);
    const ys = visibleNodes.map((node) => node.y ?? height / 2);
    const minX = Math.min(...xs);
    const maxX = Math.max(...xs);
    const minY = Math.min(...ys);
    const maxY = Math.max(...ys);
    const pad = 70;
    const scale = Math.min(1.5, Math.max(0.35, Math.min((width - pad * 2) / Math.max(1, maxX - minX), (height - pad * 2) / Math.max(1, maxY - minY))));
    const tx = width / 2 - ((minX + maxX) / 2) * scale;
    const ty = height / 2 - ((minY + maxY) / 2) * scale;
    d3.select(svgRef.current)
      .transition()
      .duration(260)
      .call(
        zoomBehaviorRef.current.transform,
        d3.zoomIdentity.translate(tx, ty).scale(scale)
      );
  };

  const legend = useMemo(
    () => [...RISK_FILTER_TIERS, "ABSTAIN_HUMAN_REVIEW" as const].map((tier) => ({
      tier,
      meta: riskMeta(tier),
      color: palette.risk[tier] ?? palette.risk.UNKNOWN,
    })),
    [palette]
  );

  return (
    <div className="space-y-6">
      <PageHeader
        title="Graph Network Correlation"
        description="Explore typed fund flows, devices, beneficiaries and IP relationships around an account. The view is bounded to two hops and does not represent the entire customer network."
      >
        <Button
          variant="outline"
          size="sm"
          onClick={() => currentCenter && void fetchGraph(currentCenter)}
          disabled={loading || !currentCenter}
          className="gap-2"
        >
          <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} aria-hidden="true" />
          Refresh
        </Button>
      </PageHeader>

      <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
        <form
          onSubmit={(event) => {
            event.preventDefault();
            void fetchGraph(accountId);
          }}
          className="flex w-full max-w-xl items-center gap-2"
        >
          <Input
            placeholder="Enter an account ID to explore"
            aria-label="Account ID"
            value={accountId}
            onChange={(event) => setAccountId(event.target.value)}
            icon={<Search className="h-4 w-4" />}
          />
          <Button type="submit" disabled={loading} className="shrink-0">
            {loading ? "Loading..." : "Explore"}
          </Button>
        </form>

        <div className="flex flex-wrap items-center gap-2">
          <Select
            aria-label="Filter nodes by risk level"
            value={riskFilter}
            onChange={(event) => setRiskFilter(event.target.value)}
            containerClassName="w-48"
            className="w-full"
          >
            <option value="ALL">All risk levels</option>
            {RISK_FILTER_TIERS.map((tier) => (
              <option key={tier} value={tier}>
                {riskMeta(tier).label}
              </option>
            ))}
            <option value="ABSTAIN_HUMAN_REVIEW">Abstain — human review</option>
          </Select>
          {demo && (
            <div className="flex items-center gap-1.5 text-xs text-muted-foreground">
              <span>Demo accounts:</span>
              {["ACC_1025", "ACC_1001", "ACC_1004"].map((preset) => (
                <button
                  key={preset}
                  type="button"
                  onClick={() => {
                    setAccountId(preset);
                    void fetchGraph(preset);
                  }}
                  className="rounded-md border border-border bg-card px-2 py-1 font-mono text-2xs text-muted-foreground hover:bg-hover hover:text-foreground"
                >
                  {preset}
                </button>
              ))}
            </div>
          )}
        </div>
      </div>

      {error && (
        <ErrorState title="Graph unavailable" message={error} onRetry={() => void fetchGraph(accountId)} />
      )}

      <div className="flex items-start gap-2 rounded-xl border border-border bg-muted/30 px-4 py-3 text-xs leading-5 text-muted-foreground">
        <Info className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
        <p>
          Showing up to 150 related transactions across {graphData?.hops ?? 2} hop(s) from the focus account,
          including linked devices, beneficiaries and IP addresses.
          {graphData?.truncated
            ? " The server reported this view was truncated — missing edges do not mean an account is clean."
            : " Accounts outside this hop are not shown."}
          {graphData?.warning ? ` ${graphData.warning}` : ""}
        </p>
      </div>

      {graphData && graphData.nodes.length > 0 && (
        <div className="flex flex-col gap-3 rounded-xl border border-border bg-card px-4 py-3 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex flex-1 flex-col gap-2 sm:max-w-md">
            <label htmlFor="replay-slider" className="text-xs font-medium text-foreground">
              Chronological replay:{" "}
              <span className="font-mono text-muted-foreground">
                {replayPercent >= 100
                  ? "all events"
                  : replayCutoffMs !== null
                    ? new Date(replayCutoffMs).toISOString().replace("T", " ").slice(0, 19)
                    : "—"}
              </span>
            </label>
            <input
              id="replay-slider"
              type="range"
              min={0}
              max={100}
              value={replayPercent}
              onChange={(event) => setReplayPercent(Number(event.target.value))}
              className="w-full accent-primary"
            />
          </div>
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="mr-1 text-xs text-muted-foreground">Export:</span>
            {(["json", "graphml", "gexf"] as const).map((format) => (
              <Button
                key={format}
                variant="outline"
                size="sm"
                className="gap-1.5 uppercase"
                disabled={!currentCenter || exporting !== null}
                onClick={() => void handleExport(format)}
              >
                <Download className="h-3.5 w-3.5" aria-hidden="true" />
                {exporting === format ? "…" : format}
              </Button>
            ))}
          </div>
        </div>
      )}

      <Card ref={containerRef} className="relative overflow-hidden">
        <div className="pointer-events-none absolute left-3 top-3 z-10 flex max-w-[calc(100%-11.5rem)] flex-wrap items-center gap-x-2 gap-y-1 rounded-lg border border-border bg-card/95 px-2.5 py-1.5 text-xs shadow-xs sm:left-4 sm:top-4 sm:max-w-none sm:gap-2 sm:px-3 sm:py-2">
          <Share2 className="h-4 w-4 shrink-0 text-primary" aria-hidden="true" />
          <span className="min-w-0 truncate font-medium text-foreground">
            Focus: <span className="font-mono">{currentCenter || "none"}</span>
          </span>
          <span className="hidden text-muted-foreground sm:inline">
            {formatNumber(visibleNodes.length)} nodes · {formatNumber(visibleEdges.length)} links
          </span>
        </div>

        <div className="absolute right-3 top-3 z-10 flex items-center gap-1 rounded-lg border border-border bg-card p-1 shadow-xs sm:right-4 sm:top-4">
          <button
            type="button"
            onClick={() => handleZoom(1.3)}
            aria-label="Zoom in"
            title="Zoom in"
            className="rounded-md p-2 text-muted-foreground hover:bg-hover hover:text-foreground"
          >
            <ZoomIn className="h-4 w-4" aria-hidden="true" />
          </button>
          <button
            type="button"
            onClick={() => handleZoom(0.7)}
            aria-label="Zoom out"
            title="Zoom out"
            className="rounded-md p-2 text-muted-foreground hover:bg-hover hover:text-foreground"
          >
            <ZoomOut className="h-4 w-4" aria-hidden="true" />
          </button>
          <button
            type="button"
            onClick={handleFitView}
            aria-label="Fit graph to view"
            title="Fit graph to view"
            className="rounded-md p-2 text-muted-foreground hover:bg-hover hover:text-foreground"
          >
            <Maximize2 className="h-4 w-4" aria-hidden="true" />
          </button>
          <button
            type="button"
            onClick={handleResetZoom}
            aria-label="Reset zoom"
            title="Reset zoom"
            className="rounded-md p-2 text-muted-foreground hover:bg-hover hover:text-foreground"
          >
            <RotateCcw className="h-4 w-4" aria-hidden="true" />
          </button>
          <span className="px-1.5 font-mono text-2xs text-muted-foreground">{Math.round(zoomLevel * 100)}%</span>
        </div>

        <div className="absolute bottom-4 left-4 z-10 hidden max-w-[calc(100%-2rem)] flex-wrap items-center gap-x-3 gap-y-1 rounded-lg border border-border bg-card/95 px-3 py-2 text-2xs text-muted-foreground shadow-xs sm:flex">
          <span className="font-medium text-foreground">Risk legend</span>
          {legend.map(({ tier, meta, color }) => (
            <span key={tier} className="flex items-center gap-1.5">
              <span className="h-2.5 w-2.5 rounded-full" style={{ backgroundColor: color }} aria-hidden="true" />
              {meta.label}
            </span>
          ))}
          <span className="ml-2 font-medium text-foreground">Entity types</span>
          <span className="flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-full bg-slate-500" aria-hidden="true" />
            Account
          </span>
          <span className="flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-sm" style={{ backgroundColor: EDGE_RELATION_COLOR.USES_DEVICE }} aria-hidden="true" />
            Device
          </span>
          <span className="flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-full" style={{ backgroundColor: EDGE_RELATION_COLOR.HAS_BENEFICIARY }} aria-hidden="true" />
            Beneficiary
          </span>
          <span className="flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-full" style={{ backgroundColor: EDGE_RELATION_COLOR.USES_IP }} aria-hidden="true" />
            IP
          </span>
        </div>

        {loading && (
          <div className="absolute inset-0 z-20 flex items-center justify-center bg-card/70">
            <span className="rounded-lg border border-border bg-card px-4 py-2 text-sm text-muted-foreground shadow-xs">
              Loading graph...
            </span>
          </div>
        )}

        {!loading && (!graphData || visibleNodes.length === 0) ? (
          <div className="flex h-[540px] items-center justify-center px-6">
            <EmptyState
              icon={Share2}
              title={currentCenter ? "No connected accounts found" : "Explore an account network"}
              description={
                currentCenter
                  ? `No transactions were found for ${currentCenter} in this window. Try another account ID or move the replay slider.`
                  : "Search for an account ID above to view its fund-flow relationships."
              }
              className="py-8"
            />
          </div>
        ) : (
          <svg
            ref={svgRef}
            className="h-[540px] w-full cursor-grab bg-card active:cursor-grabbing"
            role="img"
            aria-label={`Network graph for ${currentCenter || "selected account"} with ${visibleNodes.length} nodes and ${visibleEdges.length} links`}
          />
        )}
      </Card>

      <Dialog
        open={Boolean(selectedNode)}
        onClose={() => setSelectedNode(null)}
        title={`${NODE_KIND_LABEL[selectedNode?.kind || "account"]} details`}
        description={selectedNode?.label || selectedNode?.id}
      >
        {selectedNode && (
          <div className="space-y-5 text-sm">
            <div className="flex items-center justify-between gap-3 rounded-xl border border-border bg-muted/30 p-4">
              <div className="min-w-0">
                <p className="text-xs text-muted-foreground">
                  {NODE_KIND_LABEL[selectedNode.kind || "account"]}
                </p>
                <p className="mt-1 break-all font-mono text-sm font-semibold text-foreground">
                  {selectedNode.label || selectedNode.id}
                </p>
              </div>
              <RiskBadge level={selectedNode.risk_level} qualifier="risk index" />
            </div>
            <dl className="divide-y divide-border rounded-xl border border-border">
              <div className="flex items-center justify-between gap-4 px-4 py-3">
                <dt className="text-xs text-muted-foreground">Node ID</dt>
                <dd className="break-all font-mono text-[13px] text-foreground">{selectedNode.id}</dd>
              </div>
              <div className="flex items-center justify-between gap-4 px-4 py-3">
                <dt className="text-xs text-muted-foreground">Risk level</dt>
                <dd className="text-[13px] text-foreground">{formatStatusLabel(riskMeta(selectedNode.risk_level).label)}</dd>
              </div>
              <div className="flex items-center justify-between gap-4 px-4 py-3">
                <dt className="text-xs text-muted-foreground">Risk score (index)</dt>
                <dd className="tabular text-[13px] text-foreground">
                  {typeof selectedNode.risk_score === "number" && Number.isFinite(selectedNode.risk_score)
                    ? selectedNode.risk_score
                    : "Not reported"}
                </dd>
              </div>
            </dl>
            <div className="flex flex-wrap gap-2">
              {(selectedNode.kind === undefined || selectedNode.kind === "account") && (
                <Button
                  size="sm"
                  onClick={() => {
                    setAccountId(selectedNode.label || selectedNode.id);
                    setSelectedNode(null);
                    void fetchGraph(selectedNode.label || selectedNode.id);
                  }}
                >
                  Center on Node
                </Button>
              )}
              {(selectedNode.kind === undefined || selectedNode.kind === "account") && (
                <Link
                  href={`/accounts?search=${encodeURIComponent(selectedNode.id)}`}
                  className="inline-flex h-9 items-center gap-1.5 rounded-lg border border-border bg-card px-3 text-xs font-medium text-foreground shadow-xs hover:bg-hover"
                >
                  View account
                  <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
                </Link>
              )}
            </div>
            <p className="text-xs leading-5 text-muted-foreground">
              Node color reflects the evidence-weighted risk index, not a calibrated fraud probability.
            </p>
          </div>
        )}
      </Dialog>

      <MuleClustersPanel />
    </div>
  );
}

export default function GraphPage() {
  return (
    <Suspense
      fallback={
        <div className="space-y-6">
          <Skeleton className="h-10 w-64" />
          <Skeleton className="h-10 w-full max-w-md" />
          <Skeleton className="h-[540px] w-full rounded-xl" />
        </div>
      }
    >
      <GraphContent />
    </Suspense>
  );
}
