import {ref,computed,watch} from 'vue'

// 页面、面板、文字、次要文字、强调色、主操作、选中、边线、暖色提示、插图色。
const palettes=[
 ['sun','晨光黄','#f7f8fc','#ffffff','#20253b','#59647e','#5546bf','#ffe592','#efedff','#dce1ef','#fff9e7','#e4ae3a','#9686d9','#5747af'],
 ['sea','海盐蓝','#f0f6fb','#ffffff','#152f49','#4c647d','#155bb3','#acd9ff','#e2f0ff','#d1e1ef','#edf7ff','#ffbc6e','#5ba9de','#2161a3'],
 ['pine','云杉绿','#f1f7f4','#ffffff','#19392f','#49665d','#106851','#abe7c8','#dff3e9','#d3e5dc','#edf9ed','#ffc86a','#65af95','#216658'],
 ['iris','鸢尾紫','#f7f5fc','#ffffff','#312843','#685a78','#7243b3','#dcc4ff','#f0e6fc','#e4dcef','#f6efff','#f5a8bc','#ae88e2','#764aa1'],
 ['peach','杏桃橙','#fbf6f2','#fffefd','#422e2b','#745951','#a54328','#ffbf97','#ffeadf','#ecdcd3','#fff3e4','#ed9a57','#e49376','#944531'],
 ['night','深夜蓝','#101827','#192338','#edf2ff','#afbdd8','#abbaff','#9cb5ff','#2c395b','#334361','#262f46','#ffe1a0','#5169aa','#273866']
]
export const themes=palettes.map(([id,name,bg,paper,ink,muted,accent,primary,raised,line,cream,sun,hill,front])=>({id,name,bg,paper,ink,muted,accent,primary,raised,line,cream,sun,hill,front}))
const key=import.meta.env.MODE === 'prototype' ? 'ah-visual-preview-v1' : 'agent-hub-appearance-v1'
let pref={}
try{pref=JSON.parse(localStorage.getItem(key)||'{}')||{}}catch{}
export const themeId=ref(themes.some(t=>t.id===pref.id)?pref.id:'sun')
export const tight=ref(pref.tight===true)
export const landscape=ref(pref.landscape!==false)
export const currentTheme=computed(()=>themes.find(t=>t.id===themeId.value))
export const retained=ref(true)
export function resetTheme(){themeId.value='sun';tight.value=false;landscape.value=true}
watch([currentTheme,tight,landscape],([theme,small,scene])=>{
 const root=document.documentElement
 root.dataset.theme=theme.id
 root.classList.toggle('dense',small)
 root.classList.toggle('scenic',scene)
 for(const [k,v] of Object.entries(theme))if(k!=='id'&&k!=='name')root.style.setProperty('--tone-'+k,v)
 document.querySelector('meta[name="theme-color"]').content=theme.bg
 try{localStorage.setItem(key,JSON.stringify({id:theme.id,tight:small,landscape:scene}))}catch{retained.value=false}
 window.dispatchEvent(new Event('palette-change'))
},{immediate:true,flush:'sync'})
