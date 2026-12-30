import type { StructuredBrief } from "@/shared/contracts/brief";
import { draftFromBrief } from "./model/draft";
import { writeRecovery, type RecoveryScope } from "./model/recovery";

export function stageUnconfirmedBrief(scope: RecoveryScope, brief: StructuredBrief) {
  return writeRecovery(scope, { draft: draftFromBrief(brief), sourceId: null, operation: null });
}
