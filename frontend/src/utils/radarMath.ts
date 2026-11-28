import type { RadarDevice } from "../types/radar";

/**
 * Convert polar radar coordinates (angleDeg=0 at North/top) to Canvas (x, y).
 * Reference radar counts 0 -> 20 -> 40 ... -> 340 counter-clockwise around the bezel.
 */
export function polarToCartesian(
  cx: number,
  cy: number,
  radiusPx: number,
  angleDeg: number,
  counterClockwise = true
): { x: number; y: number } {
  const rad = ((angleDeg % 360) * Math.PI) / 180;
  const xOffset = counterClockwise ? -Math.sin(rad) : Math.sin(rad);
  const yOffset = -Math.cos(rad);
  return {
    x: cx + radiusPx * xOffset,
    y: cy + radiusPx * yOffset,
  };
}

/**
 * Angular distance in [0, 360) since the rotating sweep ray last crossed targetDeg.
 */
export function angularSweepDelta(sweepDeg: number, targetDeg: number): number {
  return ((sweepDeg - targetDeg) % 360 + 360) % 360;
}

/**
 * Compute CRT phosphor persistence glow intensity [0.34..1.0] based on angular delta.
 */
export function blipIntensityFromDelta(deltaDeg: number): number {
  return 0.34 + 0.66 * Math.exp(-deltaDeg / 95);
}

/**
 * Hit-test pointer coordinates against rendered radar blips.
 */
export function findHitDevice(
  devices: RadarDevice[],
  pointerX: number,
  pointerY: number,
  cx: number,
  cy: number,
  scopeRadius: number,
  hitRadiusPx = 20
): RadarDevice | null {
  let closest: RadarDevice | null = null;
  let bestDist = hitRadiusPx;
  for (const dev of devices) {
    const pos = polarToCartesian(cx, cy, dev.radius * scopeRadius, dev.angle_deg);
    const dist = Math.hypot(pointerX - pos.x, pointerY - pos.y);
    if (dist <= bestDist) {
      bestDist = dist;
      closest = dev;
    }
  }
  return closest;
}
