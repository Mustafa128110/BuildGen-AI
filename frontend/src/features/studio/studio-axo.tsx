import { useEffect, useRef, useState, type RefObject } from "react";
import type { StudioPlanSnapshot } from "./contracts";
import type { createAxoRenderer } from "./axo-renderer";
import "./studio-axo.css";

export type AxoStatus = "loading" | "ready" | "unavailable";
export type AxoCamera = Pick<ReturnType<typeof createAxoRenderer>, "reset" | "zoomBy">;

export function StudioAxo({ snapshot, visible, camera, setStatus, setZoom }: {
  snapshot: StudioPlanSnapshot;
  visible: boolean;
  camera: RefObject<AxoCamera | null>;
  setStatus: (status: AxoStatus) => void;
  setZoom: (zoom: number) => void;
}) {
  const host = useRef<HTMLDivElement>(null);
  const [renderer, setRenderer] = useState<ReturnType<typeof createAxoRenderer>>();
  useEffect(() => {
    const container = host.current;
    if (!container) return;
    let active = true;
    let instance: ReturnType<typeof createAxoRenderer> | undefined;
    void import("./axo-renderer").then(({ createAxoRenderer }) => {
      if (!active) return;
      instance = createAxoRenderer(container, setZoom, () => setStatus("unavailable"));
      setRenderer(instance);
    }).catch(() => { if (active) setStatus("unavailable"); });
    return () => {
      active = false;
      camera.current = null;
      instance?.dispose();
    };
  }, [camera, setStatus, setZoom]);

  useEffect(() => {
    if (!renderer) return;
    try {
      renderer.setSnapshot(snapshot);
      if (!camera.current) {
        camera.current = renderer;
        setStatus("ready");
      }
    } catch {
      setStatus("unavailable");
    }
  }, [renderer, snapshot, camera, setStatus]);

  return (
    <div hidden={!visible} className="absolute inset-0">
      <div ref={host} className="absolute inset-0 cursor-grab active:cursor-grabbing" />
    </div>
  );
}
