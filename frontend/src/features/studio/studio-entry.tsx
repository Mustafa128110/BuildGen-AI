import { lazy, Suspense } from "react";
import { useAuth } from "@/features/auth/client";

const DesignStudio = lazy(() => import("./design-studio"));
const StudioPage = lazy(() => import("./studio-page"));

export default function StudioEntry() {
  const { user } = useAuth();
  const query = new URLSearchParams(window.location.search);
  const designMode = !query.has("plan") && (query.has("design") || query.get("project") === "blank-canvas");
  return <Suspense fallback={<p role="status">Opening studio…</p>}>
    {designMode ? <DesignStudio key={user?.id} /> : <StudioPage />}
  </Suspense>;
}
