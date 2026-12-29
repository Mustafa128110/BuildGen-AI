import { useEffect, useMemo, useState } from "react";
import { captureValidation, readValidation, startValidation, type PreviewSnapshot, type SettledValidation } from "./validation-request";

export function useValidation(ownerId: string | undefined, projectId: string, planId: string,
  snapshot: PreviewSnapshot | null) {
  const [generation, setGeneration] = useState(0);
  const request = useMemo(() => captureValidation(ownerId, projectId, planId, snapshot),
    [ownerId, projectId, planId, snapshot]);
  const [settled, setSettled] = useState<SettledValidation>();

  useEffect(() => {
    if (request) return startValidation(request, generation, setSettled);
  }, [request, generation]);

  return {
    state: readValidation(request, generation, settled),
    structuralBlocked: request !== null && settled?.request === request
      && settled.state.status === "error" && settled.state.structural,
    retry: () => setGeneration(previous => previous + 1),
  };
}
