<script setup>
import {themes,currentTheme,themeId,tight,landscape,resetTheme,retained} from './appearance'
import Panorama from './Panorama.vue'
import {ref,nextTick,onMounted} from 'vue'
const menu=ref(null)
onMounted(()=>{
 if(import.meta.env.MODE === "prototype" && window.location.hash==='#appearance' && window.self===window.top){
   requestAnimationFrame(()=>menu.value?.showPopover())
 }
})
function move(e){
 const count=themes.length
 const delta={ArrowLeft:-1,ArrowRight:1,ArrowUp:-2,ArrowDown:2}[e.key]
 if(!delta)return
 e.preventDefault()
 const next=(themes.indexOf(currentTheme.value)+delta+count)%count
 themeId.value=themes[next].id
 nextTick(()=>menu.value.querySelector('[aria-checked=true]').focus())
}
function opened(e){
 if(e.newState==='open')menu.value.querySelector('[aria-checked=true]')?.focus({preventScroll:true})
}
</script>
<template>
  <button type="button" class="paint" popovertarget="visualSettings" aria-label="外观" :title="'外观 · '+currentTheme.name">
    <span class="paint-mark" aria-hidden="true"><i/><i/><i/></span><span>外观</span>
  </button>
  <aside ref="menu" id="visualSettings" popover aria-label="外观设置" @toggle="opened">
    <header><h2>外观</h2><button popovertarget="visualSettings" popovertargetaction="hide" aria-label="关闭外观设置">×</button></header>
    <div class="paint-line"><strong>主题配色</strong><span aria-live="polite">{{currentTheme.name}}</span></div>
    <div class="paint-grid" role="radiogroup" aria-label="主题配色" @keydown="move">
      <button v-for="t in themes" :key="t.id" type="button" role="radio" :aria-checked="themeId===t.id" :tabindex="themeId===t.id?0:-1" @click="themeId=t.id" :style="{'--choice':t.accent}">
        <Panorama :theme="t"/>
        <span>{{t.name}}<b aria-hidden="true"><i v-for="color in [t.primary,t.hill,t.accent]" :key="color" :style="{background:color}"/></b></span>
        <em v-if="themeId===t.id" aria-hidden="true">✓</em>
      </button>
    </div>
    <div class="paint-line"><strong>列表间距</strong><div class="spacing-options"><button :aria-pressed="!tight" @click="tight=false">标准</button><button :aria-pressed="tight" @click="tight=true">紧凑</button></div></div>
    <label class="paint-line"><strong>页头插画</strong><input type="checkbox" v-model="landscape"></label>
    <footer><small>{{retained?'外观偏好保存在此浏览器':'仅在本次预览生效'}}</small><button @click="resetTheme">恢复默认</button></footer>
  </aside>
</template>
