import { useEffect, useRef } from "react";

export function useDirtyPageWarning(dirty: boolean) {
  const allowPageExit = useRef(false);
  useEffect(() => {
    if (!dirty) return;
    function preventLoss(event: BeforeUnloadEvent) {
      if (!allowPageExit.current) event.preventDefault();
    }
    window.addEventListener("beforeunload", preventLoss);
    return () => window.removeEventListener("beforeunload", preventLoss);
  }, [dirty]);
  return allowPageExit;
}
