"use client";

import { TopBar } from "@/components/layout/TopBar";
import { InboxWorkspace } from "@/components/inbox/InboxWorkspace";

export default function ComplaintsPage() {
  return (
    <div className="flex h-full flex-col">
      <TopBar />
      <div className="flex flex-1 overflow-hidden">
        <InboxWorkspace filter="complaints" />
      </div>
    </div>
  );
}
