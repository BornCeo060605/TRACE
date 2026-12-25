import React from "react";

export function TraceLogoMark({ className = "h-8 w-8" }: { className?: string }) {
  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      viewBox="0 0 64 64"
      fill="none"
      className={className}
      aria-label="TRACE Control Point Emblem"
    >
      <defs>
        <linearGradient id="traceMarkBg" x1="6" y1="4" x2="58" y2="60" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#38BDF8" />
          <stop offset="50%" stopColor="#0EA5E9" />
          <stop offset="100%" stopColor="#0284C7" />
        </linearGradient>
      </defs>

      <rect x="2" y="2" width="60" height="60" rx="16" fill="url(#traceMarkBg)" />

      {/* Interconnected Orbit + Broken/Intercepted Path */}
      <g transform="rotate(-24 32 32)">
        <path
          d="M 53.6 29.6 A 22 14 0 1 0 28.2 45.7"
          stroke="#E0F2FE"
          strokeWidth="3.2"
          strokeLinecap="round"
        />
        <path
          d="M 51.6 38.4 A 22 14 0 0 1 40.5 44.7"
          stroke="#7DD3FC"
          strokeWidth="3"
          strokeLinecap="round"
          strokeDasharray="4 4"
        />
        <line
          x1="37.5"
          y1="40.8"
          x2="39.8"
          y2="48.4"
          stroke="#FFFFFF"
          strokeWidth="3"
          strokeLinecap="round"
        />
        <circle cx="11.2" cy="34.2" r="3" fill="#FFFFFF" />
        <circle cx="52.4" cy="27.2" r="2.8" fill="#BAE6FD" />
      </g>

      {/* Central Geometric T */}
      <path
        d="M 20 19 H 44 V 25.5 H 35.3 V 45 H 28.7 V 25.5 H 20 Z"
        fill="#FFFFFF"
        stroke="#0284C7"
        strokeWidth="2.4"
        strokeLinejoin="round"
        paintOrder="stroke"
      />
    </svg>
  );
}
