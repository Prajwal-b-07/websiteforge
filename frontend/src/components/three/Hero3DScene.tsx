'use client';

import { useEffect, useRef, useState } from 'react';
import * as THREE from 'three';
import { cn } from '@/lib/utils';

interface Hero3DSceneProps {
  className?: string;
}

function canUseWebGL(): boolean {
  if (typeof window === 'undefined') return false;
  try {
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return false;
    if (typeof navigator !== 'undefined' && navigator.hardwareConcurrency && navigator.hardwareConcurrency <= 2) {
      return false;
    }
    const canvas = document.createElement('canvas');
    return !!(canvas.getContext('webgl2') || canvas.getContext('webgl'));
  } catch {
    return false;
  }
}

export function Hero3DScene({ className }: Hero3DSceneProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const [fallback, setFallback] = useState(false);

  useEffect(() => {
    if (!canUseWebGL() || !containerRef.current) {
      setFallback(true);
      return;
    }

    const container = containerRef.current;
    const width = container.clientWidth || 460;
    const height = container.clientHeight || 420;

    let renderer: THREE.WebGLRenderer | null = null;
    try {
      renderer = new THREE.WebGLRenderer({
        alpha: true,
        antialias: true,
        powerPreference: 'high-performance',
      });
    } catch {
      setFallback(true);
      return;
    }

    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.setSize(width, height);
    container.innerHTML = '';
    container.appendChild(renderer.domElement);

    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(45, width / height, 0.1, 100);
    camera.position.z = 6.2;

    const group = new THREE.Group();
    scene.add(group);

    // Outer holographic wireframe icosahedron
    const icoGeo = new THREE.IcosahedronGeometry(1.65, 1);
    const icoMat = new THREE.MeshBasicMaterial({
      color: 0x00f5ff,
      wireframe: true,
      transparent: true,
      opacity: 0.42,
    });
    const icoMesh = new THREE.Mesh(icoGeo, icoMat);
    group.add(icoMesh);

    // Inner glowing torus knot
    const knotGeo = new THREE.TorusKnotGeometry(0.75, 0.22, 96, 16);
    const knotMat = new THREE.MeshBasicMaterial({
      color: 0x2979ff,
      wireframe: true,
      transparent: true,
      opacity: 0.55,
    });
    const knotMesh = new THREE.Mesh(knotGeo, knotMat);
    group.add(knotMesh);

    // Orbiting neon rings
    const ringGeo1 = new THREE.TorusGeometry(2.25, 0.018, 12, 96);
    const ringMat1 = new THREE.MeshBasicMaterial({
      color: 0xa855f7,
      transparent: true,
      opacity: 0.65,
    });
    const ring1 = new THREE.Mesh(ringGeo1, ringMat1);
    ring1.rotation.x = Math.PI / 3;
    group.add(ring1);

    const ringGeo2 = new THREE.TorusGeometry(2.55, 0.014, 12, 96);
    const ringMat2 = new THREE.MeshBasicMaterial({
      color: 0x00f5ff,
      transparent: true,
      opacity: 0.4,
    });
    const ring2 = new THREE.Mesh(ringGeo2, ringMat2);
    ring2.rotation.y = Math.PI / 4;
    ring2.rotation.x = -Math.PI / 5;
    group.add(ring2);

    // Floating neon particles
    const particleCount = 140;
    const positions = new Float32Array(particleCount * 3);
    for (let i = 0; i < particleCount; i++) {
      const r = 2.6 + Math.random() * 2.4;
      const theta = Math.random() * Math.PI * 2;
      const phi = Math.acos(2 * Math.random() - 1);
      positions[i * 3] = r * Math.sin(phi) * Math.cos(theta);
      positions[i * 3 + 1] = r * Math.sin(phi) * Math.sin(theta);
      positions[i * 3 + 2] = r * Math.cos(phi);
    }
    const partGeo = new THREE.BufferGeometry();
    partGeo.setAttribute('position', new THREE.BufferAttribute(positions, 3));
    const partMat = new THREE.PointsMaterial({
      color: 0x00f5ff,
      size: 0.045,
      transparent: true,
      opacity: 0.75,
    });
    const particles = new THREE.Points(partGeo, partMat);
    scene.add(particles);

    let mouseX = 0;
    let mouseY = 0;
    const handlePointerMove = (e: PointerEvent) => {
      const rect = container.getBoundingClientRect();
      mouseX = ((e.clientX - rect.left) / Math.max(rect.width, 1) - 0.5) * 0.6;
      mouseY = ((e.clientY - rect.top) / Math.max(rect.height, 1) - 0.5) * 0.6;
    };
    window.addEventListener('pointermove', handlePointerMove, { passive: true });

    const handleResize = () => {
      if (!container || !renderer) return;
      const w = container.clientWidth || 460;
      const h = container.clientHeight || 420;
      camera.aspect = w / h;
      camera.updateProjectionMatrix();
      renderer.setSize(w, h);
    };
    window.addEventListener('resize', handleResize);

    let rafId = 0;
    const clock = new THREE.Clock();

    const animate = () => {
      const t = clock.getElapsedTime();
      icoMesh.rotation.y = t * 0.25;
      icoMesh.rotation.x = t * 0.14;
      knotMesh.rotation.y = -t * 0.35;
      knotMesh.rotation.z = t * 0.2;
      ring1.rotation.z = t * 0.3;
      ring2.rotation.z = -t * 0.22;
      particles.rotation.y = t * 0.06;

      group.rotation.y += (mouseX - group.rotation.y) * 0.05;
      group.rotation.x += (mouseY - group.rotation.x) * 0.05;

      renderer?.render(scene, camera);
      rafId = requestAnimationFrame(animate);
    };
    rafId = requestAnimationFrame(animate);

    return () => {
      cancelAnimationFrame(rafId);
      window.removeEventListener('pointermove', handlePointerMove);
      window.removeEventListener('resize', handleResize);
      icoGeo.dispose();
      icoMat.dispose();
      knotGeo.dispose();
      knotMat.dispose();
      ringGeo1.dispose();
      ringMat1.dispose();
      ringGeo2.dispose();
      ringMat2.dispose();
      partGeo.dispose();
      partMat.dispose();
      renderer?.dispose();
    };
  }, []);

  if (fallback) {
    return (
      <div
        className={cn(
          'relative flex items-center justify-center w-full h-[360px] lg:h-[420px] select-none',
          className
        )}
        aria-hidden="true"
      >
        <div className="relative w-64 h-64 flex items-center justify-center">
          <div className="absolute inset-0 rounded-full border border-[#00F5FF]/35 shadow-[0_0_50px_rgba(41,121,255,0.28)]" />
          <div className="absolute inset-4 rounded-full border border-[#A855F7]/35 rotate-45" />
          <div className="absolute inset-9 rounded-full bg-gradient-to-br from-[#2979FF]/25 via-[#00F5FF]/15 to-[#A855F7]/25 backdrop-blur-xl border border-white/15" />
          <svg
            viewBox="0 0 120 120"
            className="w-28 h-28 text-[#00F5FF] relative z-10 drop-shadow-[0_0_16px_rgba(0,245,255,0.45)]"
            fill="none"
          >
            <polygon
              points="60,10 105,36 105,84 60,110 15,84 15,36"
              stroke="currentColor"
              strokeWidth="1.75"
            />
            <polygon
              points="60,24 92,42 92,78 60,96 28,78 28,42"
              stroke="#A855F7"
              strokeWidth="1.25"
            />
            <line x1="60" y1="10" x2="60" y2="110" stroke="#2979FF" strokeWidth="1" />
            <line x1="15" y1="36" x2="105" y2="84" stroke="#2979FF" strokeWidth="1" />
            <line x1="105" y1="36" x2="15" y2="84" stroke="#2979FF" strokeWidth="1" />
          </svg>
        </div>
      </div>
    );
  }

  return (
    <div
      ref={containerRef}
      className={cn('relative w-full h-[360px] lg:h-[420px]', className)}
      aria-hidden="true"
    />
  );
}
