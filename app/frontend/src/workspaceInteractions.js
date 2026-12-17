import { onMounted, onUnmounted } from 'vue'

export function useWorkspaceInteractions() {
const events = new AbortController()
const listen = (name, fn) => document.addEventListener(name, fn, { signal: events.signal })
let mark
listen('dragover',e=>{
 const el=e.target.closest('[draggable="true"]')
 if(mark!==el){mark?.classList.remove('lab-drop');mark=el;mark?.classList.add('lab-drop')}
})
listen('dragend',()=>{mark?.classList.remove('lab-drop');mark=null})
listen('keydown',e=>{
 if(e.defaultPrevented||e.key!=='/'||e.ctrlKey||e.metaKey||e.altKey||e.isComposing||document.querySelector('dialog[open],:popover-open')||e.target.closest('textarea,input,select,[contenteditable]'))return
 const field=document.querySelector('main input[type=search],main input[placeholder*="搜索"]')
 if(field){e.preventDefault();field.focus()}
})

const observer=new ResizeObserver(entries=>{
 for(const {target} of entries)if(target.isConnected)document.documentElement.style.setProperty('--tray-height',target.offsetHeight+'px')
})
const tracked=new WeakSet()
const mutation = new MutationObserver(()=>{
 const tray=document.querySelector('.tray')
 if(tray&&!tracked.has(tray)){observer.observe(tray);tracked.add(tray)}
})
onMounted(() => mutation.observe(document.getElementById('app'),{childList:true,subtree:true}))
let activeHead
function highlight(e){
 activeHead?.classList.remove('lab-column')
 const cell=e.target.closest('td')
 if(!cell?.querySelector('button[role=switch]:not(.agent-icon)'))return
 activeHead=cell.closest('table').tHead?.rows[0]?.cells[cell.cellIndex]
 activeHead?.classList.add('lab-column')
}
listen('pointerover',highlight)
listen('focusin',highlight)
onUnmounted(() => {
  events.abort()
  mutation.disconnect()
  observer.disconnect()
})
}
