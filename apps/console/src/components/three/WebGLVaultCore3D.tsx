import React, { useEffect, useRef } from "react";
import * as THREE from "three";

export function WebGLVaultCore3D({
  mode,
}: {
  mode: "ALLOW" | "BLOCK" | "HUMAN_APPROVAL";
}) {
  const hostRef = useRef<HTMLDivElement | null>(null);
  const modeRef = useRef(mode);

  useEffect(() => {
    modeRef.current = mode;
  }, [mode]);

  useEffect(() => {
    const el = hostRef.current;
    if (!el) return;

    let renderer: THREE.WebGLRenderer;
    try {
      renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
    } catch {
      return;
    }

    const w = el.clientWidth || 180;
    const h = el.clientHeight || 180;
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.setSize(w, h);
    renderer.setClearColor(0x000000, 0);
    el.innerHTML = "";
    el.appendChild(renderer.domElement);

    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(40, w / h, 0.1, 50);
    camera.position.set(0, 0.4, 4.6);

    scene.add(new THREE.AmbientLight(0xffffff, 1.4));
    const dir = new THREE.DirectionalLight(0xffffff, 1.8);
    dir.position.set(3, 5, 4);
    scene.add(dir);

    const coreGroup = new THREE.Group();
    scene.add(coreGroup);

    const prismMat = new THREE.MeshPhysicalMaterial({
      color: 0x0ea5e9,
      emissive: 0x0284c7,
      emissiveIntensity: 0.25,
      roughness: 0.15,
      metalness: 0.15,
      clearcoat: 1,
      transparent: true,
      opacity: 0.92,
    });
    const prism = new THREE.Mesh(new THREE.OctahedronGeometry(0.95, 0), prismMat);
    coreGroup.add(prism);

    const cage = new THREE.Mesh(
      new THREE.OctahedronGeometry(1.16, 1),
      new THREE.MeshBasicMaterial({ color: 0xe0f2fe, wireframe: true, transparent: true, opacity: 0.7 })
    );
    coreGroup.add(cage);

    const outerRing = new THREE.Mesh(
      new THREE.TorusGeometry(1.42, 0.04, 16, 64),
      new THREE.MeshStandardMaterial({ color: 0x0284c7, roughness: 0.2, metalness: 0.35 })
    );
    outerRing.rotation.x = Math.PI / 3;
    coreGroup.add(outerRing);

    const innerRing = new THREE.Mesh(
      new THREE.TorusGeometry(1.62, 0.025, 14, 64),
      new THREE.MeshBasicMaterial({ color: 0x7dd3fc, transparent: true, opacity: 0.85 })
    );
    innerRing.rotation.y = Math.PI / 4;
    coreGroup.add(innerRing);

    let animId = 0;
    let t = 0;
    const renderLoop = () => {
      t += 0.016;
      const m = modeRef.current;
      if (m === "ALLOW") {
        prismMat.color.setHex(0x10b981);
        prismMat.emissive.setHex(0x059669);
      } else if (m === "HUMAN_APPROVAL") {
        prismMat.color.setHex(0xf59e0b);
        prismMat.emissive.setHex(0xd97706);
      } else {
        prismMat.color.setHex(0x0ea5e9);
        prismMat.emissive.setHex(0x0284c7);
      }
      coreGroup.position.y = Math.sin(t * 1.6) * 0.08;
      prism.rotation.y += 0.012;
      cage.rotation.y -= 0.008;
      outerRing.rotation.z += 0.014;
      innerRing.rotation.x += 0.01;
      renderer.render(scene, camera);
      animId = requestAnimationFrame(renderLoop);
    };
    animId = requestAnimationFrame(renderLoop);

    return () => {
      cancelAnimationFrame(animId);
      renderer.dispose();
    };
  }, []);

  return <div ref={hostRef} className="h-[175px] w-[175px]" aria-hidden="true" />;
}
