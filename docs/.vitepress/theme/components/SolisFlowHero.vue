<!--
  Static SVG, so it renders the same during SSR. The moving dots are SMIL and
  are hidden under prefers-reduced-motion. SolisCloud is a real path here,
  drawn beside the local stick, not crossed out.
-->

<template>
  <figure class="sol-hero">
    <svg
      viewBox="0 0 480 312"
      role="img"
      aria-labelledby="sol-hero-title sol-hero-desc"
      xmlns="http://www.w3.org/2000/svg"
    >
      <title id="sol-hero-title">Home Assistant reads a Solis inverter locally or through SolisCloud</title>
      <desc id="sol-hero-desc">
        Home Assistant can read the inverter through the data logger on the local network,
        or through SolisCloud. Both paths are read-only.
      </desc>

      <path
        d="M148 198 C 188 146, 292 146, 332 186"
        class="sol-link sol-link-cloud"
      />
      <path d="M148 252 H332" class="sol-link sol-link-local" />
      <rect x="190" y="212" width="100" height="24" rx="6" class="sol-label-bg" />
      <text x="240" y="229" text-anchor="middle" class="sol-small">local stick</text>

      <g class="sol-cloud" transform="translate(168 8)">
        <path
          d="M40 58a26 26 0 0 1 50-10 22 22 0 0 1 38 16 18 18 0 0 1-2 36H46a20 20 0 0 1-6-42z"
        />
        <text x="84" y="74" text-anchor="middle">SolisCloud</text>
      </g>

      <g transform="translate(12 156)">
        <rect width="124" height="100" rx="16" class="sol-card" />
        <path d="M62 18 26 48v34h72V48z" class="sol-ha" />
        <rect x="54" y="58" width="16" height="24" rx="2" class="sol-ha-door" />
        <text x="62" y="124" text-anchor="middle" class="sol-label">Home Assistant</text>
      </g>

      <g transform="translate(336 128)">
        <g class="sol-panel">
          <rect x="16" y="0" width="100" height="46" rx="6" />
          <path d="M16 16h100M16 31h100M49 0v46M82 0v46" />
        </g>
        <rect x="10" y="54" width="112" height="88" rx="14" class="sol-card" />
        <rect x="28" y="70" width="76" height="22" rx="4" class="sol-screen" />
        <circle cx="66" cy="112" r="12" class="sol-sun" />
        <path
          d="M66 96v-6M66 134v-6M50 112h-6M88 112h-6M54 100l-4-4M78 124l-4-4M78 100l4-4M54 124l4-4"
          class="sol-rays"
        />
        <rect x="-6" y="82" width="18" height="30" rx="4" class="sol-stick" />
        <text x="66" y="166" text-anchor="middle" class="sol-label">Solis inverter</text>
      </g>

      <circle r="5" class="sol-packet sol-packet-cloud">
        <animateMotion
          dur="3.4s"
          repeatCount="indefinite"
          path="M332 186 C 292 146, 188 146, 148 198"
        />
      </circle>
      <circle r="5" class="sol-packet sol-packet-local">
        <animateMotion dur="2.6s" repeatCount="indefinite" path="M332 252 H148" />
      </circle>
    </svg>
  </figure>
</template>

<style scoped>
.sol-hero {
  margin: 0 auto;
  width: min(100%, 460px);
}

@media (max-width: 639px) {
  .sol-hero {
    width: min(100%, 300px);
  }
}

svg {
  width: 100%;
  height: auto;
  font-family: var(--vp-font-family-base);
}

.sol-card {
  fill: var(--sol-surface);
  stroke: var(--vp-c-divider);
  stroke-width: 2;
}

.sol-ha {
  fill: none;
  stroke: #0369a1;
  stroke-width: 6;
  stroke-linejoin: round;
}

.sol-ha-door {
  fill: #0369a1;
}

.sol-panel rect {
  fill: var(--sol-surface);
  stroke: var(--vp-c-brand-1);
  stroke-width: 3;
}

.sol-panel path {
  fill: none;
  stroke: var(--vp-c-brand-1);
  stroke-width: 2;
  opacity: 0.85;
}

.sol-screen {
  fill: var(--vp-c-brand-soft);
  stroke: var(--vp-c-brand-1);
  stroke-width: 2;
}

.sol-sun {
  fill: none;
  stroke: var(--vp-c-brand-1);
  stroke-width: 3;
}

.sol-rays {
  fill: none;
  stroke: var(--vp-c-brand-1);
  stroke-width: 2.5;
  stroke-linecap: round;
}

.sol-stick {
  fill: var(--sol-surface);
  stroke: var(--sol-cloud);
  stroke-width: 3;
}

.sol-label {
  fill: var(--vp-c-text-1);
  font-size: 15px;
  font-weight: 600;
}

.sol-label-bg {
  fill: var(--vp-c-bg);
}

.sol-small {
  fill: var(--vp-c-text-2);
  font-size: 14px;
  font-weight: 600;
}

.sol-link {
  fill: none;
  stroke-width: 3;
  stroke-dasharray: 6 6;
}

.sol-link-local {
  stroke: var(--vp-c-brand-1);
}

.sol-link-cloud {
  stroke: var(--sol-cloud);
}

.sol-packet-local {
  fill: var(--vp-c-brand-1);
}

.sol-packet-cloud {
  fill: var(--sol-cloud);
}

.sol-cloud path {
  fill: var(--sol-surface);
  stroke: var(--sol-cloud);
  stroke-width: 3;
}

.sol-cloud text {
  fill: var(--vp-c-text-1);
  font-size: 15px;
  font-weight: 600;
}

@media (prefers-reduced-motion: reduce) {
  .sol-packet {
    display: none;
  }
}
</style>
