import { describe, expect, it } from "vitest";
import type { RadarDevice } from "../types/radar";
import {
  angularSweepDelta,
  blipIntensityFromDelta,
  findHitDevice,
  polarToCartesian,
} from "../utils/radarMath";

describe("radarMath geometry", () => {
  it("maps 0 deg to top north and 90 deg CCW to west", () => {
    const north = polarToCartesian(200, 200, 100, 0);
    expect(Math.round(north.x)).toBe(200);
    expect(Math.round(north.y)).toBe(100);

    const ninety = polarToCartesian(200, 200, 100, 90);
    expect(Math.round(ninety.x)).toBe(100);
    expect(Math.round(ninety.y)).toBe(200);
  });

  it("computes phosphor persistence decay accurately", () => {
    expect(angularSweepDelta(10, 350)).toBe(20);
    expect(blipIntensityFromDelta(0)).toBeCloseTo(1.0, 4);
    expect(blipIntensityFromDelta(180)).toBeLessThan(0.5);
  });

  it("hit-tests clicked radar blips cleanly", () => {
    const mockDevice: RadarDevice = {
      mac: "AA:BB:CC:DD:EE:FF",
      raw_mac_id: "AA:BB:CC:DD:EE:FF",
      ip: "192.168.18.42",
      hostname: "iPhone",
      custom_alias: "",
      display_name: "iPhone",
      vendor: "Apple",
      device_type: "phone",
      trust_status: "unknown",
      is_online: true,
      is_gateway: false,
      is_local_host: false,
      latency_ms: 12,
      min_latency_ms: 10,
      max_latency_ms: 15,
      open_ports: [],
      services: [],
      os_guess: "",
      discovery_sources: ["arp_native"],
      local_fw_blocked: false,
      router_blocked: false,
      notes: "",
      first_seen: null,
      last_seen: null,
      angle_deg: 180,
      radius: 0.5,
    };
    // 180° at radius 0.5 of 200px scope around (250,250) -> (250, 350)
    const hit = findHitDevice([mockDevice], 254, 347, 250, 250, 200, 20);
    expect(hit?.raw_mac_id).toBe("AA:BB:CC:DD:EE:FF");

    const miss = findHitDevice([mockDevice], 100, 100, 250, 250, 200, 20);
    expect(miss).toBeNull();
  });
});
