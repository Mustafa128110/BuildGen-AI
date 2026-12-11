import { lazy, Suspense, type ComponentType } from "react";
import MemberLayout, { SessionLoadingScreen } from "@/features/auth/member-layout";
import { FEATURE_REGISTRY, isMemberPath } from "@/lib/feature-registry";

const pages = {
  marketing: lazy(() => import("@/features/marketing/page")),
  auth: lazy(() => import("@/features/auth/page")),
  projects: lazy(() => import("@/features/projects/page")),
  plans: lazy(() => import("@/features/plan-revisions/page")),
  studio: lazy(() => import("@/features/studio/page")),
  requirements: lazy(() => import("@/features/requirements/page")),
};

const routes = new Map<string, ComponentType>([
  ...FEATURE_REGISTRY.marketing.publicRoutes.map(path => [path, pages.marketing] as const),
  ...FEATURE_REGISTRY.auth.publicRoutes.map(path => [path, pages.auth] as const),
  ...FEATURE_REGISTRY.projects.memberRoutes.map(path => [path, pages.projects] as const),
  ...FEATURE_REGISTRY["plan-revisions"].memberRoutes.map(path => [path, pages.plans] as const),
  ...FEATURE_REGISTRY.studio.memberRoutes.map(path => [path, pages.studio] as const),
  ...FEATURE_REGISTRY.requirements.memberRoutes.map(path => [path, pages.requirements] as const),
]);

function NotFound() {
  return <main><h1>Page not found</h1><a href="/">Return to BuildGen</a></main>;
}

export default function App() {
  const pathname = window.location.pathname.replace(/\/+$/, "") || "/";
  const Page = routes.get(pathname) ?? NotFound;
  const content = <Suspense fallback={<SessionLoadingScreen />}><Page /></Suspense>;
  return isMemberPath(pathname) ? <MemberLayout>{content}</MemberLayout> : content;
}
