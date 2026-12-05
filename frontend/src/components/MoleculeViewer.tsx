import { RotateCcw } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { createViewer, SurfaceType } from "3dmol/build/3Dmol.es6.js";
import type { AtomSpec, AtomStyleSpec, GLShape, GLViewer } from "3dmol";
import { residueKey } from "../structures-api";
import type { StructureFormat } from "../structures-api";

export type Representation = "cartoon" | "surface" | "stick" | "sphere";
export type MoleculeColor = "amino" | "chain" | "ssPyMol" | "plddt";

const atomResidue = (atom: AtomSpec) => residueKey({
  chain: (atom.chain ?? "").trim(),
  number: Number(atom.resi),
  insertion_code: String(atom.icode ?? "").trim(),
});

function confidenceColor(score: number | undefined) {
  if (score === undefined) return "#657985";
  if (score >= 90) return "#4e79f7";
  if (score >= 70) return "#39dceb";
  if (score >= 50) return "#ffe26d";
  return "#f38a54";
}

export function MoleculeViewer({ file, format, representation, color, confidence, selected, onSelect }: {
  file: string;
  format: StructureFormat;
  representation: Representation;
  color: MoleculeColor;
  confidence: ReadonlyMap<string, number>;
  selected: string;
  onSelect: (key: string) => void;
}) {
  const host = useRef<HTMLDivElement>(null);
  const viewer = useRef<GLViewer | null>(null);
  const initialView = useRef<ReturnType<GLViewer["getView"]> | null>(null);
  const marker = useRef<GLShape | null>(null);
  const [state, setState] = useState<"loading" | "ready" | "error">("loading");
  const [surfaceFailed, setSurfaceFailed] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    let instance: GLViewer | null = null;
    let resize: ResizeObserver | undefined;

    async function load() {
      const response = await fetch(file, { signal });
      if (!response.ok) throw new Error("Coordinate request failed.");
      const data = await response.text();
      if (signal.aborted || !host.current) return;

      const view = createViewer(host.current, { backgroundColor: "#060e17", antialias: true });
      instance = view;
      viewer.current = view;
      const model = view.addModel(data, format, { keepH: false, multimodel: false });
      if (!model.selectedAtoms({}).length) throw new Error("The viewer found no atoms.");
      view.setStyle({}, { cartoon: { color: "#68dcfa" } });
      view.setClickable({}, true, (atom: AtomSpec) => onSelect(atomResidue(atom)));
      view.zoomTo();
      initialView.current = view.getView().slice();
      view.render();
      resize = new ResizeObserver(() => {
        if (!signal.aborted) { view.resize(); view.render(); }
      });
      resize.observe(host.current);
      setState("ready");
    }

    void load().catch(() => {
      if (signal.aborted) return;
      instance?.destroy();
      instance = null;
      viewer.current = null;
      setState("error");
    });

    return () => {
      controller.abort();
      resize?.disconnect();
      instance?.destroy();
      viewer.current = null;
      initialView.current = null;
      marker.current = null;
    };
  }, [file, format, onSelect]);

  useEffect(() => {
    const view = viewer.current;
    if (state !== "ready" || !view) return;
    let current = true;
    setSurfaceFailed(false);
    const scheme = color === "plddt"
      ? { colorfunc: (atom: AtomSpec) => confidenceColor(confidence.get(atomResidue(atom))) }
      : { colorscheme: color };

    view.removeAllSurfaces();
    const styles: Record<Representation, AtomStyleSpec> = {
      cartoon: { cartoon: scheme },
      surface: { cartoon: { ...scheme, opacity: 0.2 } },
      stick: { stick: { ...scheme, radius: 0.17 } },
      sphere: { sphere: { ...scheme, scale: 0.32 } },
    };
    view.setStyle({}, styles[representation]);
    if (representation === "surface") {
      void Promise.resolve().then(() => {
        if (current) return view.addSurface(SurfaceType.VDW, { ...scheme, opacity: 0.86 }, {});
      }).catch(() => {
        if (current) setSurfaceFailed(true);
      });
    }
    view.render();
    return () => { current = false; };
  }, [color, confidence, representation, state]);

  useEffect(() => {
    const view = viewer.current;
    if (state !== "ready" || !view) return;
    if (marker.current) {
      view.removeShape(marker.current);
      marker.current = null;
    }
    if (selected) {
      const matches = view.getModel().selectedAtoms({}).filter((atom) => atomResidue(atom) === selected);
      const atom = matches.find((candidate) => candidate.atom === "CA") ?? matches[0];
      if (atom?.x !== undefined && atom.y !== undefined && atom.z !== undefined) {
        marker.current = view.addSphere({
          center: { x: atom.x, y: atom.y, z: atom.z }, radius: 1.45, color: "#ffd369", opacity: 0.72,
        });
      }
    }
    view.render();
  }, [selected, state]);

  function reset() {
    if (viewer.current && initialView.current) {
      viewer.current.setView(initialView.current);
      viewer.current.render();
    }
  }

  return (
    <div className="molecule-frame" data-state={state}>
      <div ref={host} className="molecule-canvas" role="img" aria-label="交互式蛋白质三维模型" />
      {state === "ready" && (
        <button type="button" onClick={reset} className="button button-outline molecule-reset">
          <RotateCcw size={15} aria-hidden="true" /> 重置视角
        </button>
      )}
      {state === "loading" && <p className="molecule-overlay" role="status">正在载入三维结构…</p>}
      {state === "error" && <p className="molecule-overlay error" role="alert">无法加载模型。请检查结构文件和浏览器的 WebGL 支持。</p>}
      {surfaceFailed && <p className="molecule-overlay error" role="status">当前模型的分子表面未能生成。</p>}
    </div>
  );
}
