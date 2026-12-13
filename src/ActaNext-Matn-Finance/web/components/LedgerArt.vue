<template>
  <svg
    viewBox="0 0 364 226"
    preserveAspectRatio="xMinYMax meet"
    class="ledger-art"
    fill="none"
    aria-hidden="true"
    focusable="false"
  >
    <defs>
      <pattern id="f-hatch" width="3" height="3" patternUnits="userSpaceOnUse" patternTransform="rotate(33)">
        <path d="M0 0V4" stroke="#D1E8D1" stroke-opacity=".28" stroke-width=".8" />
      </pattern>
      <linearGradient id="f-sun" x1="0" y1="0" x2="1" y2="1">
        <stop stop-color="#FDE3AC" />
        <stop offset="1" stop-color="#D7B77F" />
      </linearGradient>
      <linearGradient id="f-ink">
        <stop stop-color="#D5C99F" />
        <stop offset=".7" stop-color="#92D2B7" />
        <stop offset="1" stop-color="#78B9A7" />
      </linearGradient>
      <g id="f-col" stroke-linejoin="round">
        <path fill="#0d625b" d="m3 6-2 90h18L17 6Z" />
        <path fill="url(#f-hatch)" d="m12 6-1 90h8L17 6Z" />
        <path d="m6 8-1.5 85m4.5-85-.5 85M12 8l.5 85M15 8l1.5 85" stroke-width=".68" />
        <path d="M-2 0h24v3H-2zM1 3h18l-3 4H4zM1 95h18v3H1zm-2 3h22v4H-1z" fill="#0d615a" />
        <path d="M2 93h16M3 9h14" />
      </g>
    </defs>
    <g stroke="#87ccb5" stroke-width=".72" opacity=".28">
      <circle cx="122" cy="158" r="134" />
      <circle cx="122" cy="158" r="138" />
      <circle cx="122" cy="158" r="153" stroke-dasharray="1 4" />
      <path
        v-for="v in 9"
        :key="v"
        :d="`M-10 ${68 + v * 7} Q54 ${18 + v * 9} 138 ${85 + v * 6}T345 ${48 + v * 24}`"
        opacity=".45"
      />
    </g>
    <circle cx="72" cy="78" r="24" fill="url(#f-sun)" />
    <path d="M0 194Q32 164 85 181L164 171Q211 115 286 170L363 213V233H0Z" fill="#1f7b6b" opacity=".52" />
    <path
      d="M0 173Q35 142 80 165T181 178Q213 150 261 181T317 185"
      stroke="#a4d3bc"
      stroke-width=".9"
      opacity=".62"
    />
    <g stroke="url(#f-ink)" stroke-width="1.15" stroke-linejoin="round" stroke-linecap="round">
      <g transform="translate(29,42)">
        <path d="M21 56h182v107H21Z" fill="#0a4948" />
        <path d="M21 63h182v98H21Z" fill="url(#f-hatch)" opacity=".46" />
        <path
          d="M86 163V101a27 27 0 0 1 54 0v62M94 163v-61a19 19 0 0 1 38 0v61M113 82v80M94 101h38"
          opacity=".76"
        />
        <path d="M5 46 112 0l107 46v5H5Z" fill="#0e5a51" />
        <path d="m15 46 97-41 97 41zm13-4 84-34 84 34Z" />
        <path d="m40 39 72-27 72 27Z" fill="url(#f-hatch)" stroke="none" />
        <path d="M11 51H213v5H11zM15 56h194v5H15z" fill="#1e6e63" />
        <path d="M12 53.5h202" stroke-dasharray="1 4" stroke-width="2.6" />
        <circle cx="112" cy="27" r="9" fill="#10524d" stroke="#d8c797" />
        <path d="m108 30 4-8 4 8m-8 2h8" stroke="#efd3a0" />
        <use v-for="i in [19, 49, 79, 125, 155, 185]" :key="i" href="#f-col" :x="i" y="61" />
        <path d="M13 163h198v5H13zm-6 5h210v6H7zm-7 6h224v6H0Z" fill="#156456" />
      </g>
    </g>
    <g stroke="#85bda6" stroke-width=".9" opacity=".72">
      <path d="M178 44q4-4 9 0 3-6 9-5m-6-11q5-3 9 2 6-6 12-3M12 98q6-5 11-1 5-6 9-5" />
    </g>
  </svg>
</template>
