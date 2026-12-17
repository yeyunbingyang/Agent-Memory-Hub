<script setup>
import {useId} from 'vue'
defineProps({theme:Object,wide:Boolean})
const uid=useId()
</script>
<template>
<svg aria-hidden="true" :viewBox="wide?'0 0 500 66':'134 0 224 66'" :preserveAspectRatio="wide?'xMidYMax meet':'xMidYMid slice'" fill="none">
  <defs>
    <linearGradient :id="uid" x1="0" y1="0" x2="0" y2="1">
      <stop :stop-color="theme.hill" stop-opacity=".27"/><stop offset="1" :stop-color="theme.sun" stop-opacity=".47"/>
    </linearGradient>
  </defs>
  <rect v-if="!wide" width="500" height="66" :fill="theme.bg"/>
  <rect v-if="!wide" width="500" height="66" :fill="'url(#'+uid+')'"/>
  <circle cx="273" cy="27" r="21" :fill="theme.sun" opacity=".13"/>
  <circle cx="273" cy="27" r="14" :fill="theme.sun"/>
  <circle v-if="theme.id==='night'" cx="279" cy="22" r="12" :fill="wide?theme.bg:'#243252'"/>
  <g v-if="theme.id==='night'" :fill="theme.sun">
    <circle v-for="i in 21" :key="i" :cx="140+(i*97)%212" :cy="6+(i*17)%28" :r="i%3===0?1.1:.6"/>
    <path d="m221 7 1 4 4 1-4 1-1 4-1-4-4-1 4-1z"/>
  </g>
  <g v-else stroke-linecap="round" :stroke="wide?theme.hill:theme.paper" :opacity="wide?.5:.78" stroke-width="1.3">
    <path d="M163 17h28m4 0h7m-19-4h17m110 9h28m-16-4h10"/>
    <path :stroke="theme.front" d="M223 19q5-1 8 3 1-5 7-6m-19-4q3 0 5 2 2-4 5-4"/>
  </g>
  <g :fill="theme.hill">
    <path v-if="theme.id==='peach'" opacity=".52" d="M95 62 177 28 187 32 215 17 246 40 272 47 305 28 319 37 328 34 392 63Z"/>
    <path opacity=".33" d="M6 66Q65 64 105 50T174 39Q203 30 226 38T284 39Q330 11 355 32T446 59L500 66Z"/>
    <path :opacity="wide?.55:.8" d="M0 66Q85 61 140 43T213 42Q253 53 289 40T358 40T437 59L500 66Z"/>
  </g>
  <path :fill="theme.front" :opacity="wide?.76:1" d="M27 66Q116 61 149 50T222 52Q252 63 302 48T391 53Q410 61 482 66Z"/>
  <path v-if="theme.id==='pine'||theme.id==='night'" v-for="i in 12" :key="i" :fill="theme.front" :transform="'translate('+(305+i*5)+' '+(48+i%3)+') scale('+(0.4+i%5*.14)+')'" d="M0-26 -5-14H-3L-8-4H-2V3H2V-4H8L3-14H5Z"/>
  <path v-if="theme.id==='sea'" :stroke="theme.paper" stroke-width="1.3" stroke-linecap="round" opacity=".84" d="M196 56h16m6 0h6m33 5h17m24-6h15m-91 5h22m25-7h8"/>
  <g v-if="theme.id==='sea'"><path fill="#fefefe" d="M213 43h13l-1-17Zm15-13 9 13h-9Z"/><path :fill="theme.front" d="M211 45h28l-6 4h-18Z"/></g>
  <g v-if="theme.id==='iris'">
    <path d="M173 57q-2-17 4-30m-2 11-9-8m10 3 10-10m11 31-2-14" stroke-width="2" :stroke="theme.front"/>
    <circle v-for="n in 24" :key="n" :cx="161+(n*17)%32" :cy="19+(n*7)%18" :r="4+n%4" :fill="n%3===0?'#f9c1de':theme.sun" opacity=".9"/>
    <circle cx="195" cy="37" r="8" fill="#ffd4e9"/><circle cx="191" cy="36" r="6" :fill="theme.sun"/>
  </g>
</svg>
</template>
