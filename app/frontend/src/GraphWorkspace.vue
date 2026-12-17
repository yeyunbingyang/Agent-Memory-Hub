<script setup>
import { computed, inject, ref, reactive, watch, onMounted, onBeforeUnmount, nextTick } from 'vue'
import { request, watchDiscovery } from './api'
import { getPreference, setPreference, isPrototype } from './prototypeRuntime'
import { availableRepos } from './skillRepositories'
import { modules as baseModules, kinds as baseKinds, indexGraph, rules, queryRule } from './graphIndex'
import MindBranches from './MindBranches.vue'
import GraphLinks from './GraphLinks.vue'
import { THEME_PRESETS, STAR_FX_TYPES } from './starEffects'
import { mountSky } from './neuralSky'
import Icon from './SkillIcon.vue'
import PanelDrawer from './PanelDrawer.vue'

const state=inject('graphState')
const labelsKey='amh-star-labels'
const rawModules=[...baseModules,baseKinds.registry]
const labels=reactive({})
function restoreLabels(saved){
  for(const m of rawModules){
    const value=saved?.[m.kind]
    labels[m.kind]={
      name:typeof value?.name==='string'?value.name.slice(0,8):m.name,
      en:typeof value?.en==='string'?value.en.slice(0,18):m.en,
      color:/^#[a-f0-9]{6}$/i.test(value?.color)?value.color:m.color
    }
  }
}
const kinds=Object.fromEntries(Object.entries(baseKinds).map(([id,m])=>[id,{
  ...m,get color(){return labels[id]?.color||m.color},
  get name(){return labels[id]?.name.trim()||m.name},
  get en(){return labels[id]?.en.trim()||m.en}
}]))
const modules=baseModules.map(m=>kinds[m.kind])
const categories=[...modules,kinds.registry]
const relatedIds=computed(()=>new Set(links.value.map(e=>e.key)))

const data=ref({nodes:[],edges:[],errors:[],stats:{}})
const loading=ref(true), failed=ref(false), offline=ref(false)
const graph=computed(()=>indexGraph(data.value))
const selected=computed(()=>graph.value.byId.get(state.selected))
const current=computed(()=>kinds[state.module])
const stage=ref(null), canvas=ref(null), buttons={}, list=ref(null), search=ref(null)
const closePanel=()=>{state.selected='';state.settings=false}
const read=(key,fallback)=>{
  try{return JSON.parse(getPreference(key) || 'null')??fallback}catch{return fallback}
}
restoreLabels(read(labelsKey,null))
watch(labels,()=>{save(labelsKey,labels);engine?.resume()})
const themeKeys=['c1','c2','c3','wire']
const saved=read('amh-star-theme',null)
const savedFx=read('amh-star-fx','neural')
const prefs=reactive({
  theme:themeKeys.every(key=>/^#[a-f0-9]{6}$/i.test(saved?.[key]))?saved:{...THEME_PRESETS[0]},
  fx:STAR_FX_TYPES.some(f=>f.id===savedFx)?savedFx:'neural',
  paused:!!read('amh-neural-pause',false),
  reduced:!!read('amh-neural-reduced',matchMedia('(prefers-reduced-motion: reduce)').matches)})
const map=ref(null)
const quiet=computed(()=>prefs.reduced||prefs.paused)
const savedRepos=key=>{const list=read(key,[]);return Array.isArray(list)?list:[]}
const pinned=ref(savedRepos('amh-repo-pins')), recent=ref(savedRepos('amh-repo-recent'))
const stats=computed(()=>[
  [data.value.stats.assets,'资产节点','Nodes','all'],
  [data.value.stats.relations,'关联关系','Links','connected'],
  [graph.value.mutualCount,'结构共鸣','Mutual','mutual'],
  [graph.value.unlinked,'未连接','Unlinked','unlinked']
])
const quick=[['central','✦ 核心资产'],['multi','◈ 共用技能'],['issues','待核对'],['updates','可更新']]
const searchingTop=ref(false)
const globalSearch=ref(null)
function globalQuery(){
  searchingTop.value=true
  typeQuery()
}
function chooseEffect(id){
  prefs.fx=id
  save('amh-star-fx',id)
}
function setTheme(theme){
  prefs.theme={...theme}
}
function assetLinks(n){
  return graph.value.links(n).length
}
const filters=Object.keys(rules).slice(0,6)
const messages={Core:'通用指令',Projects:'项目',Skills:'技能',Tools:'MCP',Workflows:'工作流',Registry:'登记记录',Adapters:'适配器',Library:'技能来源',MCP:'MCP 状态',Sources:'本地项目'}
const problem=computed(()=>data.value.errors.map(k=>messages[k]||k).join('、'))
const groups=computed(()=>{
  const items=graph.value.items
  const own=items.filter(n=>n.kind===state.module)
  const all=items.filter(n=>n.kind!=='repo')
  const result=[]
  function add(id,label,rows,sub=false){result.push({id,label,rows,sub})}
  if(state.module==='registry'){
    add('all','全部资产',all)
    add('manual','已登记',all.filter(n=>n.registered))
    add('automatic','自动发现',all.filter(n=>!n.registered))
    add('issues','待核对',all.filter(n=>graph.value.issues.has(n.id)))
    for(const m of modules)add(m.kind,m.name,all.filter(n=>n.kind===m.kind))
  }else{
    add('all','全部'+current.value?.name,own)
    if(state.module==='skill'){
      const repos=items.filter(n=>n.kind==='repo')
      const rank=x=>pinned.value.indexOf(x.name)<0?10:pinned.value.indexOf(x.name)
      add('repos','来源仓库',repos.sort((a,b)=>rank(a)-rank(b)||a.name.localeCompare(b.name)))
      const mine=own.filter(n=>n.mine)
      add('mine','我的技能',mine)
      for(const cat of new Set(mine.map(n=>n.category||'未分类'))){
        const rows=mine.filter(n=>(n.category||'未分类')===cat)
        const id='cat:'+JSON.stringify([cat])
        add(id,cat,rows,true)
        if(state.branch===id || state.branch.startsWith(id+'/')){
          for(const sub of new Set(rows.map(n=>n.subcategory).filter(Boolean)))
            add(id+'/'+sub,'↳ '+sub,rows.filter(n=>n.subcategory===sub),true)
        }
      }
      const local=own.filter(n=>n.project&&!n.repo||n.id.split('/').length===3)
      add('local','本地项目',local)
      const project=n=>n.project||graph.value.byId.get('project/'+n.id.split('/')[1])?.name
      for(const name of new Set(local.map(project).filter(Boolean)))add('project:'+name,name,local.filter(n=>project(n)===name),true)
      add('updates','可更新',own.filter(n=>n.update))
      add('unknown','待识别',own.filter(n=>!n.mine&&!n.project&&!n.repo&&n.id.split('/').length===2))
    }else if(state.module==='adapter'){
      add('bound','已绑定',own.filter(n=>n.bound))
      add('unbound','未绑定',own.filter(n=>n.bound===false))
    }else if(state.module==='workflow'){
      add('broken','缺少引用',own.filter(n=>graph.value.match(n,'','broken')))
    }else if(['core','tool'].includes(state.module)){
      add('active',state.module==='core'?'已生效':'已启用',own.filter(n=>graph.value.links(n).some(e=>['applied','enabled'].includes(e.kind)&&e.target===n.id)))
    }
  }
  return result
})
const repoBranch=computed(()=>state.branch.startsWith('repo/')?graph.value.byId.get(state.branch):null)
const center=computed(()=>state.branch.startsWith('related:')?graph.value.byId.get(state.branch.slice(8)):null)
const branch=computed(()=>{
  if(center.value)return {id:state.branch,label:center.value.name+' · 关联关系',rows:linkedNodes(center.value)}
  const item=repoBranch.value
  return item?{id:item.id,label:item.name,rows:graph.value.items.filter(n=>n.repo===item.name)}:
    groups.value.find(g=>g.id===state.branch)||groups.value[0]
})
const hits=computed(()=>{
  const query=state.query.trim().toLowerCase()
  const found=graph.value.items.filter(n=>graph.value.match(n,state.query,state.rule)||
    (!state.rule&&[kinds[n.kind].name,kinds[n.kind].en].some(v=>v.toLowerCase().includes(query))))
  if(state.rule==='central')found.sort((a,b)=>graph.value.degree.get(b.id)-graph.value.degree.get(a.id))
  return found
})
function linkedNodes(node){
  return graph.value.links(node).map(e=>{
    const forward=e.source===node.id
    const key=forward?e.target:e.source
    return {...e,forward,key,node:graph.value.byId.get(key)}
  })
}
const links=computed(()=>selected.value?linkedNodes(selected.value):[])
const insight=computed(()=>{
  const valid=links.value.filter(e=>e.node&&!e.issue)
  const outgoing=valid.filter(e=>e.forward).length
  return {outgoing,incoming:valid.length-outgoing,unresolved:links.value.length-valid.length}
})
const labelFor=n=>n.alias&&n.alias!==n.name?n.alias+' · '+n.name:n.name
const count=kind=>graph.value.byId.get('module/'+kind)?.count??'—'
const formatRule=computed(()=>state.rule?rules[state.rule]:'搜索结果')
const rowNote=n=>n.kind==='repo'?n.count+' 项技能':n.kind==='adapter'?(n.bound==null?'尚未核对':n.bound?'已绑定':'未绑定'):
  [n.repo||n.project||n.category||kinds[n.kind].name,graph.value.links(n).length+' 条关系'].join(' · ')
function save(key,value){try{setPreference(key,JSON.stringify(value))}catch{/* 存储受限时保留当前页面的选择 */}}
function visit(key){
  const repos=graph.value.items.filter(n=>n.kind==='repo').map(n=>({repo:n.name}))
  recent.value=availableRepos([key,...recent.value],repos)
  save('amh-repo-recent',recent.value)
}
function showModule(kind,group='all'){
  const previous=state.module
  const arriving=kind&&!previous
  const returning=!kind&&previous
  const oldTree=returning&&map.value.querySelector('.tree')
  state.module=kind
  state.results=false
  state.selected=''
  state.branch=group
  state.scroll=0
  if(list.value)list.value.scrollTop=0
  nextTick(()=>{
    if(stopped||kind!==state.module)return
    if(arriving)engine?.transition(map.value.querySelector('.tree'),false)
    if(returning)engine?.transition(oldTree,true)
    const bar=map.value.querySelector('.branchGroups')
    const active=bar?.querySelector('[aria-pressed=true]')
    if(active&&bar.scrollWidth>bar.clientWidth)bar.scrollLeft=active.offsetLeft-(bar.clientWidth-active.offsetWidth)/2
  })
}
function inspect(n,fromSearch=false){
  if(!n)return
  const kind=n.kind==='repo'?'skill':n.kind
  if(fromSearch || !state.module || (state.selected && kind!==state.module))showModule(kind,n.kind==='repo'?'repos':'all')
  state.results=false
  if(state.selected && !branch.value.rows.some(row=>row.id===n.id))showModule(kind,n.kind==='repo'?'repos':'all')
  state.selected=n.id
  if(n.kind==='repo')visit(n.name)
  nextTick(()=>{
    const el=Array.from(list.value?.querySelectorAll('[data-id]')||[]).find(row=>row.dataset.id===n.id)
    if(el && list.value){
      const delta=el.offsetTop-list.value.scrollTop
      if(delta<0||delta>list.value.clientHeight-el.offsetHeight)list.value.scrollTop=el.offsetTop-60
    }
  })
}
function home(){showModule('');state.focus=''}
function reset(){Object.assign(state,{yaw:0,pitch:0,zoom:1,focus:''})}
function analyze(key){
  if(!state.module)searchingTop.value=false
  state.rule=key
  state.query=''
  state.results=true
  state.selected=''
  engine?.scan()
}
function sendQuery(){
  searchingTop.value=false
  if(state.query.trim())typeQuery()
  else state.results=!state.results
  engine?.scan()
}
function typeQuery(){state.rule=queryRule(state.query);state.results=true}
function checkSearch(event){
  if(event.isComposing)return
  event.preventDefault()
  if(!state.results){sendQuery();return}
  if(hits.value.length)inspect(hits.value[0],true)
}
function dismiss(e){
  if(e.key==='/' && !e.ctrlKey && !e.metaKey && !e.altKey && e.target!==search.value && e.target!==globalSearch.value && !document.querySelector('dialog[open]')){
    searchingTop.value=true
    e.preventDefault()
    globalSearch.value?.focus()
    state.results=true
  }
  if(e.key==='Escape'&&!document.querySelector('dialog[open]')){
    if(state.results)state.results=false
    else if(state.selected)closePanel()
    else if(state.module)home()
    else state.focus=''
  }
}
let engine, stopped=false, stopWatch, refreshing=false
function setupSky(){
  if(state.module||!stage.value)return
  engine?.dispose()
  engine=mountSky(stage.value,canvas.value,{...buttons},state,modules,prefs)
  engine.update(graph.value.arcs)
}
function finishLeave(el){
  if(el.classList.contains('sky')&&state.module){
    engine?.dispose()
    engine=null
  }
}
watch(()=>prefs.theme,theme=>{
  save('amh-star-theme',theme)
  engine?.resume()
},{deep:true})
watch(()=>prefs.fx,()=>engine?.resume())

watch(()=>state.module,setupSky,{flush:'post'})
watch(()=>[prefs.paused,prefs.reduced,state.focus,state.zoom,state.pitch===0,state.yaw===0],()=>engine?.resume())
watch(prefs,()=>{save('amh-neural-pause',prefs.paused);save('amh-neural-reduced',prefs.reduced)})
async function load(){
  if(refreshing)return false
  refreshing=true
  try{
    const next=await request('/navigation/graph')
    if(stopped)return false
    const added=loading.value?[]:[...new Set(next.nodes.filter(n=>kinds[n.kind]&&!graph.value.byId.has(n.id)).map(n=>n.kind))]
    data.value=next
    await nextTick()
    if(stopped)return false
    engine?.update(graph.value.arcs,added)
    failed.value=false
    if(state.selected&&!selected.value)state.selected=''
    if(state.branch.startsWith('related:')&&!center.value)state.branch='all'
    if(state.branch.startsWith('repo/')&&!repoBranch.value)state.branch='repos'
    await nextTick()
    if(list.value)list.value.scrollTop=state.scroll
    return true
  }catch{failed.value=true;return false}
  finally{loading.value=false;refreshing=false}
}
let scan
function resume(){if(!document.hidden)load()}
onMounted(()=>{
  setupSky()
  load()
  if(!isPrototype)stopWatch=watchDiscovery(async status=>{
    offline.value=false
    if(document.hidden)return false
    if(scan===undefined){scan=status.finished_at;return true}
    if(await load()){scan=status.finished_at;return true}
    return false
  },()=>{offline.value=true},'/discovery/status?summary=true')
  document.addEventListener('visibilitychange',resume)
  window.addEventListener('keydown',dismiss)
})
onBeforeUnmount(()=>{
  stopped=true
  state.settings=false
  stopWatch?.()
  engine?.dispose()
  window.removeEventListener('keydown',dismiss)
  document.removeEventListener('visibilitychange',resume)
})
</script>
<template>
  <main class="neural" :class="{quiet,drilled:!!state.module,inspecting:!!selected}" :style="{'--glow':current?.color||'#85baff'}">
    <div class="gWarning" v-if="failed||problem||offline" role="alert">
      {{failed?'星图暂时无法刷新':problem?'部分数据暂无法核对 · '+problem:'自动刷新已中断'}}
      <button @click="load">重新读取</button><a href="/overview">打开概览</a>
    </div>
    <div class="mapStage" ref="map">
    <Transition name="starMove" @after-leave="finishLeave" @before-leave="el=>el.inert=true" @before-enter="el=>el.inert=false" :duration="quiet?0:{enter:950,leave:650}">
    <section v-if="!state.module" key="sky" class="sky" ref="stage" aria-label="星图工作台">
      <canvas ref="canvas" aria-hidden="true"></canvas>
      <div class="fxBar glass" role="group" aria-label="星核特效">
        <button v-for="fx in STAR_FX_TYPES" :key="fx.id" :data-fx="fx.id" :aria-pressed="prefs.fx===fx.id" @click="chooseEffect(fx.id)">
          <span>{{fx.icon}}</span>{{fx.name}}
        </button>
      </div>
      <button v-for="m in modules" :key="m.kind" :ref="el=>{if(el)buttons[m.kind]=el}" class="satellite"
        :style="{'--glow':m.color}" :data-kind="m.kind" :aria-label="'展开'+m.name" :aria-description="graph.summaries[m.kind].warnings?graph.summaries[m.kind].text:undefined" @click="showModule(m.kind)">
        <b :key="count(m.kind)">{{count(m.kind)}}</b>
        <span>{{m.name}}<small>{{m.en}}<template v-if="!loading && !failed && !problem && graph.summaries[m.kind].text"> · {{graph.summaries[m.kind].text}}</template></small></span>
        <i v-if="graph.summaries[m.kind].warnings" class="starIssue" :title="graph.summaries[m.kind].text" aria-hidden="true"></i>
      </button>
      <button class="nucleus" aria-label="Agent Hub，查看全部资产" title="查看全部资产" data-kind="hub" @click="showModule('registry')" :class="{dim:state.focus}">
        <strong>Agent Hub</strong>
      </button>
      <aside class="legend glass">
        <div>星云图例 · LEGEND <button v-if="state.focus" @click="state.focus=''">重置</button></div>
        <button v-for="m in modules" :key="m.kind" :style="{'--glow':m.color}" :aria-pressed="state.focus===m.kind"
          @click="state.focus=state.focus===m.kind?'':m.kind" :class="{dim:state.focus&&state.focus!==m.kind}"><i></i>{{m.name}}<small>{{count(m.kind)}}</small></button>
        <button class="unlinked" @click="analyze('unlinked')"><i></i>未连接 <small>{{graph.unlinked}}</small></button>
      </aside>
      <div class="skyTools glass">
        <button aria-label="放大" title="放大" @click="state.zoom=Math.min(1.18,state.zoom+.1)"><Icon name="plus"/></button>
        <button aria-label="缩小" title="缩小" @click="state.zoom=Math.max(.76,state.zoom-.1)">−</button>
        <button aria-label="复位" title="复位" @click="reset"><Icon name="refresh"/></button>
        <button :aria-label="prefs.paused?'继续动画':'暂停动画'" :title="prefs.paused?'继续动画':'暂停动画'" :disabled="prefs.reduced" @click="prefs.paused=!prefs.paused">{{prefs.paused?'▷':'Ⅱ'}}</button>
      </div>
      <small class="skyHint">AGENT<br>HUB</small>
    </section>
    <section v-else key="tree" class="tree" aria-label="思维星图">
      <div class="crumb">
        <button @click="home"><Icon name="prev"/>星图</button><span>/</span>
        <b>{{current.name}}</b><small>{{current.en}}</small>
        <a :href="current.link">进入{{current.name}}管理 <Icon name="next"/></a>
      </div>
      <div class="branchGroups" role="group" aria-label="分类">
          <button v-for="g in groups" :key="g.id" :class="{nested:g.sub}" :aria-pressed="branch.id===g.id || g.id==='repos'&&!!repoBranch" @click="showModule(state.module,g.id)">
            <span>{{g.label}}</span><small>{{g.rows.length}}</small>
          </button>
          <template v-if="state.module==='core'">
            <a href="/core?q=">我的提示词 <Icon name="next"/></a>
            <a href="/core?tab=agent">Agent 指令 <Icon name="next"/></a>
          </template>
          <a v-if="state.module==='skill'" href="/skills?view=sources">管理仓库 <Icon name="next"/></a>
        </div>
      <MindBranches :categories="categories" :theme="prefs.theme" :kind="state.module" :branch="branch.id" :count="count" :quiet="quiet" :selected="state.selected"
        @home="home" @choose="showModule">
          <div v-if="center||repoBranch" class="branchTitle">
            <button v-if="repoBranch" @click="showModule('skill','repos')"><Icon name="prev"/>来源仓库</button>
            <button v-if="center" @click="inspect(center)"><Icon name="prev"/>查看详情</button>
            <b>{{branch.label}}</b><span>{{branch.rows.length}}</span>
          </div>
          <div v-if="branch.id==='repos'&&recent.length" class="quickRepos">
            <small>最近访问</small>
            <template v-for="r in recent" :key="r">
              <button v-if="graph.byId.has('repo/'+r)" @click="inspect(graph.byId.get('repo/'+r))">{{r}}</button>
            </template>
          </div>
          <div class="nodeList" :key="state.module+':'+branch.id" ref="list" @scroll="state.scroll=$event.target.scrollTop">
            <GraphLinks v-if="center" :links="branch.rows" @inspect="inspect"/>
            <template v-else>
            <button v-for="(n,index) in branch.rows" :key="n.id" :data-id="n.id" class="leaf" :class="{coactive:relatedIds.has(n.id)}" :aria-pressed="n.id===state.selected"
              :style="{'--order':Math.min(index,8)}" @click="inspect(n)">
              <i></i><span>{{labelFor(n)}}<small>{{rowNote(n)}}</small></span>
              <Icon v-if="n.kind==='repo'&&pinned.includes(n.name)" name="star"/>
              <em v-if="graph.issues.has(n.id)" class="bad">待核对</em>
              <em v-if="n.pending||n.update">{{n.pending||''}} 可更新</em><Icon name="next"/>
            </button>
            </template>
            <div v-if="!branch.rows.length" class="emptyGraph">{{loading?'正在读取…':problem?'暂无可显示的资产，请核对来源':'暂无匹配资产'}}<a :href="current.link">进入{{current.name}}管理</a></div>
          </div>
      </MindBranches>
    </section>
    </Transition>
    </div>
    <Teleport to="#starSearchSlot">
      <input type="search" placeholder="⌕  全局检索节点…" aria-label="全局检索节点" ref="globalSearch"
        v-model="state.query" @input="globalQuery" @click="globalQuery" @keydown.enter="checkSearch"/>
    </Teleport>
    <footer class="graphDock" :class="{fromTop:state.module||searchingTop}">
      <div v-if="state.results" class="closeResults" @click="state.results=false"></div>
      <div v-if="state.results" class="searchResults glass">
        <div class="resultLabel">{{formatRule}} <small>{{hits.length}} 项</small><button aria-label="关闭搜索结果" @click="state.results=false"><Icon name="x"/></button></div>
        <div class="queries"><button v-for="key in filters" :key="key" :aria-pressed="key===state.rule" @click="analyze(key)">{{rules[key]}}</button></div>
        <div class="hits">
          <button v-for="n in hits" :key="n.id" :style="{'--glow':kinds[n.kind].color}" @click="inspect(n,true)">
            <i></i><span>{{labelFor(n)}}</span><small>{{kinds[n.kind].name}} · {{assetLinks(n)}} 条关系</small><Icon name="next"/>
          </button>
          <p v-if="!hits.length">没有匹配项</p>
        </div>
      </div>
      <template v-if="!state.module">
        <div class="metrics glass">
          <button v-for="[value,name,en,rule] in stats" :key="rule" @click="analyze(rule)">
            <span>{{name}} <small>{{en}}</small></span><b :key="value">{{loading?'—':value??'—'}}</b>
          </button>
        </div>
        <div class="findGraph glass">
          <div class="askStar">
            <input ref="search" v-model="state.query" type="search" aria-label="搜索星图" placeholder="向星图提问或搜索资产… Ask your graph"
              @input="searchingTop=false;typeQuery()" @click="searchingTop=false" @keydown.enter="checkSearch"/>
            <button class="analysis" aria-label="星图分析" @click="sendQuery">分析 →</button>
          </div>
          <div class="starQuick">
            <button v-for="[key,text] in quick" :key="key" @click="analyze(key)">{{text}}<template v-if="key in data.stats"> · {{data.stats[key]}}</template></button>
          </div>
        </div>
      </template>
      <button v-else-if="!selected" class="treeHint glass" @click="globalSearch?.focus();globalQuery()">选择节点查看详情与关联明细 · 搜索节点</button>
    </footer>
    <aside v-if="selected" :key="selected.id" class="neuralDrawer starDetail" :aria-label="kinds[selected.kind].name+'详情'">
      <header>
        <span :style="{color:kinds[selected.kind].color}">{{kinds[selected.kind].name}} · {{kinds[selected.kind].en}}</span>
        <button type="button" aria-label="关闭详情" @click="closePanel">×</button>
      </header>
      <article class="assetDetail" :style="{'--glow':kinds[selected.kind].color}">
        <h2>{{labelFor(selected)}}</h2><code>{{selected.id}}</code>
        <div class="facts">
          <span v-if="selected.kind!=='repo'">{{selected.registered?'已登记':'自动发现'}}</span>
          <span v-if="selected.branch">分支 · {{selected.branch}}</span>
          <span v-if="selected.version">版本 · {{selected.version}}</span>
          <span v-if="selected.uses!=null">使用 {{selected.uses}} 次</span>
          <span v-if="selected.bound!=null">{{selected.bound?'已绑定':'未绑定'}}</span>
          <span v-if="selected.mcpUnknown">MCP 状态未知</span>
          <span v-if="selected.project">项目 · {{selected.project}}</span>
          <span v-if="selected.mine">{{[selected.category||'未分类',selected.subcategory].filter(Boolean).join(' / ')}}</span>
          <span v-if="selected.conflict" class="bad">版本冲突</span>
          <span v-if="selected.update || selected.pending">可更新 {{selected.pending||''}}</span>
        </div>
        <div class="summary">
          <strong>✦ 关联概览 · Insights</strong>
          <span v-if="links.length">有效关联中，指向其他资产 {{insight.outgoing}} 条，来自其他资产 {{insight.incoming}} 条。</span>
          <span v-else>尚无关联记录。</span>
          <span v-if="insight.unresolved" class="bad">另有 {{insight.unresolved}} 条关系待核对。</span>
        </div>
        <div class="goManage">
          <a :href="selected.link?.startsWith('/registry') ? '/overview' : selected.link">{{selected.kind==='repo'?'进入仓库技能':selected.link?.startsWith('/registry')?'前往概览':'进入'+kinds[selected.kind].name+'管理'}} <Icon name="next"/></a>
          <button v-if="links.length" @click="showModule(selected.kind==='repo'?'skill':selected.kind,'related:'+selected.id)">查看关系</button>
          <button v-if="selected.kind==='repo'" @click="showModule('skill',selected.id)">展开技能</button>
        </div>
        <div class="connections">关联明细 <small>{{links.length}}</small><span>箭头表示关系方向</span></div>
        <p v-if="!links.length">暂无关联记录</p>
        <GraphLinks :links="links" @inspect="inspect"/>
      </article>
    </aside>
    <PanelDrawer v-if="state.settings" class="neuralDrawer" title="星图设置" @close="state.settings=false">
      <div class="graphSettings">
        <strong>星核配色</strong>
        <div class="presetList">
          <button v-for="theme in THEME_PRESETS" :key="theme.id" @click="setTheme(theme)"
            :aria-pressed="themeKeys.every(key=>prefs.theme[key]===theme[key])">
            {{theme.name}}<i v-for="key in themeKeys.slice(0,3)" :key="key" :style="{'--glow':theme[key]}"></i>
          </button>
        </div>
        <div class="starColors">
          <label v-for="(key,i) in themeKeys" :key="key">{{['内焰色','中核色','外晕色','线框色'][i]}}
            <input type="color" v-model="prefs.theme[key]"/>
          </label>
        </div>
        <button @click="setTheme(THEME_PRESETS[0])">恢复蓝紫默认</button>
        <strong>模块显示设置</strong>
        <div class="starCategories">
          <label v-for="m in rawModules" :key="m.kind">
            <input type="color" :aria-label="m.name+'颜色'" v-model="labels[m.kind].color"/>
            <input :aria-label="m.name+'显示名'" :placeholder="m.name" maxlength="8" v-model="labels[m.kind].name"/>
            <input :aria-label="m.name+'英文名'" :placeholder="m.en" maxlength="18" v-model="labels[m.kind].en"/>
          </label>
        </div>
        <button @click="restoreLabels(null)">恢复模块默认显示</button>
        <label><input type="checkbox" v-model="prefs.paused"/>暂停星图动画</label>
        <label><input type="checkbox" v-model="prefs.reduced"/>减少动态效果</label>
        <button @click="reset">恢复初始视角</button>
        <button @click="load">刷新星图数据</button>
        <p>拖动旋转，滚轮或双指缩放。按 / 搜索，Esc 关闭详情或返回星图。</p>
        <p>星图仅在本机分析。个人提示词只保留管理入口。切换到普通导航后可设置其他配色。</p>
      </div>
    </PanelDrawer>
  </main>
</template>

<style src="./neural.css"></style>
