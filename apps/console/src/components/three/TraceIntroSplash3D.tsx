import React, { useEffect, useRef, useState } from "react";
import * as THREE from "three";

const LETTERS = ["T", "R", "A", "C", "E"];

function createRoundedSquareShape(size: number, radius: number): THREE.Shape {
  const half = size / 2;
  const s = new THREE.Shape();
  s.moveTo(-half + radius, -half);
  s.lineTo(half - radius, -half);
  s.quadraticCurveTo(half, -half, half, -half + radius);
  s.lineTo(half, half - radius);
  s.quadraticCurveTo(half, half, half - radius, half);
  s.lineTo(-half + radius, half);
  s.quadraticCurveTo(-half, half, -half, half - radius);
  s.lineTo(-half, -half + radius);
  s.quadraticCurveTo(-half, -half, -half + radius, -half);
  return s;
}

function createGeometricTShape(): THREE.Shape {
  const s = new THREE.Shape();
  // Centered architectural geometric T (total width 1.62, total height 1.76)
  s.moveTo(-0.81, 0.88);
  s.lineTo(0.81, 0.88);
  s.lineTo(0.81, 0.44);
  s.lineTo(0.22, 0.44);
  s.lineTo(0.22, -0.88);
  s.lineTo(-0.22, -0.88);
  s.lineTo(-0.22, 0.44);
  s.lineTo(-0.81, 0.44);
  s.closePath();
  return s;
}

function createEllipseArcTube(
  rx: number,
  ry: number,
  startAngle: number,
  endAngle: number,
  clockwise: boolean,
  tubeRadius: number
): THREE.TubeGeometry {
  const curve2d = new THREE.EllipseCurve(0, 0, rx, ry, startAngle, endAngle, clockwise, 0);
  const pts2d = curve2d.getPoints(48);
  const pts3d = pts2d.map((p) => new THREE.Vector3(p.x, p.y, 0));
  const spline = new THREE.CatmullRomCurve3(pts3d);
  return new THREE.TubeGeometry(spline, 48, tubeRadius, 12, false);
}

export function TraceIntroSplash3D({ onComplete }: { onComplete: () => void }) {
  const canvasHostRef = useRef<HTMLDivElement | null>(null);
  const [exiting, setExiting] = useState(false);

  useEffect(() => {
    const fadeTimer = window.setTimeout(() => setExiting(true), 4500);
    const doneTimer = window.setTimeout(() => onComplete(), 5200);
    return () => {
      window.clearTimeout(fadeTimer);
      window.clearTimeout(doneTimer);
    };
  }, [onComplete]);

  useEffect(() => {
    const host = canvasHostRef.current;
    if (!host) return;

    let renderer: THREE.WebGLRenderer;
    try {
      renderer = new THREE.WebGLRenderer({
        antialias: true,
        alpha: true,
        powerPreference: "high-performance",
      });
    } catch {
      return;
    }

    const w = host.clientWidth || 380;
    const h = host.clientHeight || 270;
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.setSize(w, h);
    renderer.setClearColor(0x000000, 0);
    host.innerHTML = "";
    host.appendChild(renderer.domElement);

    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(40, w / h, 0.1, 100);
    camera.position.set(0, 0.3, 10.0);

    scene.add(new THREE.AmbientLight(0xffffff, 1.55));
    const keyLight = new THREE.DirectionalLight(0xffffff, 1.95);
    keyLight.position.set(4, 6, 7);
    scene.add(keyLight);

    const skyFill = new THREE.PointLight(0x38bdf8, 2.8, 22);
    skyFill.position.set(-3.5, 2.5, 4.5);
    scene.add(skyFill);

    const cobaltRim = new THREE.PointLight(0x0284c7, 2.2, 20);
    cobaltRim.position.set(3.5, -2.5, 4);
    scene.add(cobaltRim);

    const logoGroup = new THREE.Group();
    scene.add(logoGroup);

    // 1. Exact Beveled Rounded-Square Bright-Blue Tile (mirrors TraceLogoMark & favicon.svg)
    const tileGeom = new THREE.ExtrudeGeometry(createRoundedSquareShape(3.35, 0.88), {
      depth: 0.26,
      bevelEnabled: true,
      bevelThickness: 0.08,
      bevelSize: 0.07,
      bevelSegments: 5,
    });
    tileGeom.center();
    const tileMat = new THREE.MeshPhysicalMaterial({
      color: 0x0ea5e9,
      emissive: 0x0284c7,
      emissiveIntensity: 0.26,
      roughness: 0.18,
      metalness: 0.12,
      clearcoat: 1.0,
      clearcoatRoughness: 0.1,
    });
    const tileMesh = new THREE.Mesh(tileGeom, tileMat);
    tileMesh.position.z = -0.14;
    logoGroup.add(tileMesh);

    // 2. Interconnected Tilted Elliptical Orbit + Broken/Intercepted Path (exact match to SVG rotate(-24))
    const orbitGroup = new THREE.Group();
    orbitGroup.rotation.z = 0.42; // SVG -24deg in Y-down corresponds to +24deg CCW in Three.js Y-up
    orbitGroup.position.z = 0.14;
    logoGroup.add(orbitGroup);

    const continuousMat = new THREE.MeshStandardMaterial({
      color: 0xe0f2fe,
      emissive: 0xbae6fd,
      emissiveIntensity: 0.35,
      roughness: 0.2,
    });
    const continuousOrbit = new THREE.Mesh(
      createEllipseArcTube(1.42, 0.9, 0.14, Math.PI * 1.44, false, 0.075),
      continuousMat
    );
    orbitGroup.add(continuousOrbit);

    // Broken / intercepted dashed segments along the lower-right gap
    const brokenMat = new THREE.MeshStandardMaterial({
      color: 0x7dd3fc,
      emissive: 0x38bdf8,
      emissiveIntensity: 0.3,
      roughness: 0.25,
    });
    for (const [a0, a1] of [
      [-0.36, -0.22],
      [-0.56, -0.43],
      [-0.78, -0.64],
    ]) {
      const dash = new THREE.Mesh(createEllipseArcTube(1.42, 0.9, a0, a1, true, 0.068), brokenMat);
      orbitGroup.add(dash);
    }

    // Crisp Perpendicular White Intercept Stop Bar halting the broken branch
    const stopBar = new THREE.Mesh(
      new THREE.BoxGeometry(0.11, 0.42, 0.12),
      new THREE.MeshStandardMaterial({ color: 0xffffff, emissive: 0xe0f2fe, emissiveIntensity: 0.4 })
    );
    stopBar.position.set(Math.cos(-1.02) * 1.42, Math.sin(-1.02) * 0.9, 0.02);
    stopBar.rotation.z = -0.35;
    orbitGroup.add(stopBar);

    // Orbiting AI Agent & Tool Satellite Spheres on the ellipse
    const agentNode = new THREE.Mesh(
      new THREE.SphereGeometry(0.14, 20, 20),
      new THREE.MeshStandardMaterial({ color: 0xffffff, emissive: 0xe0f2fe, emissiveIntensity: 0.5 })
    );
    const toolNode = new THREE.Mesh(
      new THREE.SphereGeometry(0.12, 20, 20),
      new THREE.MeshStandardMaterial({ color: 0xbae6fd, emissive: 0x38bdf8, emissiveIntensity: 0.4 })
    );
    orbitGroup.add(agentNode, toolNode);

    // 3. Central Extruded Geometric T (Control Point) with Sky-Blue Cutout Halo
    const tHaloGeom = new THREE.ExtrudeGeometry(createGeometricTShape(), {
      depth: 0.14,
      bevelEnabled: true,
      bevelThickness: 0.05,
      bevelSize: 0.075,
      bevelSegments: 3,
    });
    tHaloGeom.center();
    const tHalo = new THREE.Mesh(
      tHaloGeom,
      new THREE.MeshStandardMaterial({ color: 0x0284c7, emissive: 0x0284c7, emissiveIntensity: 0.35 })
    );
    tHalo.position.z = 0.17;
    logoGroup.add(tHalo);

    const tGeom = new THREE.ExtrudeGeometry(createGeometricTShape(), {
      depth: 0.22,
      bevelEnabled: true,
      bevelThickness: 0.035,
      bevelSize: 0.025,
      bevelSegments: 4,
    });
    tGeom.center();
    const tMesh = new THREE.Mesh(
      tGeom,
      new THREE.MeshStandardMaterial({
        color: 0xffffff,
        emissive: 0xf0f9ff,
        emissiveIntensity: 0.22,
        roughness: 0.12,
        metalness: 0.08,
      })
    );
    tMesh.position.z = 0.26;
    logoGroup.add(tMesh);

    // 4. Incoming Rogue Payload Deflected at Intercept Bar + Sky-Blue Shockwave Pulse
    const rogueMat = new THREE.MeshBasicMaterial({ color: 0xf43f5e, transparent: true, opacity: 0 });
    const rogueShard = new THREE.Mesh(new THREE.OctahedronGeometry(0.14, 0), rogueMat);
    logoGroup.add(rogueShard);

    const pulseMat = new THREE.MeshBasicMaterial({
      color: 0x38bdf8,
      transparent: true,
      opacity: 0,
      side: THREE.DoubleSide,
    });
    const pulseRing = new THREE.Mesh(new THREE.RingGeometry(1.1, 1.28, 48), pulseMat);
    pulseRing.position.z = 0.2;
    logoGroup.add(pulseRing);

    const start = performance.now();
    let animId = 0;

    const animate = (now: number) => {
      const elapsed = (now - start) / 1000;
      const introEase = Math.min(1, elapsed / 1.5);
      const easeOut = 1 - Math.pow(1 - introEase, 3);

      // Smooth cinematic zoom in from depth
      camera.position.z = 10.2 - easeOut * 3.7;
      camera.position.y = 0.4 - easeOut * 0.22;
      camera.lookAt(0, 0, 0);

      // Smooth 3D turn & gentle floating breath
      logoGroup.rotation.y = (1 - easeOut) * -1.15 + Math.sin(elapsed * 1.4) * 0.14;
      logoGroup.rotation.x = (1 - easeOut) * 0.42 + Math.cos(elapsed * 1.1) * 0.06;
      logoGroup.scale.setScalar(0.62 + easeOut * 0.38);

      // Satellites travel along the continuous trusted ellipse arc
      const sweep1 = 0.2 + ((elapsed * 0.48) % 1) * (Math.PI * 1.25);
      agentNode.position.set(Math.cos(sweep1) * 1.42, Math.sin(sweep1) * 0.9, 0.03);
      const sweep2 = 0.2 + (((elapsed * 0.48) + 0.52) % 1) * (Math.PI * 1.25);
      toolNode.position.set(Math.cos(sweep2) * 1.42, Math.sin(sweep2) * 0.9, 0.03);

      // Deflection moment (1.4s -> 2.4s)
      if (elapsed > 1.0 && elapsed < 2.1) {
        const k = (elapsed - 1.0) / 1.1;
        rogueShard.position.set(2.5 - k * 1.55, -1.55 + k * 0.65, 0.35);
        rogueShard.rotation.z += 0.14;
        rogueMat.opacity = 0.95;
      } else if (elapsed >= 2.1) {
        const post = elapsed - 2.1;
        rogueShard.position.set(0.95 + post * 1.4, -0.9 - post * 1.2, 0.35);
        rogueMat.opacity = Math.max(0, 0.95 - post * 2.2);
        pulseRing.scale.setScalar(0.9 + post * 1.9);
        pulseMat.opacity = Math.max(0, 0.72 - post * 0.85);
      }

      renderer.render(scene, camera);
      animId = requestAnimationFrame(animate);
    };

    animId = requestAnimationFrame(animate);

    return () => {
      cancelAnimationFrame(animId);
      renderer.dispose();
    };
  }, []);

  function skipNow() {
    setExiting(true);
    window.setTimeout(onComplete, 350);
  }

  return (
    <div
      className={`fixed inset-0 z-50 flex flex-col items-center justify-center bg-gradient-to-b from-white via-[#F0F8FF] to-[#DBEAFE] transition-all duration-700 ease-out ${
        exiting ? "pointer-events-none scale-105 opacity-0" : "scale-100 opacity-100"
      }`}
    >
      <div className="trace-grid-bg pointer-events-none absolute inset-0 opacity-60" />

      <div className="trace-3d-stage relative z-10 flex flex-col items-center">
        <div ref={canvasHostRef} className="h-[250px] w-[350px] sm:h-[280px] sm:w-[400px]" />

        {/* TRACE Wordmark Appearing Directly Below the 3D Emblem */}
        <div className="-mt-1 flex items-center gap-3.5 sm:gap-4">
          {LETTERS.map((letter, idx) => (
            <span
              key={letter}
              style={{ animationDelay: `${1.4 + idx * 0.2}s` }}
              className="animate-trace-letter text-4xl font-black tracking-[0.2em] text-slate-900 drop-shadow-[0_6px_18px_rgba(2,132,199,0.22)] sm:text-5xl"
            >
              {letter}
            </span>
          ))}
        </div>

        <p
          style={{ animationDelay: "2.65s" }}
          className="animate-trace-fade-up mt-3 font-mono text-[11px] font-semibold uppercase tracking-[0.26em] text-[#0284C7]"
        >
          Trust · Risk · Action Control Engine
        </p>
      </div>

      <button
        type="button"
        onClick={skipNow}
        className="absolute bottom-7 right-7 z-20 rounded-full border border-sky-200 bg-white/85 px-3.5 py-1.5 text-[11px] font-semibold text-slate-500 shadow-sm transition hover:border-sky-400 hover:text-[#0284C7]"
      >
        Skip
      </button>
    </div>
  );
}
