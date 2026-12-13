<template>
  <svg
    class="fl-art"
    viewBox="0 0 327 198"
    aria-hidden="true"
    fill="none"
    stroke-linejoin="round"
    stroke-linecap="round"
  >
    <defs>
      <pattern id="fl-dots" width="5" height="5" patternUnits="userSpaceOnUse" patternTransform="rotate(30)">
        <path stroke="#86ddc1" stroke-opacity=".25" stroke-width="1" d="M0 0V5" />
      </pattern>
      <linearGradient id="fl-postcard" x1="0" y1="0" x2="1" y2=".8">
        <stop stop-color="#218776" />
        <stop offset="1" stop-color="#0b5952" />
      </linearGradient>
    </defs>
    <circle cx="107" cy="124" r="113" stroke="#99e6bd" stroke-opacity=".2" stroke-dasharray="1 5" />
    <circle cx="107" cy="124" r="107" stroke="#99e6ce" stroke-opacity=".18" />
    <path d="M0 124Q55 99 121 147T249 152Q273 137 325 148V208H0Z" fill="#61c4a8" fill-opacity=".13" />
    <path d="M0 161Q39 127 106 160T219 174T327 157V204H0Z" fill="url(#fl-dots)" />
    <path
      v-for="i of 5"
      :d="`M4 ${144 + i * 7} C84 ${95 + i * 7} 141 ${222 + i * 7} 224 ${138 + i * 7} S299 ${124 + i * 7} 335 ${90 + i * 7}`"
      stroke="#9ff3d6"
      stroke-opacity=".13"
    />
    <path d="M126 163l-100 20 93 16 128-26z" fill="#073d3b" opacity=".36" />
    <circle cx="62" cy="53" r="21" fill="#ffcf81" />
    <path d="M11 82h18m-5-5h63m-45-6h35m94 92h89m-5-6h22m-55 11h24" stroke="#94e3c3" stroke-opacity=".6" />
    <g transform="translate(7 2) rotate(-11 109 110)" stroke="#96dcc0" stroke-width="1.35">
      <rect x="39" y="51" width="140" height="118" rx="5" fill="#105c55" />
      <rect x="44" y="46" width="140" height="118" rx="5" fill="#10675b" />
      <rect x="50" y="41" width="140" height="118" rx="5" fill="url(#fl-postcard)" stroke="#d2edce" />
      <rect x="56" y="47" width="128" height="106" rx="2" stroke-opacity=".63" stroke-dasharray="2 3" />
      <path d="M66 65h29m-29 5h17m-17 5h32" />
      <g stroke="#f5dba2" stroke-width="1.6">
        <path d="M112 71h58m-60-4h62l-30-13z" />
        <path d="M116 64l26-7 23 7z" fill="#0e6e62" stroke-width=".7" />
        <path v-for="i of [115, 128, 150, 163]" :d="`M${i} 72v3h1v19h-1v3h5v-3h-1v-19h1v-3z`" />
        <path d="M112 99h60m-65 4h68m-38-7V84a5 5 0 0 1 10 0v12" />
      </g>
      <path d="M67 113h104m-98 8h98m-80 8h80m-70 8h70" stroke-width="1.6" />
      <path d="M71 95h14" stroke="#f3d596" stroke-width="3" />
    </g>
    <g transform="translate(161 145) rotate(14)">
      <path stroke="#ffdb91" d="M-19 14h16v34l-8-7-8 7zM4 13h14v33l-7-6-7 6z" fill="#0e6159" />
      <circle r="29" fill="#0e6159" stroke="#ffd88d" stroke-width="3" stroke-dasharray="1.5 4" />
      <circle r="26" fill="#12564f" stroke="#ffd88d" stroke-width="2" />
      <circle r="22" stroke="#ffda90" stroke-opacity=".7" />
      <path d="M-13 0l9 9L13-8" stroke="#ffda90" stroke-width="4" />
    </g>
    <g stroke="#ffdb92" stroke-width="1.2">
      <path d="M209 24v11m-6-6h12M28 108v7m-4-3h8m184-18h9m-4-5v10" />
    </g>
    <path d="M106 23q6-5 13 0 6-8 13-6m87 35q6-4 12 0 5-7 11-6" stroke="#93d4bc" stroke-width="1.3" />
  </svg>
</template>
