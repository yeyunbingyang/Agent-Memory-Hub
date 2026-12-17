<script setup>
import { ref, shallowRef, watch, onMounted, onBeforeUnmount } from 'vue'
import { createGeometry, drawMiniCore } from './starEffects'


const props=defineProps({
  categories:Array, theme:Object, kind:String, branch:String, count:Function, quiet:Boolean, selected:String,
})
defineEmits(['home','choose'])
const board=ref(null), core=ref(null), rail=ref(null), contents=ref(null)
const roots=shallowRef([]), twigs=shallowRef([]), hovered=ref(-1)

let observer, changes, frame=0, rotation=0, previous=0, angle=0

const {sparks}=createGeometry([])
const visible=ref(!document.hidden)
function spin(now){
  if(!core.value)return
  if(!previous||now-previous>=32){
    if(previous)angle+=Math.min(55,now-previous)
    previous=now
    drawMiniCore(core.value,angle,props.theme,sparks)
  }
  if(!props.quiet&&visible.value)rotation=requestAnimationFrame(spin)
}
function resume(){
  visible.value=!document.hidden
  cancelAnimationFrame(rotation)
  previous=0
  if(!document.hidden)spin(performance.now())
}

function curve(x,y,a,b){
  const mid=(x+a)/2
  return 'M'+x+' '+y+' C'+mid+' '+y+' '+mid+' '+b+' '+a+' '+b
}
// 以实际圆心和卡片边缘为端点，滚动时只绘制可见的分支。
function layout(){
  frame=0
  if(!board.value)return
  const stage=board.value.getBoundingClientRect()
  const origin=core.value.parentElement.getBoundingClientRect()
  const column=rail.value.getBoundingClientRect()
  const x=origin.x-stage.x+origin.width/2,y=origin.y-stage.y+origin.height/2
  const compact=getComputedStyle(rail.value).flexDirection==='row'
  const lines=[]
  let start
  for(const card of rail.value.children){
    const r=card.getBoundingClientRect()
    const active=card.getAttribute('aria-pressed')==='true'
    const cy=r.y-stage.y+r.height/2
    if(compact){
      if(!active)continue
      const a=Math.max(column.left+4,Math.min(column.right-4,r.x+r.width/2))-stage.x
      const b=r.bottom-stage.top
      const top=r.top-stage.top
      lines.push({active,d:'M'+x+' '+y+' C'+x+' '+(top-18)+' '+a+' '+(top-21)+' '+a+' '+top})
      start=[a,b]
    }else{
      lines.push({active,color:card.style.getPropertyValue("--tone"),d:curve(x,y,r.left-stage.left,cy)})
      if(active)start=[r.right-stage.left,cy]
    }
  }
  if(compact&&start){
    const [sx,sy]=start
    lines.push({active:true,d:'M'+sx+' '+sy+' C'+sx+' '+(sy+23)+' 10 '+sy+' 10 '+(sy+36)})
  }
  roots.value=lines
  const list=contents.value.querySelector('.nodeList')
  const leaves=[]
  if(list&&start){
    const clip=list.getBoundingClientRect()
    for(let index=0;index<list.children.length;index++){
      const button=list.children[index]
      const dot=button.querySelector('i,svg')
      if(!dot)continue
      const rect=dot.getBoundingClientRect()
      const center=rect.top+rect.height/2
      if(center<clip.top)continue
      if(center>clip.bottom)break
      const nx=rect.x-stage.x+(button.classList.contains('edge')?2:rect.width/2),ny=center-stage.top
      const [sx,sy]=start
      const d=compact
        ? 'M10 '+(sy+36)+' L10 '+(ny-16)+' Q10 '+ny+' '+nx+' '+ny
        : curve(sx,sy,nx,ny)
      leaves.push({d,index,selected:button.dataset.id===props.selected})
    }
  }
  twigs.value=leaves
}
function schedule(){
  if(board.value&&!frame)frame=requestAnimationFrame(layout)
}
function reveal(){
  const bar=rail.value
  if(!bar)return
  const card=bar.querySelector('[aria-pressed=true]')
  if(card&&bar.scrollWidth>bar.clientWidth)bar.scrollLeft=card.offsetLeft-(bar.clientWidth-card.offsetWidth)/2
  schedule()
}
function sheen(event){
  if(props.quiet)return
  const row=event.target.closest('.leaf')
  if(!row)return
  const r=row.getBoundingClientRect()
  row.style.setProperty('--mx',(event.clientX-r.left)+'px')
  row.style.setProperty('--my',(event.clientY-r.top)+'px')
}
function highlight(event){
  const row=event.target.closest('.leaf,.edge')
  hovered.value=row?Array.prototype.indexOf.call(row.parentNode.children,row):-1
}
watch(()=>props.categories.map(m=>m.color),schedule)
watch(()=>props.kind,reveal,{flush:'post'})
watch(()=>[props.branch,props.selected],()=>{hovered.value=-1;schedule()},{flush:'post'})
watch(()=>[props.quiet,props.theme],resume,{deep:true})
onMounted(()=>{
  observer=new ResizeObserver(reveal)
  for(const el of [board.value,rail.value,contents.value,...rail.value.children])observer.observe(el)
  changes=new MutationObserver(schedule)
  changes.observe(contents.value,{subtree:true,childList:true,characterData:true})
  document.addEventListener('visibilitychange',resume)
  reveal()
  resume()
})
onBeforeUnmount(()=>{
  observer.disconnect()
  changes.disconnect()
  document.removeEventListener('visibilitychange',resume)
  cancelAnimationFrame(frame)
  cancelAnimationFrame(rotation)
})
</script>

<template>
  <div class="branches" ref="board" @scroll.capture="schedule">
    <svg class="mindWires" aria-hidden="true">
      <path v-for="(line,i) in roots" :key="i+'-'+line.active" :d="line.d" pathLength="1"
        class="trunk" :class="{lit:line.active}" :style="{stroke:line.color}"/>
      <g :key="kind+':'+branch">
        <path v-for="line in twigs" :key="line.index" :d="line.d" pathLength="1"
          class="filament" :class="{lit:line.selected||line.index===hovered}"/>
        <template v-if="visible&&!quiet">
          <template v-for="line in twigs" :key="'signal'+line.index">
            <circle v-if="line.selected||line.index===hovered" r="3" fill="white">
              <animateMotion :path="line.d" dur="1.15s" repeatCount="indefinite"/>
            </circle>
            <circle v-if="line.index===hovered" r="2.4" fill="#38bdf8">
              <animateMotion :path="line.d" dur="1.35s" repeatCount="indefinite" keyPoints="1;0" keyTimes="0;1" calcMode="linear"/>
            </circle>
          </template>
        </template>
      </g>
    </svg>
    <button class="tinyOrb" aria-label="返回星图" title="返回星图" @click="$emit('home')">
      <canvas width="150" height="150" ref="core" aria-hidden="true"></canvas><small>← 返回星图</small>
    </button>
    <div class="moduleRail" ref="rail" role="group" aria-label="星图模块">
      <button v-for="m in categories" :key="m.kind" :data-card="m.kind" :style="{'--tone':m.color}"
        :aria-pressed="kind===m.kind" @click="$emit('choose',m.kind)">
        <i></i><span>{{m.name}}<small>{{m.en}}</small></span><b>{{count(m.kind)}}</b>
      </button>
    </div>
    <div class="branchContent" ref="contents" @pointermove="sheen" @pointerover="highlight" @pointerleave="hovered=-1"
      @focusin="highlight" @focusout="hovered=-1">
      <slot/>
    </div>
  </div>
</template>
