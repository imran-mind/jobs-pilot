"use client";

import { useState } from "react";

import { MatchesDashboard } from "@/components/matches/matches-dashboard";
import { PasteJobDialog } from "@/components/matches/paste-job-dialog";

export function MatchesPage() {
  const [pasting, setPasting] = useState(false);
  return (
    <>
      <MatchesDashboard onPasteJob={() => setPasting(true)} />
      <PasteJobDialog open={pasting} onOpenChange={setPasting} />
    </>
  );
}
