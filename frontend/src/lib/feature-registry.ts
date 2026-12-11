// Shared routing metadata only. Feature implementations never import one another.
export const FEATURE_REGISTRY = {
  marketing: { memberRoutes: [], publicRoutes: ["/"] },
  auth: { memberRoutes: [], publicRoutes: ["/sign-in", "/login"] },
  projects: { memberRoutes: ["/dashboard", "/projects"] },
  "plan-revisions": { memberRoutes: ["/plans"] },
  studio: { memberRoutes: ["/studio", "/cad"] },
  requirements: { memberRoutes: ["/requirements"] },
  drafting: { memberRoutes: [] },
} as const;

export type FeatureId = keyof typeof FEATURE_REGISTRY;
export const MEMBER_PATHS: readonly string[] = Object.values(FEATURE_REGISTRY).flatMap((feature) => [...feature.memberRoutes]);
export const PUBLIC_PATHS: readonly string[] = [...FEATURE_REGISTRY.marketing.publicRoutes, ...FEATURE_REGISTRY.auth.publicRoutes];

export function isMemberPath(pathname: string): boolean {
  return MEMBER_PATHS.some((path) => pathname === path || pathname.startsWith(`${path}/`));
}
