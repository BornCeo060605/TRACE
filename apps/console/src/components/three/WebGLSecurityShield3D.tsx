import React, { useEffect, useRef, useState } from "react";
import * as THREE from "three";

export type HeroDefenseMode = "ALLOW" | "BLOCK" | "HUMAN_APPROVAL";

export function WebGLSecurityShield3D({
  mode,
  attackTriggerCount = 0,
}: {
  mode: HeroDefenseMode;
  attackTriggerCount?: number;
}) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const modeRef = useRef<HeroDefenseMode>(mode);
  const pulseTriggerRef = useRef(0);
  const [webglFailed, setWebglFailed] = useState(false);

  useEffect(() => {
    modeRef.current = mode;
    pulseTriggerRef.current += 1;
  }, [mode, attackTriggerCount]);

  useEffect(() => {
    const container = containerRef.current;
    if (!container) return;

    let renderer: THREE.WebGLRenderer;
    try {
      renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, powerPreference: "high-performance" });
    } catch {
      setWebglFailed(true);
      return;
    }

    const width = container.clientWidth || 560;
    const height = container.clientHeight || 420;
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.setSize(width, height);
    renderer.setClearColor(0x000000, 0);
    container.innerHTML = "";
    container.appendChild(renderer.domElement);

    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(40, width / height, 0.1, 100);
    camera.position.set(0, 1.35, 8.6);
    camera.lookAt(0, 0, 0);

    // Bright studio lighting tailored for crisp white & sky-blue materials
    const ambient = new THREE.AmbientLight(0xffffff, 1.35);
    scene.add(ambient);

    const keyLight = new THREE.DirectionalLight(0xffffff, 1.8);
    keyLight.position.set(5, 8, 6);
    scene.add(keyLight);

    const skyFill = new THREE.PointLight(0x38bdf8, 2.4, 24);
    skyFill.position.set(-4, 2, 4);
    scene.add(skyFill);

    const cobaltRim = new THREE.PointLight(0x2563eb, 1.8, 22);
    cobaltRim.position.set(4, -2, 3);
    scene.add(cobaltRim);

    const rootGroup = new THREE.Group();
    scene.add(rootGroup);

    // Subtle floating isometric base disc
    const baseDiscMat = new THREE.MeshStandardMaterial({
      color: 0xffffff,
      roughness: 0.25,
      metalness: 0.08,
      transparent: true,
      opacity: 0.92,
    });
    const baseDisc = new THREE.Mesh(new THREE.CylinderGeometry(2.3, 2.55, 0.18, 48), baseDiscMat);
    baseDisc.position.y = -1.65;
    rootGroup.add(baseDisc);

    const baseGlowRing = new THREE.Mesh(
      new THREE.TorusGeometry(2.42, 0.03, 16, 72),
      new THREE.MeshBasicMaterial({ color: 0x38bdf8, transparent: true, opacity: 0.65 })
    );
    baseGlowRing.rotation.x = Math.PI / 2;
    baseGlowRing.position.y = -1.55;
    rootGroup.add(baseGlowRing);

    // Centerpiece: TRACE Crystalline Core + Geodesic Lattice + Dual Gyroscopes
    const shieldGroup = new THREE.Group();
    rootGroup.add(shieldGroup);

    const coreMat = new THREE.MeshPhysicalMaterial({
      color: 0x0ea5e9,
      emissive: 0x0284c7,
      emissiveIntensity: 0.22,
      roughness: 0.15,
      metalness: 0.15,
      clearcoat: 1.0,
      clearcoatRoughness: 0.1,
      transparent: true,
      opacity: 0.9,
    });
    const coreCrystal = new THREE.Mesh(new THREE.IcosahedronGeometry(1.05, 0), coreMat);
    shieldGroup.add(coreCrystal);

    const latticeMat = new THREE.MeshBasicMaterial({
      color: 0xe0f2fe,
      wireframe: true,
      transparent: true,
      opacity: 0.72,
    });
    const latticeCage = new THREE.Mesh(new THREE.IcosahedronGeometry(1.24, 1), latticeMat);
    shieldGroup.add(latticeCage);

    const ringMatA = new THREE.MeshStandardMaterial({
      color: 0x0284c7,
      roughness: 0.22,
      metalness: 0.35,
    });
    const gyroRingA = new THREE.Mesh(new THREE.TorusGeometry(1.62, 0.045, 16, 80), ringMatA);
    gyroRingA.rotation.x = Math.PI / 3;
    shieldGroup.add(gyroRingA);

    const ringMatB = new THREE.MeshStandardMaterial({
      color: 0xbae6fd,
      roughness: 0.18,
      metalness: 0.25,
    });
    const gyroRingB = new THREE.Mesh(new THREE.TorusGeometry(1.88, 0.032, 16, 80), ringMatB);
    gyroRingB.rotation.y = Math.PI / 4;
    gyroRingB.rotation.x = -Math.PI / 5;
    shieldGroup.add(gyroRingB);

    // Expanding deflection shockwave sphere/ring when BLOCK fires
    const shockwaveMat = new THREE.MeshBasicMaterial({
      color: 0x38bdf8,
      transparent: true,
      opacity: 0,
      side: THREE.DoubleSide,
    });
    const shockwaveRing = new THREE.Mesh(new THREE.RingGeometry(0.9, 1.15, 48), shockwaveMat);
    shockwaveRing.position.set(-0.95, 0, 0.4);
    shockwaveRing.rotation.y = Math.PI / 2;
    rootGroup.add(shockwaveRing);

    // Left Orbit Node: AI Agent Core
    const agentGroup = new THREE.Group();
    agentGroup.position.set(-3.15, 0.25, 0.15);
    rootGroup.add(agentGroup);

    const agentCore = new THREE.Mesh(
      new THREE.OctahedronGeometry(0.54, 0),
      new THREE.MeshStandardMaterial({
        color: 0xffffff,
        emissive: 0x38bdf8,
        emissiveIntensity: 0.28,
        roughness: 0.2,
        metalness: 0.18,
      })
    );
    agentGroup.add(agentCore);

    const agentHalo = new THREE.Mesh(
      new THREE.TorusGeometry(0.76, 0.025, 12, 48),
      new THREE.MeshBasicMaterial({ color: 0x0ea5e9, transparent: true, opacity: 0.6 })
    );
    agentHalo.rotation.x = Math.PI / 2.4;
    agentGroup.add(agentHalo);

    // Right Orbit Node: Protected Enterprise Tool Vault
    const vaultGroup = new THREE.Group();
    vaultGroup.position.set(3.15, 0.25, 0.15);
    rootGroup.add(vaultGroup);

    const vaultCubeMat = new THREE.MeshStandardMaterial({
      color: 0xf8fafc,
      emissive: 0x0284c7,
      emissiveIntensity: 0.1,
      roughness: 0.25,
      metalness: 0.15,
    });
    for (let i = 0; i < 3; i++) {
      const bar = new THREE.Mesh(new THREE.BoxGeometry(0.82, 0.24, 0.68), vaultCubeMat);
      bar.position.y = (i - 1) * 0.32;
      vaultGroup.add(bar);
    }
    const vaultEdge = new THREE.Mesh(
      new THREE.BoxGeometry(0.9, 0.98, 0.76),
      new THREE.MeshBasicMaterial({
        color: 0x0ea5e9,
        wireframe: true,
        transparent: true,
        opacity: 0.35,
      })
    );
    vaultGroup.add(vaultEdge);

    // Flowing Data Packets along 3D curves
    interface Packet {
      mesh: THREE.Mesh;
      mat: THREE.MeshBasicMaterial;
      progress: number;
      speed: number;
      offsetY: number;
      offsetZ: number;
    }

    const packets: Packet[] = Array.from({ length: 10 }, (_, idx) => {
      const mat = new THREE.MeshBasicMaterial({ color: 0x0284c7, transparent: true, opacity: 0.9 });
      const mesh = new THREE.Mesh(new THREE.SphereGeometry(0.085, 16, 16), mat);
      rootGroup.add(mesh);
      return {
        mesh,
        mat,
        progress: idx / 10,
        speed: 0.0065 + (idx % 3) * 0.0012,
        offsetY: ((idx % 3) - 1) * 0.26,
        offsetZ: (idx % 2 === 0 ? 1 : -1) * 0.18,
      };
    });

    // Pointer interactivity
    const pointer = { x: 0, y: 0 };
    const onPointerMove = (e: PointerEvent) => {
      const rect = container.getBoundingClientRect();
      pointer.x = ((e.clientX - rect.left) / Math.max(1, rect.width) - 0.5) * 2;
      pointer.y = ((e.clientY - rect.top) / Math.max(1, rect.height) - 0.5) * 2;
    };
    container.addEventListener("pointermove", onPointerMove);

    const resizeObserver = new ResizeObserver(() => {
      if (!container) return;
      const w = container.clientWidth || 560;
      const h = container.clientHeight || 420;
      camera.aspect = w / h;
      camera.updateProjectionMatrix();
      renderer.setSize(w, h);
    });
    resizeObserver.observe(container);

    let animId = 0;
    let time = 0;
    let shockScale = 1;
    let shockAlpha = 0;
    let lastTrigger = pulseTriggerRef.current;

    const animate = () => {
      time += 0.016;
      const currentMode = modeRef.current;

      if (pulseTriggerRef.current !== lastTrigger) {
        lastTrigger = pulseTriggerRef.current;
        shockScale = 0.6;
        shockAlpha = 0.92;
      }

      // Smooth pointer rotation on whole scene
      rootGroup.rotation.y += (pointer.x * 0.26 - rootGroup.rotation.y) * 0.05;
      rootGroup.rotation.x += (pointer.y * 0.16 - rootGroup.rotation.x) * 0.05;

      // Shield & gyroscope rotation
      shieldGroup.position.y = Math.sin(time * 1.4) * 0.1;
      coreCrystal.rotation.y += 0.008;
      coreCrystal.rotation.x += 0.004;
      latticeCage.rotation.y -= 0.006;
      gyroRingA.rotation.z += 0.012;
      gyroRingB.rotation.z -= 0.009;
      gyroRingB.rotation.y += 0.005;

      agentGroup.position.y = 0.25 + Math.sin(time * 1.7 + 1) * 0.12;
      agentCore.rotation.y += 0.015;
      agentHalo.rotation.z += 0.018;

      vaultGroup.position.y = 0.25 + Math.sin(time * 1.7 + 2.2) * 0.1;
      vaultGroup.rotation.y = Math.sin(time * 0.7) * 0.12;

      // Mode-specific emissive tint & shockwave deflection
      if (currentMode === "BLOCK") {
        coreMat.color.setHex(0x0284c7);
        coreMat.emissive.setHex(0x2563eb);
        shockwaveMat.color.setHex(0xf43f5e);
      } else if (currentMode === "HUMAN_APPROVAL") {
        coreMat.color.setHex(0xf59e0b);
        coreMat.emissive.setHex(0xd97706);
        shockwaveMat.color.setHex(0xf59e0b);
      } else {
        coreMat.color.setHex(0x0ea5e9);
        coreMat.emissive.setHex(0x0284c7);
        shockwaveMat.color.setHex(0x10b981);
      }

      if (shockAlpha > 0.01) {
        shockScale += 0.055;
        shockAlpha *= 0.94;
        shockwaveRing.scale.setScalar(shockScale);
        shockwaveMat.opacity = shockAlpha;
      } else if (currentMode === "BLOCK" && Math.sin(time * 3.1) > 0.94) {
        shockScale = 0.65;
        shockAlpha = 0.75;
      }

      // Move flowing packets along mode path
      for (const p of packets) {
        p.progress += p.speed;
        if (p.progress > 1) p.progress = 0;

        if (currentMode === "ALLOW") {
          // Smooth arc from Left (-3.0) through shield (0) to Right Vault (+3.0)
          const x = -3.0 + p.progress * 6.0;
          const arcY = Math.sin(p.progress * Math.PI) * 0.55 + p.offsetY;
          p.mesh.position.set(x, 0.22 + arcY * 0.5, p.offsetZ);
          p.mat.color.setHex(p.progress > 0.5 ? 0x10b981 : 0x0ea5e9);
          p.mat.opacity = 0.9;
        } else if (currentMode === "BLOCK") {
          // Deflected cleanly at shield boundary (x <= -1.25)
          const hit = Math.min(p.progress * 1.45, 1);
          const x = -3.0 + hit * 1.78;
          const bounceY = hit > 0.85 ? -(hit - 0.85) * 4.5 : Math.sin(hit * Math.PI) * 0.35;
          p.mesh.position.set(x, 0.25 + p.offsetY + bounceY, p.offsetZ);
          p.mat.color.setHex(0xf43f5e);
          p.mat.opacity = Math.max(0, 1 - Math.max(0, p.progress - 0.68) * 3.1);
        } else {
          // HUMAN_APPROVAL: packet glides from agent and orbits peacefully inside Shield Ring
          if (p.progress < 0.45) {
            const k = p.progress / 0.45;
            p.mesh.position.set(-3.0 + k * 2.1, 0.25 + Math.sin(k * Math.PI) * 0.3, p.offsetZ);
            p.mat.color.setHex(0x0ea5e9);
            p.mat.opacity = 0.88;
          } else {
            const orbitAng = (p.progress - 0.45) * Math.PI * 4 + p.offsetY * 3;
            p.mesh.position.set(Math.cos(orbitAng) * 1.45, Math.sin(orbitAng) * 0.7, Math.sin(orbitAng) * 0.8);
            p.mat.color.setHex(0xf59e0b);
            p.mat.opacity = 0.92;
          }
        }
      }

      renderer.render(scene, camera);
      animId = requestAnimationFrame(animate);
    };
    animId = requestAnimationFrame(animate);

    return () => {
      cancelAnimationFrame(animId);
      resizeObserver.disconnect();
      container.removeEventListener("pointermove", onPointerMove);
      renderer.dispose();
    };
  }, []);

  if (webglFailed) {
    return (
      <div className="flex h-[380px] items-center justify-center rounded-3xl border border-sky-200 bg-gradient-to-br from-white to-sky-50 text-xs font-medium text-sky-700">
        TRACE 3D Protection Shield ({mode})
      </div>
    );
  }

  return (
    <div
      ref={containerRef}
      className="relative h-[340px] w-full cursor-grab active:cursor-grabbing sm:h-[420px]"
      aria-label="Interactive 3D TRACE Security Shield Simulation"
    />
  );
}
