import { lazy, Suspense } from "react";
import { useAuth } from "@/features/auth/client";

const DesignStudio = lazy(() => import("./design-studio"));
const StudioPage = lazy(() => import("./studio-page"));

export default function StudioEntry() {
  const { user } = useAuth();
  const query = new URLSearchParams(window.location.search);
  const designMode = !query.has("plan") && query.has("design");
  return <Suspense fallback={<p role="status">Opening studio…</p>}>
    {designMode && user ? <DesignStudio key={user.id} accountId={user.id} /> : <StudioPage />}
  </Suspense>;
}
