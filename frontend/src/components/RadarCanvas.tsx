import React, { useEffect, useMemo, useRef, useState } from "react";
import type { RadialMode, RadarDevice } from "../types/radar";
import {
  angularSweepDelta,
  blipIntensityFromDelta,
  findHitDevice,
  polarToCartesian,
} from "../utils/radarMath";

interface RadarCanvasProps {
  devices: RadarDevice[];
  selectedMac: string | null;
  onSelectDevice: (device: RadarDevice | null) => void;
  onContextAction: (device: RadarDevice, clientX: number, clientY: number) => void;
  sweepPaused: boolean;
  sweepSpeedDegPerSec: number;
  showOfflineGhosts: boolean;
  radialMode: RadialMode;
  onBlipSwept?: (device: RadarDevice) => void;
}

function drawReticleBrackets(
  ctx: CanvasRenderingContext2D,
  x: number,
  y: number,
  halfSize: number,
  arm: number,
  color: string,
  lineWidth = 1.6
) {
  ctx.save();
  ctx.strokeStyle = color;
  ctx.lineWidth = lineWidth;
  ctx.beginPath();
  // Top-left
  ctx.moveTo(x - halfSize, y - halfSize + arm);
  ctx.lineTo(x - halfSize, y - halfSize);
  ctx.lineTo(x - halfSize + arm, y - halfSize);
  // Top-right
  ctx.moveTo(x + halfSize - arm, y - halfSize);
  ctx.lineTo(x + halfSize, y - halfSize);
  ctx.lineTo(x + halfSize, y - halfSize + arm);
  // Bottom-right
  ctx.moveTo(x + halfSize, y + halfSize - arm);
  ctx.lineTo(x + halfSize, y + halfSize);
  ctx.lineTo(x + halfSize - arm, y + halfSize);
  // Bottom-left
  ctx.moveTo(x - halfSize + arm, y + halfSize);
  ctx.lineTo(x - halfSize, y + halfSize);
  ctx.lineTo(x - halfSize, y + halfSize - arm);
  ctx.stroke();
  ctx.restore();
}

function buildStaticScopeLayer(
  width: number,
  height: number,
  dpr: number,
  radialMode: RadialMode
): HTMLCanvasElement {
  const off = document.createElement("canvas");
  off.width = Math.max(1, Math.floor(width * dpr));
  off.height = Math.max(1, Math.floor(height * dpr));
  const ctx = off.getContext("2d");
  if (!ctx) return off;

  ctx.scale(dpr, dpr);
  const cx = width / 2;
  const cy = height / 2;
  const scopeRadius = Math.max(80, Math.min(width, height) * 0.42);

  // Outer deep obsidian CRT ambient vignette
  const bgGrad = ctx.createRadialGradient(cx, cy, scopeRadius * 0.05, cx, cy, Math.max(width, height) * 0.65);
  bgGrad.addColorStop(0, "#031507");
  bgGrad.addColorStop(0.68, "#020c04");
  bgGrad.addColorStop(1, "#010502");
  ctx.fillStyle = bgGrad;
  ctx.fillRect(0, 0, width, height);

  // Clip interior radar scope
  ctx.save();
  ctx.beginPath();
  ctx.arc(cx, cy, scopeRadius, 0, Math.PI * 2);
  ctx.clip();

  // Interior phosphor glow dish
  const dishGrad = ctx.createRadialGradient(cx, cy, 4, cx, cy, scopeRadius);
  dishGrad.addColorStop(0, "rgba(10, 46, 18, 0.55)");
  dishGrad.addColorStop(0.65, "rgba(4, 24, 9, 0.55)");
  dishGrad.addColorStop(1, "rgba(1, 10, 3, 0.92)");
  ctx.fillStyle = dishGrad;
  ctx.fillRect(cx - scopeRadius, cy - scopeRadius, scopeRadius * 2, scopeRadius * 2);

  // Warped organic interference / terrain wireframe mesh (signature texture from reference image)
  ctx.strokeStyle = "rgba(0, 255, 85, 0.085)";
  ctx.lineWidth = 0.8;
  const meshRings = 16;
  const meshSteps = 120;
  for (let rIdx = 1; rIdx <= meshRings; rIdx++) {
    const baseR = (rIdx / meshRings) * scopeRadius;
    ctx.beginPath();
    for (let s = 0; s <= meshSteps; s++) {
      const theta = (s / meshSteps) * Math.PI * 2;
      const warp =
        Math.sin(theta * 5 + rIdx * 0.7) * (scopeRadius * 0.016) +
        Math.cos(theta * 3 - rIdx * 0.45) * (scopeRadius * 0.012);
      const r = baseR + warp;
      const x = cx + r * Math.cos(theta);
      const y = cy + r * Math.sin(theta);
      if (s === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    }
    ctx.stroke();
  }

  for (let aIdx = 0; aIdx < 36; aIdx++) {
    const baseTheta = (aIdx / 36) * Math.PI * 2;
    ctx.beginPath();
    for (let step = 1; step <= 24; step++) {
      const frac = step / 24;
      const r = frac * scopeRadius;
      const thetaWarp = baseTheta + Math.sin(frac * 6 + aIdx * 0.5) * 0.055;
      const x = cx + r * Math.cos(thetaWarp);
      const y = cy + r * Math.sin(thetaWarp);
      if (step === 1) ctx.moveTo(cx, cy);
      ctx.lineTo(x, y);
    }
    ctx.stroke();
  }

  // 5 Concentric range rings
  const rings = [0.2, 0.4, 0.6, 0.8, 1.0];
  rings.forEach((ratio, idx) => {
    ctx.beginPath();
    ctx.arc(cx, cy, scopeRadius * ratio, 0, Math.PI * 2);
    ctx.strokeStyle = idx === rings.length - 1 ? "rgba(56, 255, 118, 0.85)" : "rgba(0, 255, 85, 0.30)";
    ctx.lineWidth = idx === rings.length - 1 ? 1.8 : 1.0;
    ctx.stroke();
  });

  // Radial spokes every 20 degrees matching degree bezel
  for (let deg = 0; deg < 360; deg += 20) {
    const end = polarToCartesian(cx, cy, scopeRadius, deg);
    ctx.beginPath();
    ctx.moveTo(cx, cy);
    ctx.lineTo(end.x, end.y);
    ctx.strokeStyle = deg % 60 === 0 ? "rgba(0, 255, 85, 0.28)" : "rgba(0, 255, 85, 0.16)";
    ctx.lineWidth = 0.95;
    ctx.stroke();
  }

  // Range ring scale labels along 0° axis
  const ringLabels =
    radialMode === "trust"
      ? ["GW", "TRUST", "WATCH", "UNK", "PERIM"]
      : ["GW", "3ms", "15ms", "55ms", "200ms+"];
  ctx.font = '500 9px "Fira Code", monospace';
  ctx.fillStyle = "rgba(125, 255, 165, 0.52)";
  ctx.textAlign = "left";
  ctx.textBaseline = "middle";
  rings.forEach((ratio, idx) => {
    if (idx === 0) return;
    const y = cy - scopeRadius * ratio + 9;
    ctx.fillText(ringLabels[idx], cx + 5, y);
  });

  ctx.restore();

  // Outer compass bezel ticks & numbers (0, 20, 40, ..., 340 counter-clockwise)
  ctx.save();
  for (let deg = 0; deg < 360; deg += 2) {
    const isMajor = deg % 20 === 0;
    const isMed = !isMajor && deg % 10 === 0;
    const tickLen = isMajor ? 8 : isMed ? 5 : 2.5;
    const inner = polarToCartesian(cx, cy, scopeRadius, deg);
    const outer = polarToCartesian(cx, cy, scopeRadius + tickLen, deg);
    ctx.beginPath();
    ctx.moveTo(inner.x, inner.y);
    ctx.lineTo(outer.x, outer.y);
    ctx.strokeStyle = isMajor ? "rgba(75, 255, 130, 0.95)" : "rgba(0, 255, 85, 0.45)";
    ctx.lineWidth = isMajor ? 1.5 : 0.85;
    ctx.stroke();

    if (isMajor) {
      const labelPos = polarToCartesian(cx, cy, scopeRadius + 19, deg);
      ctx.save();
      ctx.translate(labelPos.x, labelPos.y);
      ctx.rotate((-deg * Math.PI) / 180);
      ctx.font = '600 10px "Fira Code", monospace';
      ctx.fillStyle = "rgba(95, 255, 145, 0.9)";
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillText(String(deg), 0, 0);
      ctx.restore();
    }
  }
  ctx.restore();

  return off;
}

export const RadarCanvas: React.FC<RadarCanvasProps> = ({
  devices,
  selectedMac,
  onSelectDevice,
  onContextAction,
  sweepPaused,
  sweepSpeedDegPerSec,
  showOfflineGhosts,
  radialMode,
  onBlipSwept,
}) => {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const staticLayerRef = useRef<HTMLCanvasElement | null>(null);
  const sweepAngleRef = useRef<number>(226); // Starts near 226° aesthetic from reference
  const prevSweepRef = useRef<number>(226);
  const devicesRef = useRef<RadarDevice[]>(devices);
  const selectedMacRef = useRef<string | null>(selectedMac);
  const hoveredMacRef = useRef<string | null>(null);
  const pausedRef = useRef<boolean>(sweepPaused);
  const speedRef = useRef<number>(sweepSpeedDegPerSec);
  const ghostsRef = useRef<boolean>(showOfflineGhosts);
  const onBlipSweptRef = useRef(onBlipSwept);

  const [hoveredDevice, setHoveredDevice] = useState<{
    device: RadarDevice;
    x: number;
    y: number;
  } | null>(null);
  const [size, setSize] = useState<{ width: number; height: number }>({ width: 640, height: 640 });

  devicesRef.current = devices;
  selectedMacRef.current = selectedMac;
  pausedRef.current = sweepPaused;
  speedRef.current = sweepSpeedDegPerSec;
  ghostsRef.current = showOfflineGhosts;
  onBlipSweptRef.current = onBlipSwept;

  const visibleDevices = useMemo(
    () => (showOfflineGhosts ? devices : devices.filter((d) => d.is_online)),
    [devices, showOfflineGhosts]
  );

  // Observe container dimensions
  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;
    const ro = new ResizeObserver((entries) => {
      for (const entry of entries) {
        const w = Math.max(320, Math.floor(entry.contentRect.width));
        const h = Math.max(320, Math.floor(entry.contentRect.height));
        setSize({ width: w, height: h });
      }
    });
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  // Rebuild static scope cache on resize or radialMode change
  useEffect(() => {
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    staticLayerRef.current = buildStaticScopeLayer(size.width, size.height, dpr, radialMode);
  }, [size.width, size.height, radialMode]);

  // 60 FPS Render Loop
  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    canvas.width = Math.floor(size.width * dpr);
    canvas.height = Math.floor(size.height * dpr);

    let rafId = 0;
    let lastTs = performance.now();

    const renderFrame = (now: number) => {
      const dt = Math.min(0.1, (now - lastTs) / 1000);
      lastTs = now;

      if (!pausedRef.current) {
        prevSweepRef.current = sweepAngleRef.current;
        sweepAngleRef.current = (sweepAngleRef.current + speedRef.current * dt) % 360;
      }

      const w = size.width;
      const h = size.height;
      const cx = w / 2;
      const cy = h / 2;
      const scopeRadius = Math.max(80, Math.min(w, h) * 0.42);
      const sweepDeg = sweepAngleRef.current;

      ctx.save();
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, w, h);

      if (staticLayerRef.current) {
        ctx.drawImage(staticLayerRef.current, 0, 0, w, h);
      }

      // Draw rotating phosphor sweep wedge clipped inside scope
      ctx.save();
      ctx.beginPath();
      ctx.arc(cx, cy, scopeRadius - 1, 0, Math.PI * 2);
      ctx.clip();

      // Convert our counter-clockwise radar sweepDeg (0 = North) into standard canvas radians (0 = East)
      // Since polarToCartesian uses (-sin(rad), -cos(rad)), canvas angle is (-pi/2 - rad)
      const leadCanvasAngle = -Math.PI / 2 - (sweepDeg * Math.PI) / 180;
      const trailSpanRad = (62 * Math.PI) / 180;

      // Multi-slice exponential phosphor trail (works identically in all browsers without conic artifacts)
      const slices = 28;
      for (let i = 0; i < slices; i++) {
        const t0 = i / slices;
        const t1 = (i + 1) / slices;
        const a0 = leadCanvasAngle + t0 * trailSpanRad;
        const a1 = leadCanvasAngle + t1 * trailSpanRad;
        const alpha = Math.pow(1 - t0, 2.2) * 0.34;
        ctx.beginPath();
        ctx.moveTo(cx, cy);
        ctx.arc(cx, cy, scopeRadius, a0, a1, false);
        ctx.closePath();
        ctx.fillStyle = `rgba(0, 255, 85, ${alpha.toFixed(4)})`;
        ctx.fill();
      }

      // Razor-sharp incandescent leading sweep ray
      const rayTip = polarToCartesian(cx, cy, scopeRadius, sweepDeg);
      ctx.save();
      ctx.shadowColor = "#00ff66";
      ctx.shadowBlur = 14;
      ctx.beginPath();
      ctx.moveTo(cx, cy);
      ctx.lineTo(rayTip.x, rayTip.y);
      ctx.strokeStyle = "#d9ffe5";
      ctx.lineWidth = 2.0;
      ctx.stroke();
      ctx.restore();

      // Center origin phosphor dot
      ctx.beginPath();
      ctx.arc(cx, cy, 3.2, 0, Math.PI * 2);
      ctx.fillStyle = "#9effbd";
      ctx.fill();

      // Render target blips
      const activeList = ghostsRef.current
        ? devicesRef.current
        : devicesRef.current.filter((d) => d.is_online);

      for (const dev of activeList) {
        const pos = polarToCartesian(cx, cy, dev.radius * scopeRadius, dev.angle_deg);
        const delta = angularSweepDelta(sweepDeg, dev.angle_deg);
        const prevDelta = angularSweepDelta(prevSweepRef.current, dev.angle_deg);

        // Trigger sweep ping callback when beam crosses target
        if (!pausedRef.current && dev.is_online && prevDelta > 300 && delta < 40) {
          onBlipSweptRef.current?.(dev);
        }

        const intensity = dev.is_online ? blipIntensityFromDelta(delta) : 0.25;
        const isSelected = dev.raw_mac_id === selectedMacRef.current;
        const isHovered = dev.raw_mac_id === hoveredMacRef.current;
        const isBlocked = dev.trust_status === "blocked";
        const isAlert = dev.trust_status === "unknown" || dev.trust_status === "watchlist";

        if (!dev.is_online) {
          // Offline ghost marker
          ctx.beginPath();
          ctx.arc(pos.x, pos.y, 4, 0, Math.PI * 2);
          ctx.strokeStyle = "rgba(0, 255, 85, 0.35)";
          ctx.lineWidth = 1;
          ctx.stroke();
          if (isSelected || isHovered) {
            drawReticleBrackets(ctx, pos.x, pos.y, 12, 4, "rgba(0, 255, 85, 0.7)");
          }
          continue;
        }

        const coreRgb = isBlocked ? "255, 72, 72" : "0, 255, 85";
        const glowRadius = isSelected ? 18 : isBlocked ? 16 : 13;

        // Soft glowing phosphor halo
        const orbGrad = ctx.createRadialGradient(pos.x, pos.y, 0.5, pos.x, pos.y, glowRadius);
        orbGrad.addColorStop(0, `rgba(235, 255, 240, ${Math.min(1, intensity + 0.15)})`);
        orbGrad.addColorStop(0.28, `rgba(${coreRgb}, ${intensity})`);
        orbGrad.addColorStop(1, `rgba(${coreRgb}, 0)`);
        ctx.fillStyle = orbGrad;
        ctx.beginPath();
        ctx.arc(pos.x, pos.y, glowRadius, 0, Math.PI * 2);
        ctx.fill();

        // Crisp inner core
        ctx.beginPath();
        ctx.arc(pos.x, pos.y, dev.is_gateway ? 3.8 : 3.0, 0, Math.PI * 2);
        ctx.fillStyle = isBlocked ? "#ffd0d0" : "#ebfff0";
        ctx.fill();

        // Reticle brackets (exact signature look from reference image!)
        const showReticle =
          isSelected || isHovered || isBlocked || isAlert || delta < 75 || dev.is_gateway;
        if (showReticle) {
          const bracketColor = isBlocked
            ? "rgba(255, 72, 72, 0.95)"
            : isAlert
            ? `rgba(255, 195, 75, ${(0.45 + 0.55 * intensity).toFixed(2)})`
            : `rgba(80, 255, 130, ${(0.35 + 0.65 * intensity).toFixed(2)})`;
          const boxHalf = isSelected || isHovered ? 13 : 10;
          drawReticleBrackets(
            ctx,
            pos.x,
            pos.y,
            boxHalf,
            4,
            bracketColor,
            isSelected ? 2.0 : 1.4
          );
        }

        // Compact callout label on gateway, selected, hovered, or blocked targets
        if (isSelected || isHovered || isBlocked || dev.is_gateway) {
          const tag = dev.is_gateway ? `GW ${dev.ip}` : dev.display_name;
          ctx.font = '500 10px "Fira Code", monospace';
          ctx.fillStyle = isBlocked
            ? "rgba(255, 140, 140, 0.95)"
            : "rgba(185, 255, 205, 0.92)";
          ctx.textAlign = "left";
          ctx.textBaseline = "middle";
          ctx.fillText(tag.slice(0, 20), pos.x + 15, pos.y - 1);
        }
      }

      ctx.restore();
      ctx.restore();

      rafId = window.requestAnimationFrame(renderFrame);
    };

    rafId = window.requestAnimationFrame(renderFrame);
    return () => window.cancelAnimationFrame(rafId);
  }, [size.width, size.height, radialMode]);

  const getPointerCoords = (e: React.MouseEvent<HTMLCanvasElement>) => {
    const rect = e.currentTarget.getBoundingClientRect();
    return {
      x: e.clientX - rect.left,
      y: e.clientY - rect.top,
      cx: size.width / 2,
      cy: size.height / 2,
      scopeRadius: Math.max(80, Math.min(size.width, size.height) * 0.42),
    };
  };

  const handleMouseMove = (e: React.MouseEvent<HTMLCanvasElement>) => {
    const { x, y, cx, cy, scopeRadius } = getPointerCoords(e);
    const hit = findHitDevice(visibleDevices, x, y, cx, cy, scopeRadius, 20);
    hoveredMacRef.current = hit ? hit.raw_mac_id : null;
    if (hit) {
      setHoveredDevice({ device: hit, x, y });
    } else if (hoveredDevice !== null) {
      setHoveredDevice(null);
    }
  };

  const handleClick = (e: React.MouseEvent<HTMLCanvasElement>) => {
    const { x, y, cx, cy, scopeRadius } = getPointerCoords(e);
    const hit = findHitDevice(visibleDevices, x, y, cx, cy, scopeRadius, 22);
    onSelectDevice(hit);
  };

  const handleContextMenu = (e: React.MouseEvent<HTMLCanvasElement>) => {
    e.preventDefault();
    const { x, y, cx, cy, scopeRadius } = getPointerCoords(e);
    const hit = findHitDevice(visibleDevices, x, y, cx, cy, scopeRadius, 22);
    if (hit) {
      onSelectDevice(hit);
      onContextAction(hit, e.clientX, e.clientY);
    }
  };

  return (
    <div
      ref={containerRef}
      className="relative flex h-full w-full items-center justify-center overflow-hidden rounded-lg border border-[#00ff55]/25 bg-[#010702]"
    >
      <canvas
        ref={canvasRef}
        onMouseMove={handleMouseMove}
        onMouseLeave={() => {
          hoveredMacRef.current = null;
          setHoveredDevice(null);
        }}
        onClick={handleClick}
        onContextMenu={handleContextMenu}
        style={{ width: size.width, height: size.height }}
        className={`block ${hoveredDevice ? "cursor-pointer" : "cursor-crosshair"}`}
        aria-label="Radar táctico de dispositivos en red local"
      />

      {hoveredDevice && (
        <div
          className="pointer-events-none absolute z-20 rounded border border-[#00ff55]/50 bg-[#020d05]/95 px-2.5 py-1.5 font-mono-tabular text-xs shadow-[0_0_18px_rgba(0,255,85,0.2)]"
          style={{
            left: Math.min(size.width - 210, Math.max(12, hoveredDevice.x + 16)),
            top: Math.min(size.height - 80, Math.max(12, hoveredDevice.y - 12)),
          }}
        >
          <div className="font-semibold text-[#b8ffd0]">{hoveredDevice.device.display_name}</div>
          <div className="text-[11px] text-[#66e88e]">
            {hoveredDevice.device.ip} · {hoveredDevice.device.vendor}
          </div>
          <div className="text-[10px] text-[#00ff55]/80">
            AZM {Math.round(hoveredDevice.device.angle_deg)}° · RTT{" "}
            {hoveredDevice.device.latency_ms != null ? `${hoveredDevice.device.latency_ms} ms` : "--"}
          </div>
        </div>
      )}
    </div>
  );
};
