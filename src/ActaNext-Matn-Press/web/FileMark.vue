<template>
  <svg viewBox="0 0 138 128" fill="none" xmlns="http://www.w3.org/2000/svg" class="seal" aria-hidden="true">
    <g stroke="#80C5B0" stroke-width=".7">
      <circle v-for="i of 5" :key="i" cx="47" cy="75" :r="50 + i * 6" :opacity="0.42 - i * 0.055" />
      <path
        v-for="i of 12"
        :key="'ray-' + i"
        d="M47 24 V32"
        :transform="`rotate(${i * 30} 47 75)`"
        opacity=".5"
      />
    </g>
    <g stroke="#F1C884" stroke-width="1.15" fill="#115D55" stroke-linejoin="round" stroke-linecap="round">
      <path d="M10 96H92L88 102H14ZM20 88V85H48V88M15 90H86V95H15Z" />
      <path
        d="M24 89V65M44 89V65M64 89V65M80 89V65M18 88V63H26V88M38 88V63H46V88M58 88V63H66V88M78 88V63H86V88"
      />
      <path d="M22 67v17M42 67v17M62 67v17M82 67v17M13 56H91L87 62H17ZM52 35L10 56H94Z" />
      <path d="M52 40L24 53H80ZM15 97H88" stroke-width=".95" />
      <circle cx="52" cy="48.1" r="2.35" fill="#F1C884" />
    </g>
    <path d="M6 105h92M21 109h56" stroke="#F1C884" opacity=".55" />
    <g stroke="#C3E4D8" stroke-linecap="round" stroke-width="1.1">
      <path d="M13 37q4 -1 7 1q1 -4 6 -5M23 25q3 -1 5 1q1 -3 5 -4M79 27q3 -1 6 2q3 -3 7 -2" />
    </g>
  </svg>
</template>
