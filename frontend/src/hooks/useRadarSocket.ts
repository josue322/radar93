import { useCallback, useEffect, useRef, useState } from "react";
import type { RadarEventItem, RadarSnapshot } from "../types/radar";

export function useRadarSocket() {
  const [snapshot, setSnapshot] = useState<RadarSnapshot | null>(null);
  const [wsConnected, setWsConnected] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const wsRef = useRef<WebSocket | null>(null);
  const reconnectTimerRef = useRef<number | null>(null);

  const fetchInitialState = useCallback(async () => {
    try {
      const resp = await fetch("/api/state");
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      const data = (await resp.json()) as RadarSnapshot;
      setSnapshot(data);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Backend unreachable");
    }
  }, []);

  useEffect(() => {
    void fetchInitialState();
    let unmounted = false;
    let backoffMs = 800;

    const connect = () => {
      if (unmounted) return;
      const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
      const wsUrl = `${proto}//${window.location.host}/ws/radar`;
      const ws = new WebSocket(wsUrl);
      wsRef.current = ws;

      ws.onopen = () => {
        backoffMs = 800;
        setWsConnected(true);
        setError(null);
      };

      ws.onmessage = (msg) => {
        try {
          const payload = JSON.parse(msg.data) as
            | RadarSnapshot
            | { type: "scan_status"; is_scanning: boolean }
            | { type: "event"; event: RadarEventItem }
            | { type: "pong" };

          if (payload.type === "radar_snapshot") {
            setSnapshot(payload);
          } else if (payload.type === "scan_status") {
            setSnapshot((prev) => (prev ? { ...prev, is_scanning: payload.is_scanning } : prev));
          } else if (payload.type === "event") {
            setSnapshot((prev) =>
              prev
                ? {
                    ...prev,
                    events: [payload.event, ...prev.events].slice(0, 50),
                  }
                : prev
            );
          }
        } catch {
          // Ignore malformed keepalive frames
        }
      };

      ws.onclose = () => {
        setWsConnected(false);
        if (!unmounted) {
          reconnectTimerRef.current = window.setTimeout(connect, backoffMs);
          backoffMs = Math.min(backoffMs * 1.5, 6000);
        }
      };

      ws.onerror = () => {
        ws.close();
      };
    };

    connect();
    const heartbeat = window.setInterval(() => {
      if (wsRef.current?.readyState === WebSocket.OPEN) {
        wsRef.current.send("ping");
      }
    }, 15000);

    return () => {
      unmounted = true;
      window.clearInterval(heartbeat);
      if (reconnectTimerRef.current) window.clearTimeout(reconnectTimerRef.current);
      wsRef.current?.close();
    };
  }, [fetchInitialState]);

  const refreshState = useCallback(() => {
    void fetchInitialState();
  }, [fetchInitialState]);

  return { snapshot, wsConnected, error, refreshState };
}
