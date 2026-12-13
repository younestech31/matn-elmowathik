<template>
  <svg
    class="illustration"
    viewBox="0 0 376 195"
    aria-hidden="true"
    fill="none"
    stroke-linejoin="round"
    stroke-linecap="round"
  >
    <defs>
      <pattern id="grain" width="11" height="11" patternUnits="userSpaceOnUse">
        <circle cx="4" cy="4" r="1.2" fill="#7dbdb4" />
      </pattern>
      <linearGradient id="card" x1="0" y1="0" x2="0.9" y2="1">
        <stop stop-color="#fff" />
        <stop offset="1" stop-color="#dcf3ed" />
      </linearGradient>
      <linearGradient id="lens" x1="0" y1="0" x2="1" y2=".6">
        <stop stop-color="#0c5755" />
        <stop offset="1" stop-color="#0e7970" />
      </linearGradient>
    </defs>
    <path fill="url(#grain)" opacity=".65" d="M18 19h151v117H18zM272 90h92v85h-92z" />
    <circle cx="274" cy="59" r="33" fill="#fac477" />
    <circle cx="274" cy="59" r="43" stroke="#d6a35c" stroke-dasharray=".75 5" />
    <path d="M37 163l77-18 222 7-70 27-210-2Z" fill="#9bd5c6" opacity=".5" />
    <path d="M286 142h44m-54 17h71M71 139H18m44 8H34" stroke="#57a69a" />
    <g v-for="(m, i) in ['rotate(-11 151 112)', 'rotate(11 226 115)']" :transform="m">
      <g :transform="`translate(${67 + i * 134},${24 + i * 3})`">
        <rect
          x="-3"
          y="4"
          width="109"
          height="133"
          rx="9"
          fill="#94c9bf"
          stroke="#187063"
          stroke-width="1.8"
        />
        <rect width="109" height="133" rx="9" fill="url(#card)" stroke="#187063" stroke-width="1.8" />
        <path d="M13 43h79M13 115h80" stroke="#9ac7c0" />
        <path
          d="M18 58h38m13 0h22M18 73h52m9 0h12M18 87h33m13 0h27M18 101h54"
          stroke-width="2"
          stroke="#4f968b"
        />
        <g v-if="i === 1" stroke="#14756a" stroke-width="1.5">
          <path d="M60 22l15-8 15 8zm4 3v7m7-7v7m8-7v7m7-7v7m-26 3h30" />
          <path d="M17 22h20m-20 7h31" />
        </g>
        <g v-else stroke="#14756a" stroke-width="1.5">
          <path d="M15 32V16h29v16zm0-10h29M32 16v16" />
          <path d="M59 22h32m-17 7h17" />
        </g>
      </g>
    </g>
    <path
      d="M159 66q17-19 42-8m-38 76q20 13 45 1"
      stroke="#11685c"
      stroke-dasharray="2 5"
      stroke-width="2.5"
    />
    <path d="M209 121l45 43" stroke="#104745" stroke-width="19" />
    <path d="M212 121l43 42" stroke="#168077" stroke-width="12" />
    <circle cx="181" cy="96" r="42" stroke="#104745" stroke-width="2" fill="#187e70" />
    <circle cx="181" cy="96" r="35" stroke="#acebd7" stroke-width="1.7" fill="url(#lens)" />
    <path d="M163 96l12 12 24-25" stroke="#ffcf81" stroke-width="6" />
    <path d="M226 30h13m-6-6v13M328 87h12m-6-6v12M37 104h10m-5-5v10" stroke="#207c71" stroke-width="2" />
  </svg>
</template>
