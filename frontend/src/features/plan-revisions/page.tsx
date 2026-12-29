import { useAuth } from "@/features/auth/client";
import { requirementsLink } from "@/shared/contracts/brief";
import { useEffect, useState } from "react";
import { planClient } from "./client";
import type { Project, ProjectSummary, SavedPlan } from "./contracts";
import { PlanEditor } from "./plan-editor";
import { NamedForm } from "./workspace-forms";
import "./workspace.css";

const link = "text-blue-800 underline underline-offset-2";

type Workspace =
  | { kind: "catalogue"; projects: ProjectSummary[] }
  | { kind: "project"; project: Project; plan: SavedPlan | null };

const projectLink = (id: string) => `/plans?project=${encodeURIComponent(id)}`;
const planLink = (id: string) => `/plans?plan=${encodeURIComponent(id)}`;

async function openWorkspace(planId: string | null, projectId: string | null): Promise<Workspace> {
  if (planId) {
    const plan = await planClient.plan(planId);
    return { kind: "project", project: await planClient.project(plan.projectId), plan };
  }
  if (projectId) return { kind: "project", project: await planClient.project(projectId), plan: null };
  return { kind: "catalogue", projects: await planClient.listProjects() };
}

function ProjectWorkspace({ initial, plan }: { initial: Project; plan: SavedPlan | null }) {
  const { user } = useAuth();
  const [project, setProject] = useState(initial);
  const [notice, setNotice] = useState("");
  return (
    <div className="plan-project grid gap-8">
      <aside className="grid content-start gap-5 border border-[#212121]/20 bg-white/60 p-4">
        <h1 className="font-serif text-2xl">{project.name}</h1>
        <nav aria-label="Project plans">
          <ul className="grid gap-2">
            {project.plans.map(item => <li key={item.id}><a className={link}
              href={planLink(item.id)} aria-current={plan?.id === item.id ? "page" : undefined}>{item.name}</a></li>)}
          </ul>
        </nav>
        <NamedForm label="Plan name" actionLabel="Add plan" onCreate={async name => {
          const created = await planClient.createPlan(project.id, name);
          setProject(previous => ({ ...previous, plans: [...previous.plans, created] }));
          setNotice("Plan created.");
        }} />
        <a className="text-blue-800 w-fit border-b border-[#3B60C5]" href={requirementsLink(project.id)}>Brief &amp; Requirements</a>
        {notice && <p role="status">{notice}</p>}
      </aside>
      {plan ? <PlanEditor key={`${user?.id ?? ""}:${plan.id}`} plan={plan} briefs={project.briefVersions}
        unreadableBriefs={project.unreadableBriefVersions ?? []} ownerId={user?.id} /> : <p>Select a plan to open its draft and revision history.</p>}
    </div>
  );
}

export default function PlansPage() {
  const query = new URLSearchParams(window.location.search);
  const planId = query.get("plan");
  const projectId = query.get("project");
  const [workspace, setWorkspace] = useState<Workspace | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    void openWorkspace(planId, projectId).then(result => {
      if (active) setWorkspace(result);
    }).catch(cause => {
      if (active) setError(cause instanceof Error ? cause.message : "Could not open your saved plans.");
    });
    return () => { active = false; };
  }, [planId, projectId]);

  return (
    <main className="plan-workspace tactile-editorial-root min-h-screen">
      <div className="plan-shell grid gap-6">
        <nav aria-label="BuildGen navigation" className="flex gap-4">
          <a className={link} href="/studio">Studio</a>
          <a className={link} href="/plans">Saved plans</a>
        </nav>
        {error && <div className="grid gap-2">
          <p role="alert" className="text-red-800">{error}</p>
          <button type="button" className="w-fit border border-slate-500 bg-white px-3 py-1.5"
            onClick={() => window.location.reload()}>Retry opening saved plans</button>
        </div>}
        {!error && !workspace && <p role="status">Loading saved plans…</p>}
        {workspace?.kind === "catalogue" && (
          <section className="grid max-w-lg gap-4">
            <h1 className="font-serif text-3xl">Saved plans</h1>
            <NamedForm label="Project name" actionLabel="Create project" onCreate={async name => {
              const created = await planClient.createProject(name);
              window.location.assign(planLink(created.plans[0].id));
            }} />
            {workspace.projects.length > 0 ? <ul className="grid gap-2">
              {workspace.projects.map(item => <li key={item.id}><a className={link} href={projectLink(item.id)}>{item.name}</a></li>)}
            </ul> : <p>Create a project to start saving plans.</p>}
          </section>
        )}
        {workspace?.kind === "project" && <ProjectWorkspace initial={workspace.project} plan={workspace.plan} />}
      </div>
    </main>
  );
}
