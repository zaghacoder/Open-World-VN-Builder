import { useEffect, useMemo, useState } from "react";
import {
  Background,
  Controls,
  MarkerType,
  ReactFlow,
  applyNodeChanges,
  type Edge,
  type Node,
  type NodeChange,
} from "@xyflow/react";

type RecordAny = Record<string, any>;

const COLORS: Record<string, string> = {
  say: "#1d3347",
  choice: "#3b2a52",
  jump: "#403722",
  effect: "#1f3b36",
  end: "#3d2328",
};

function nodeLabel(node: RecordAny): string {
  if (node.type === "say") {
    const text = String(node.text || "").replace(/\s+/g, " ").slice(0, 54);
    return (node.speaker ? node.speaker + ": " : "") + text;
  }
  if (node.type === "choice") return "Choice · " + (node.choices?.length || 0) + " options";
  if (node.type === "jump") return "Jump → " + node.target;
  if (node.type === "effect") return "Effect · " + (node.effects?.length || 0);
  return "End";
}

function positionsFor(dialogue: RecordAny): Record<string, { x: number; y: number }> {
  const configured = dialogue.extensions?.studio?.positions;
  const nodes: RecordAny[] = dialogue.nodes || [];
  const byId = new Map(nodes.map((node) => [node.id, node]));
  const order: string[] = [];
  const seen = new Set<string>();
  const queue: string[] = [dialogue.entry];
  while (queue.length) {
    const id = queue.shift()!;
    if (seen.has(id) || !byId.has(id)) continue;
    seen.add(id);
    order.push(id);
    const node = byId.get(id);
    if (!node) continue;
    for (const target of [
      node.next,
      node.target,
      ...(node.choices || []).map((choice: RecordAny) => choice.target),
    ].filter(Boolean)) {
      queue.push(target);
    }
  }
  for (const node of nodes) {
    if (!seen.has(node.id)) order.push(node.id);
  }
  const result: Record<string, { x: number; y: number }> = {};
  order.forEach((id, index) => {
    result[id] = { x: (index % 3) * 250, y: Math.floor(index / 3) * 132 };
  });
  if (configured && typeof configured === "object") {
    for (const [id, position] of Object.entries(configured)) {
      if (byId.has(id) && position && typeof position === "object") {
        result[id] = position as { x: number; y: number };
      }
    }
  }
  return result;
}

function buildGraph(dialogue: RecordAny): { nodes: Node[]; edges: Edge[] } {
  const positions = positionsFor(dialogue);
  const nodes: Node[] = (dialogue.nodes || []).map((node: RecordAny) => ({
    id: node.id,
    position: positions[node.id] || { x: 0, y: 0 },
    data: { label: nodeLabel(node), kind: node.type },
    style: {
      background: COLORS[node.type] || "#202833",
      color: "#e9eef5",
      border: "1px solid rgba(255,255,255,.16)",
      borderRadius: 10,
      width: 205,
      padding: "9px 11px",
      fontSize: 12,
    },
  }));
  const edges: Edge[] = [];
  for (const node of dialogue.nodes || []) {
    const push = (target: string | null, label?: string, id?: string) => {
      if (!target) return;
      edges.push({
        id: id || node.id + "-" + target,
        source: node.id,
        target,
        label,
        type: "smoothstep",
        markerEnd: { type: MarkerType.ArrowClosed, color: "#617187" },
        style: { stroke: "#617187" },
        labelStyle: { fill: "#b9c5d3", fontSize: 11 },
        labelBgStyle: { fill: "#111821", fillOpacity: 0.9 },
      });
    };
    push(node.next, undefined, node.id + "-next");
    push(node.target, undefined, node.id + "-target");
    (node.choices || []).forEach((choice: RecordAny, index: number) => {
      push(choice.target, choice.text || "choice " + (index + 1), node.id + "-choice-" + index);
    });
  }
  return { nodes, edges };
}

export default function DialogueGraph({
  dialogue,
  selected,
  onSelect,
  onChange,
}: {
  dialogue: RecordAny;
  selected: string | null;
  onSelect: (id: string | null) => void;
  onChange: (dialogue: RecordAny) => void;
}) {
  const signature = useMemo(
    () => JSON.stringify({ id: dialogue.id, entry: dialogue.entry, nodes: dialogue.nodes }),
    [dialogue.id, dialogue.entry, dialogue.nodes]
  );
  const [nodes, setNodes] = useState<Node[]>(() => buildGraph(dialogue).nodes);
  const edges = useMemo(() => buildGraph(dialogue).edges, [signature]);

  useEffect(() => {
    const built = buildGraph(dialogue);
    setNodes(
      built.nodes.map((node) => ({
        ...node,
        selected: node.id === selected,
      }))
    );
    // Positions are local view state, not content changes.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [signature]);

  useEffect(() => {
    setNodes((current) => current.map((node) => ({ ...node, selected: node.id === selected })));
  }, [selected]);

  const onNodesChange = (changes: NodeChange[]) => {
    setNodes((current) => applyNodeChanges(changes, current));
  };

  const onNodeDragStop = (_event: unknown, node: Node) => {
    const positions = { ...(dialogue.extensions?.studio?.positions || {}) };
    positions[node.id] = node.position;
    onChange({
      ...dialogue,
      extensions: {
        ...(dialogue.extensions || {}),
        studio: {
          ...(dialogue.extensions?.studio || {}),
          positions,
        },
      },
    });
  };

  return (
    <div className="graph-wrap">
      <ReactFlow
        nodes={nodes}
        edges={edges}
        onNodesChange={onNodesChange}
        onNodeDragStop={onNodeDragStop}
        onNodeClick={(_event, node) => onSelect(node.id)}
        onPaneClick={() => onSelect(null)}
        fitView
        fitViewOptions={{ padding: 0.22 }}
        onInit={(instance) => {
          window.setTimeout(() => instance.fitView({ padding: 0.22, duration: 180 }), 80);
        }}
        minZoom={0.2}
        maxZoom={1.5}
        proOptions={{ hideAttribution: true }}
      >
        <Background color="#25303d" gap={22} />
        <Controls showInteractive={false} />
      </ReactFlow>
    </div>
  );
}
