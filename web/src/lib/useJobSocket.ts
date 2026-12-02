"use client";

import { useEffect, useRef } from "react";
import { wsUrl } from "./api";
import type { Job } from "./types";

export interface JobEvent {
  event: "state" | "created" | "started" | "progress" | "finished" | "cancelled" | "queue" | "error";
  job?: Job;
  message?: string;
}

/** Assina /ws/jobs/{id}; reconecta enquanto o job nao terminar. */
export function useJobSocket(id: string | null, onEvent: (e: JobEvent) => void): void {
  const handler = useRef(onEvent);
  handler.current = onEvent;

  useEffect(() => {
    if (!id) return;
    let ws: WebSocket | null = null;
    let ping: ReturnType<typeof setInterval> | undefined;
    let retry: ReturnType<typeof setTimeout> | undefined;
    let closed = false;
    let finished = false;

    const connect = () => {
      ws = new WebSocket(wsUrl(id));
      ws.onmessage = (msg) => {
        if (msg.data === "pong") return;
        try {
          const ev = JSON.parse(msg.data) as JobEvent;
          if (ev.job && ["completed", "failed", "cancelled"].includes(ev.job.status)) finished = true;
          handler.current(ev);
        } catch {
          /* ignora */
        }
      };
      ws.onopen = () => {
        ping = setInterval(() => ws?.readyState === WebSocket.OPEN && ws.send("ping"), 25000);
      };
      ws.onclose = () => {
        if (ping) clearInterval(ping);
        if (!closed && !finished) retry = setTimeout(connect, 3000);
      };
    };
    connect();
    return () => {
      closed = true;
      if (ping) clearInterval(ping);
      if (retry) clearTimeout(retry);
      ws?.close();
    };
  }, [id]);
}
