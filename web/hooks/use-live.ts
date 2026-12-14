"use client";

import { useEffect, useRef, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";

/**
 * Connects to the server-sent `/api/events` stream and invalidates the relevant
 * queries whenever a real change arrives. Returns connection + staleness state so
 * the UI can show "live" versus "synced Ns ago" versus "offline" honestly.
 */
export function useLive() {
  const queryClient = useQueryClient();
  const [connected, setConnected] = useState(false);
  const [lastSync, setLastSync] = useState<string | null>(null);
  const lastFingerprint = useRef<string>("");

  useEffect(() => {
    let source: EventSource | null = null;
    try {
      source = new EventSource("/api/events");
    } catch {
      setConnected(false);
      return;
    }

    source.onopen = () => setConnected(true);
    source.onerror = () => setConnected(false);

    source.addEventListener("snapshot", (event) => {
      setConnected(true);
      setLastSync(new Date().toISOString());
      try {
        const data = JSON.parse((event as MessageEvent).data) as { fingerprint?: string };
        if (data.fingerprint && data.fingerprint !== lastFingerprint.current) {
          lastFingerprint.current = data.fingerprint;
          void queryClient.invalidateQueries({ queryKey: ["assessments"] });
          void queryClient.invalidateQueries({ queryKey: ["activity"] });
          void queryClient.invalidateQueries({ queryKey: ["overview"] });
        }
      } catch {
        // ignore malformed events
      }
    });

    source.addEventListener("heartbeat", () => {
      setConnected(true);
      setLastSync(new Date().toISOString());
    });

    return () => source?.close();
  }, [queryClient]);

  return { connected, lastSync };
}
