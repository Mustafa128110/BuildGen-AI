import { useEffect, type ReactNode } from "react";
import { useAuth } from "./client";
import { SessionLoadingScreen } from "./loading-screen";

export { SessionLoadingScreen };

export default function MemberLayout({ children }: { children: ReactNode }) {
  const { user, loading } = useAuth();
  useEffect(() => {
    if (loading || user) return;
    const next = window.location.pathname + window.location.search;
    window.location.replace(`/sign-in?next=${encodeURIComponent(next)}`);
  }, [loading, user]);

  return loading || !user ? <SessionLoadingScreen /> : children;
}
