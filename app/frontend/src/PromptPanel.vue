<script setup>
import {ref,computed,watch,onMounted,nextTick,defineAsyncComponent} from 'vue'
import MarkdownIt from 'markdown-it'
import Icon from './SkillIcon.vue'
import ActionMenu from './ActionMenu.vue'
import AgentBar from './AgentBar.vue'
import {clients,request,submit} from './api'
import {agentIds} from './agentSelection'
import {copyText,confirmAction} from './interaction'
import {currentRoute, isPrototype, newId as uid} from './prototypeRuntime'
import {decodeLibrary, decodeTemplates, encodeLibrary, preference, remember} from './promptLibrary'
import ClientPresets from './ClientPresets.vue'
const WorkflowsPanel=defineAsyncComponent(()=>import('./WorkflowsPanel.vue'))
const MultiAgentPanel=defineAsyncComponent(()=>import('./MultiAgentPanel.vue'))

const key='hub-core-workbench-v2'
const md=new MarkdownIt({html:false,breaks:true}).disable(['link','image','autolink'])
const now=()=>Date.now()

const clone=x=>JSON.parse(JSON.stringify(x))
const stamp=x=>!x?'未记录时间':new Date(x).toLocaleString('zh-CN',{month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit'})
const tones=['#2878ca','#845ace','#159179','#d47334','#c75581','#5677a8']
const version=(body,time=now())=>({body,time})
const item=(title,description,body,attrs={})=>({id:uid(),title,description,versions:[version(body)],folder:'',tags:[],icon:'doc',tone:0,star:false,uses:0,last:0,...attrs})
const last=x=>x.versions.at(-1)
const personalApi='/core-prompts/personal'
const initialRoute=currentRoute()
const requestedTemplate=initialRoute.searchParams.get('template')
const requestedWorkflowTab=initialRoute.pathname==='/workflows'||initialRoute.searchParams.get('tab')==='workflows'||initialRoute.searchParams.has('workflow')
const requestedMultiAgentTab=initialRoute.searchParams.get('tab')==='multi-agent'
const prefs=preference(key,{})
const db=ref({prompts:[],global:[],folders:[],colors:{},drafts:preference(key+'-drafts',{},true),
  tab:requestedTemplate?1:currentRoute().searchParams.get('tab')==='agent'?2:currentRoute().searchParams.has('q')?0:prefs.tab||0,scope:'all',view:prefs.view||'list',
  sort:prefs.sort||'默认排序',agent:prefs.agent||'codex'})
const persistent=ref(true)
watch(()=>[db.value.tab,db.value.view,db.value.sort,db.value.agent],([tab,view,sort,agent])=>{
  if(!remember(key,{tab,view,sort,agent})) persistent.value=false
})
watch(()=>db.value.drafts,drafts=>{
  if(!remember(key+'-drafts',drafts,true)) persistent.value=false
},{deep:true})
const state=ref(null),busy=ref(false),error=ref(''),ready=ref(false)
const file=ref(null),fileError=ref(''),preview=ref(null)
const api='/asset-sync/prompts/'
const versionApi='/asset-sync/global-prompts/'
const presetPanel=ref(null)
const targetReady=id=>!!state.value?.bindings[id]&&!state.value.scan_only?.includes(id)
const writable=id=>targetReady(id)&&(id!=='workbuddy'||state.value.bindings[id].workspace||state.value.bindings[id].prompt_path)
async function run(task){
  if(busy.value)return
  busy.value=true
  error.value=warning.value=''
  try{await task()}
  catch(e){
    const msg=e instanceof TypeError?'无法连接本机服务，请重试。':e.message
    if(pane.value){warning.value=msg;nextTick(()=>dialog.value?.querySelector('[role=alert]')?.scrollIntoView({block:'nearest'}))}
    else error.value=msg
  }finally{busy.value=false}
}
async function loadState(){
  state.value=await request('/asset-sync')
  if(state.value.visibleAgents?.length)agentIds.value=state.value.visibleAgents
}
async function loadTemplates(){
  db.value.global=decodeTemplates(await request('/core-prompts'))
}
const workflowCount=ref(0)
const multiAgentCount=ref(0)
const workflowsPanelRef=ref(null)
const multiAgentPanelRef=ref(null)
async function loadWorkflowCount(){
  try{
    const [wf,ma]=await Promise.all([request('/workflows?include_errors=1').catch(()=>[]),request('/multi-agent').catch(()=>[])])
    workflowCount.value=Array.isArray(wf)?wf.length:(wf?.items?.length||0)
    multiAgentCount.value=Array.isArray(ma)?ma.length:0
  }catch{}
}
async function init(){
  await run(async()=>{
    const data=await request(personalApi)
    if(!isPrototype&&data.schema_version!==2)throw Error('请重启 Hub 服务以加载新版个人仓库，旧数据未修改。')
    Object.assign(db.value,decodeLibrary(data))
    if(!['workflows','multi-agent'].includes(scope.value)&&!byId(scope.value)&&!systems.some(([id])=>id===scope.value))selectGroup('all',{force:true})
    ready.value=true
    await Promise.all([loadTemplates(),loadState(),loadWorkflowCount()])
    if(requestedMultiAgentTab){
      db.value.tab=0
      db.value.scope='multi-agent'
    }else if(requestedWorkflowTab){
      db.value.tab=0
      db.value.scope='workflows'
    }else if(requestedTemplate){
      const match=db.value.global.find(row=>row.id===requestedTemplate)
      if(match)editor(match,true)
      else error.value='这份通用指令已移除，请刷新列表后重试。'
    }
    if(db.value.tab===2)await inspect()
  })
}
onMounted(init)
async function commit(change,done){
  await run(async()=>{
    const snapshot=decodeLibrary(clone({...encodeLibrary(db.value),revision:db.value.revision}))
    const drafts=clone(db.value.drafts)
    try{
      change()
      const saved=await submit(personalApi+'?revision='+db.value.revision,'PUT',encodeLibrary(db.value))
      db.value.revision=saved.revision
    }catch(e){
      Object.assign(db.value,snapshot,{drafts})
      if(obj.value&&pane.value==='edit')obj.value=db.value.prompts.find(p=>p.id===obj.value.id)
      targets.value=db.value.prompts.filter(p=>targets.value.some(t=>t.id===p.id))
      throw e
    }
    done?.()
  })
}
const agent=computed(()=>agentIds.value.includes(db.value.agent)?db.value.agent:agentIds.value[0])
const q=ref(currentRoute().searchParams.get('q')||''),tag=ref(''),selected=ref([]),collapsed=ref([]),drag=ref(null),over=ref(''),notice=ref('')
const showFolders=ref(false)
const sections=['我的提示词','通用指令','Agent 指令']
const scope=computed(()=>db.value.scope)
const folders=computed(()=>db.value.folders)
const byId=id=>folders.value.find(f=>f.id===id)
const branch=id=>folders.value.filter(f=>f.parent===id).flatMap(f=>[f.id,...branch(f.id)])
function tree(parent='',level=0){return folders.value.filter(x=>x.parent===parent).flatMap(f=>[{...f,level},...tree(f.id,level+1)])}
const folderTree=computed(()=>tree())
const visibleFolders=computed(()=>folderTree.value.filter(f=>!collapsed.value.some(id=>branch(id).includes(f.id))))
const path=id=>id&&byId(id)?(byId(id).parent?path(byId(id).parent)+' / ':'')+byId(id).name:'未分类'
const systems=[['all','全部提示词','stack'],['star','我的收藏','star'],['recent','最近使用','clock'],['none','未分类','archive'],['trash','回收站','trash']]
function group(s){
 const pool=db.value.prompts.filter(p=>!!p.trash===(s==='trash'))
 const subtree=new Set([s,...branch(s)])
 return pool.filter(p=>s==='all'||s==='trash'||(s==='star'?p.star:s==='recent'?p.last:s==='none'?!p.folder:subtree.has(p.folder)))
}
const label=computed(()=>scope.value==='workflows'?'工作流':scope.value==='multi-agent'?'多 Agent 协作':(systems.find(x=>x[0]===scope.value)?.[1]||path(scope.value)))
const result=computed(()=>['workflows','multi-agent'].includes(scope.value)?[]:group(scope.value).filter(p=>(!tag.value||p.tags.includes(tag.value))&&[p.title,p.description,last(p).body,...p.tags].join(' ').toLowerCase().includes(q.value.toLowerCase().trim())).sort((a,b)=>{
 const mode=db.value.sort
 if(mode==='名称排序')return a.title.localeCompare(b.title,'zh')
 if(mode==='使用次数')return b.uses-a.uses
 if(mode==='最近修改')return last(b).time-last(a).time
 if(mode==='最近使用'||scope.value==='recent')return b.last-a.last
 return Number(b.star)-Number(a.star)||last(b).time-last(a).time
}))
const rows=result
const chosen=computed(()=>result.value.filter(p=>selected.value.includes(p.id)))
const all=computed(()=>!!rows.value.length&&rows.value.every(p=>selected.value.includes(p.id)))
watch([q,tag,scope,()=>db.value.view,()=>db.value.sort],()=>{selected.value=[]})
function syncUrlScope(){
 if(isPrototype)return
 try{
  const url=new URL(window.location.href)
  if(url.pathname==='/workflows')url.pathname='/core'
  if(db.value.tab===0&&(db.value.scope==='workflows'||db.value.scope==='multi-agent'))url.searchParams.set('tab',db.value.scope)
  else if(db.value.tab===2)url.searchParams.set('tab','agent')
  else if(['workflows','multi-agent','agent'].includes(url.searchParams.get('tab')))url.searchParams.delete('tab')
  window.history.replaceState(window.history.state,'',url.pathname+url.search+url.hash)
 }catch{}
}
async function confirmLeaveCanvas(){
 if(db.value.tab!==0)return true
 if(scope.value==='workflows'&&workflowsPanelRef.value?.hasUnsavedChanges?.()){
  return confirmAction('当前工作流画布有未保存更改，确定离开吗？')
 }
 if(scope.value==='multi-agent'&&multiAgentPanelRef.value?.hasUnsavedChanges?.()){
  return confirmAction('当前多 Agent 协作画布有未保存更改，确定离开吗？')
 }
 return true
}
async function selectGroup(s,{force=false}={}){
 if(s===db.value.scope){showFolders.value=false;return}
 if(!force&&!(await confirmLeaveCanvas()))return
 showFolders.value=false;db.value.scope=s;tag.value=q.value='';selected.value=[]
 syncUrlScope()
}
async function selectTag(t){
 if(['workflows','multi-agent'].includes(scope.value)){
  if(!(await confirmLeaveCanvas()))return
  db.value.scope='all'
  q.value=''
  selected.value=[]
  tag.value=t
  showFolders.value=false
  syncUrlScope()
  return
 }
 tag.value=tag.value===t?'':t
 showFolders.value=false
}
function backToSearch(){
 const input=document.querySelector('main .pw input[type=search], main .pw input[placeholder*="搜索"]')
 if(input){input.scrollIntoView({block:'center'});input.focus({preventScroll:true})}
 else window.scrollTo({top:0})
}
function selectResults(){selected.value=all.value?selected.value.filter(id=>!rows.value.some(r=>r.id===id)):[...new Set([...selected.value,...rows.value.map(r=>r.id)])]}
async function tab(i,{force=false}={}){
 if(i===db.value.tab){showFolders.value=false;return}
 if(!force&&!(await confirmLeaveCanvas()))return
 db.value.tab=i;notice.value='';showFolders.value=false;selected.value=[]
 syncUrlScope()
}
function toggle(set,id){return set.includes(id)?set.filter(x=>x!==id):[...set,id]}
let timer
function toast(text){notice.value=text;clearTimeout(timer);timer=setTimeout(()=>notice.value='',2600)}
const pane=ref(''),dialog=ref(null),obj=ref(null),form=ref({}),mode=ref(''),full=ref(false),warning=ref(''),targets=ref([]),values=ref({}),versionId=ref(1),dest=ref(''),picked=ref([]),editTag=ref(''),tagColor=ref(0),word=ref(''),merge=ref('')
const current=computed(()=>obj.value?.versions?.[versionId.value-1]?.body??'')
const vars=body=>[...new Set(Array.from(body.matchAll(/\{\{\s*([^{}\n]+?)\s*\}\}/g),x=>x[1]))]
const filled=computed(()=>current.value.replace(/\{\{\s*([^{}\n]+?)\s*\}\}/g,(_,n)=>values.value[n]||'{{'+n+'}}'))
function open(id,x=null){
 notice.value='';pane.value=id;obj.value=x;warning.value='';full.value=false;values.value={};word.value='';picked.value=[];mode.value='';targets.value=[]
 versionId.value=x?.versions?.length||1
 nextTick(()=>{if(dialog.value&&!dialog.value.open)dialog.value.showModal();dialog.value?.querySelector('.body')?.scrollTo(0,0)})
}
function close(){dialog.value?.close();pane.value='';mode.value=''}
const isGlobal=computed(()=>pane.value==='general')
const draftKey=computed(()=>(isGlobal.value?'global:':'mine:')+(obj.value?.id||'new'))
function editor(x=null,global=false,edit=false,source=null){
 open(global?'general':'edit',x)
 const draft=source?null:db.value.drafts[draftKey.value]
 form.value=clone(draft||{title:x?.title||source?.title||'',description:x?.description||source?.description||'',body:x?last(x).body:source?.body||'',base:x?.revision||last(x||{versions:[]})?.time||0,folder:x?.folder??(byId(scope.value)?scope.value:''),tags:x?.tags||[]})
 form.value.tags=form.value.tags.filter(t=>Object.hasOwn(db.value.colors,t))
 if(!byId(form.value.folder))form.value.folder=''
 mode.value=edit?'编辑':'预览'
}
watch(form,f=>{if(mode.value==='编辑'&&['edit','general'].includes(pane.value))db.value.drafts[draftKey.value]=clone(f)},{deep:true,flush:'sync'})
function save(){
 const x=obj.value, f=form.value
 if(!f.title.trim()||!f.body.trim()){warning.value='请填写名称和正文';return}
 if(x&&f.base!==(x.revision||last(x).time||0)){warning.value='已有更新版本。请先复制草稿，再丢弃草稿并重新打开。';return}
 if(isGlobal.value)return saveGlobal(f)
 const attrs={folder:byId(f.folder)?f.folder:'',tags:f.tags}
 commit(()=>{
  if(x){
    if(last(x).body!==f.body||x.title!==f.title||x.description!==f.description){
      Object.assign(last(x),{title:x.title,description:x.description})
      x.versions.push(version(f.body))
    }
    Object.assign(x,attrs,{title:f.title.trim(),description:f.description})
  }else db.value.prompts.unshift(item(f.title.trim(),f.description,f.body,attrs))
 },()=>{
  delete db.value.drafts[draftKey.value]
  if(!x){tab(0,{force:true});selectGroup(attrs.folder||'all',{force:true})}
  close();toast('已保存到我的提示词')
 })
}
function saveGlobal(f){
 const target=obj.value
 return run(async()=>{
   await submit('/core-prompts/templates/'+(target?.id||uid())+'?revision='+(target?.revision||''),'PUT',
     {name:f.title.trim(),description:f.description,content:f.body})
   delete db.value.drafts[draftKey.value]
   close();tab(1);globalQuery.value='';await loadTemplates();toast('已保存通用指令，生效版本保持不变')
 })
}
function discard(){delete db.value.drafts[draftKey.value];close();toast('已丢弃编辑草稿')}
function restore(){
 const x=obj.value,v=x.versions[versionId.value-1]
 if(isGlobal.value)return saveGlobal(v)
 commit(()=>{
   Object.assign(last(x),{title:x.title,description:x.description})
   x.versions.push(version(v.body))
   x.title=v.title||x.title
   x.description=v.description??x.description
 },()=>{delete db.value.drafts[draftKey.value];close();toast('已恢复为新版本，保留原有记录')})
}
function prepareCopy(x){
 if(vars(last(x).body).length){open('fill',x);return}
 copy(x,last(x).body)
}
async function copy(x,body){
 const msg=await copyText(body,'已复制正文')
 if(pane.value==='fill')close()
 if(msg&&x)await commit(()=>{x.uses++;x.last=now()})
 if(msg)toast(msg)
}
function move(list,id){
 commit(()=>list.forEach(p=>p.folder=id),()=>{
 selected.value=[];close();toast('已移动到 '+path(id))})
}
function groupAction(id,list){
 open(id);targets.value=[...list];dest.value=list.length===1?list[0].folder:''
}
function dispose(list,del=true){
 commit(()=>list.forEach(x=>x.trash=del),()=>{selected.value=[];close();toast(del?'已移入回收站':'已恢复提示词')})
}
function purge(){
 commit(()=>{db.value.prompts=db.value.prompts.filter(x=>!targets.value.includes(x))},()=>{
  for(const x of targets.value)delete db.value.drafts['mine:'+x.id]
  selected.value=[];close();toast('已彻底删除')
 })
}
function folderDialog(f=null,parent=''){open('folder',f);word.value=f?.name||'';dest.value=parent}
function saveFolder(){
 const text=word.value.trim()
 if(!text||systems.some(s=>s[1]===text)||folders.value.some(f=>f.id!==obj.value?.id&&f.name===text)){warning.value='请填写不重复的文件夹名称';return}
 const id=obj.value?.id||uid()
 commit(()=>{
 if(obj.value)byId(id).name=text
 else folders.value.push({id,name:text,parent:dest.value})
 },()=>{
 collapsed.value=collapsed.value.filter(k=>k!==dest.value)
 selectGroup(id);close();toast('文件夹已保存')
 })
}
async function deleteFolder(){
 const id=obj.value.id
 if(!await confirmAction('删除文件夹？其中的提示词移至未分类，子文件夹上移一级。'))return
 commit(()=>{
 folders.value.filter(f=>f.parent===id).forEach(f=>f.parent=obj.value.parent)
 db.value.prompts.filter(p=>p.folder===id).forEach(p=>p.folder='')
 db.value.folders=folders.value.filter(f=>f.id!==id)
 },()=>{
 selectGroup('none');close()
 })
}
function drop(id){
 const x=drag.value;drag.value=null;over.value=''
 if(!x)return
 if(x.type==='prompt'){move(x.list,id);return}
 const f=byId(x.id)
 if(!f||id===x.id||!byId(id)||f.parent!==byId(id).parent){toast('请拖到同级文件夹排序');return}
 const at=folders.value.indexOf(byId(id))
 commit(()=>{
 folders.value.splice(folders.value.indexOf(f),1)
 folders.value.splice(at,0,f)
 })
}
function tagDialog(t=''){open('tags');editTag.value=word.value=t;tagColor.value=db.value.colors[t]||0;merge.value=''}
function updateTag(action){
 const old=editTag.value,newName=action==='delete'?'':action==='merge'?merge.value:word.value.trim()
 if(action!=='delete'&&(Object.hasOwn(Object.prototype,newName)||!newName||newName!==old&&action!=='merge'&&Object.hasOwn(db.value.colors,newName))){warning.value='请填写不重复的标签名或选择合并目标';return}
 commit(()=>{
 if(old){
  for(const p of [...db.value.prompts,...Object.values(db.value.drafts)]){
   if(p.tags?.includes(old))p.tags=[...new Set(p.tags.map(t=>t===old?newName:t).filter(Boolean))]
  }
  delete db.value.colors[old]
 }
 if(newName&&action!=='merge')db.value.colors[newName]=tagColor.value
 },()=>{
 tag.value='';tagDialog();toast('已更新标签')
 })
}
function batchTags(){
 commit(()=>targets.value.forEach(p=>p.tags=[...new Set([...p.tags,...picked.value])]),
  ()=>{close();selected.value=[];toast('已添加标签')})
}
function starSelected(){commit(()=>chosen.value.forEach(x=>x.star=true),()=>{selected.value=[];toast('已收藏')})}
function exportRows(list){
 const a=document.createElement('a')
 a.href=URL.createObjectURL(new Blob([JSON.stringify(list.map(x=>({title:x.title,description:x.description,folder:path(x.folder),tags:x.tags,content:last(x).body})),null,2)],{type:'application/json'}))
 a.download='我的提示词.json';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000)
}
const input=ref(null)
async function importFile(e){
 const file=e.target.files[0];if(!file)return
 try{
  const data=JSON.parse(await file.text())
  if(!Array.isArray(data)||!data.length||!data.every(x=>typeof x?.title==='string'&&x.title.trim()&&typeof x.content==='string'&&x.content.trim()))throw Error()
  const result=data.map(x=>item(x.title.trim(),String(x.description||''),x.content,{folder:folders.value.find(f=>path(f.id)===x.folder)?.id||'',tags:Array.isArray(x.tags)?x.tags.filter(t=>typeof t==='string'&&t.trim()&&t.length<=40&&!Object.hasOwn(Object.prototype,t.trim())).map(t=>t.trim()):[]}))
  await commit(()=>{
  for(const x of result)for(const t of x.tags)if(!Object.hasOwn(db.value.colors,t))db.value.colors[t]=0
  db.value.prompts.unshift(...result)
  },()=>{selectGroup('all');toast('已导入 '+data.length+' 条提示词')})
 }catch{toast('请选择由个人仓库导出的 JSON 文件')}
 e.target.value=''
}


const globalQuery=ref('')
const filteredGlobal=computed(()=>db.value.global.filter(x=>
 [x.title,x.description,last(x).body].join(' ').toLowerCase().includes(globalQuery.value.trim().toLowerCase())))
const assigned=x=>Object.entries(state.value?.global_prompts||{}).filter(([,a])=>a.template===x.id)
const globalFor=id=>db.value.global.find(x=>x.id===state.value?.global_prompts?.[id]?.template)
const active=computed(()=>state.value?.prompt_applied?.[agent.value])
const globalVersion=computed(()=>state.value?.global_prompts?.[agent.value]?.version)
const status=computed(()=>{
 if(!writable(agent.value))return targetReady(agent.value)?'待绑定工作区':'未绑定或只读'
 if(fileError.value)return '文件异常'
 if(file.value?.changed)return '本地有修改'
 if(!file.value?.exists)return '尚无文件'
 if(!globalFor(agent.value))return '独立配置'
 return globalFor(agent.value).versions.length>globalVersion.value?'存在新版':'已同步'
})
const available=computed(()=>[...new Set([...agentIds.value,...Object.keys(state.value?.global_prompts||{})])])
let readSequence=0
async function inspect(){
 const seq=++readSequence,id=agent.value
 file.value=null;fileError.value=''
 if(!writable(id))return
 try{
  const result=await request(api+id+'/current')
  if(seq===readSequence)file.value=result
 }catch(e){if(seq===readSequence)fileError.value=e.message}
}
watch([agent,()=>db.value.tab],()=>{if(db.value.tab===2&&state.value)inspect()})
async function reload(){
 await loadState()
 if(db.value.tab===2)await inspect()
}
function distribute(x,v=x.versions.length,ids=[]){
 open('send',x);versionId.value=v;picked.value=[...ids]
}
const distribution=()=>({template:obj.value.id,version:versionId.value,clients:picked.value,independent:true})
watch([versionId,picked,pane],()=>{preview.value=null;warning.value=''}, {flush:'sync'})
function previewGlobal(){
 return run(async()=>{preview.value=await submit(versionApi+'preview','POST',distribution())})
}
function apply(){
 return run(async()=>{
  const payload={...distribution(),fingerprint:preview.value.fingerprint}
  await submit(versionApi+'apply','PUT',payload)
  close();await reload();toast('已应用到 '+payload.clients.length+' 个 Agent')
 })
}
async function removeGlobal(x){
 if(!await confirmAction('删除「'+x.title+'」及其版本记录？'))return
 await run(async()=>{
  await submit('/core-prompts/templates/'+x.id+'?revision='+x.revision,'DELETE')
  delete db.value.drafts['global:'+x.id]
  await loadTemplates();toast('已删除通用指令')
 })
}
function previewClient(id,restore=false){
 return run(async()=>{
  const client=agent.value
  const data=await submit(api+client+(restore?'/restore-preview':'/preview'),'POST',{id})
  open(restore?'rollback':id?'enable':'disable')
  preview.value={...data,id,client,restore}
 })
}
function applyClient(){
 return run(async()=>{
  const {client,id,fingerprint,restore}=preview.value
  await submit(api+client+(restore?'/restore':'/apply'),'PUT',{id,fingerprint})
  close();await reload()
  toast(restore?'已恢复上次备份':id?'已启用预设':'已停用并恢复原文件')
 })
}
function editCurrent(){
 open('local');word.value=file.value.content
}
function saveAgent(){
 return run(async()=>{
  const id=uid(),client=agent.value
  const name=clients[client]+' 独立指令 · '+stamp(now())
  await submit(api+id,'PUT',{name,content:word.value,client})
  await loadState()
  const data=await submit(api+client+'/preview','POST',{id})
  open('enable');preview.value={...data,id,client}
 })
}
async function importExternal(){
 if(!await confirmAction('将外部修改收录为当前独立预设，解除该 Agent 的通用版本关联？客户端文件保持原样。'))return
 await run(async()=>{
  await submit(api+agent.value+'/inspect','POST')
  await reload()
  toast('已重新核对当前文件')
 })
}
async function keep(title,body,global=false){
 if(db.value.drafts[(global?'global:':'mine:')+'new']&&!await confirmAction('有一份未保存的新建草稿。用当前内容替换草稿？'))return
 editor(null,global,true,{title,body})
 db.value.drafts[draftKey.value]=clone(form.value)
}
const panelTitles={fill:'填写变量',move:'移动到文件夹',labels:'批量添加标签',tags:'管理标签',purge:'彻底删除',send:'版本与生效',local:'编辑当前指令',disable:'停用当前指令',enable:'启用独立预设',rollback:'恢复备份',pick:'选择通用指令'}
const panelTitle=computed(()=>panelTitles[pane.value]||(pane.value==='folder'?(obj.value?'管理文件夹':'新建文件夹'):obj.value?.title||(isGlobal.value?'新建通用指令':'新建提示词')))
const submitLabel=computed(()=>['edit','general'].includes(pane.value)&&mode.value==='编辑')
const display=x=>({list:'列表',grid:'卡片',dense:'紧凑'})[x]
const tagStyle=t=>({'--chip':tones[db.value.colors[t]||0]})
const tone=x=>({'--chip':tones[x.tone]})
const savedNotice=computed(()=>!persistent.value?'浏览器无法保存草稿':isPrototype?'示例数据 · 仅用于预览':busy.value?'正在处理…':'')
</script>
<template>
<main id="main" :class="$style.page">
 <header :class="$style.pageHeader">
  <h1><slot name="heading"/></h1>
  <div class="pw-head" :inert="busy||!ready"><a href="/projects?tab=prompt">项目共用提示词 ↗</a>
   <button v-if="db.tab<2 && !(db.tab===0 && ['workflows','multi-agent'].includes(scope))" class="primary" @click="editor(null,db.tab===1,true)"><Icon name="plus"/> {{db.tab?'新建通用指令':'新建提示词'}}</button>
   <button v-else-if="db.tab===2" class="primary" :disabled="!writable(agent)" @click="open('pick')">选择通用指令</button>
  </div>
 </header>
 <div class="pw" :aria-busy="busy">
 <div class="bar issue" v-if="error" role="alert">{{error}}<button @click="init">重新加载</button></div>
 <section v-if="ready" class="shell" :inert="busy">
  <div class="bar work-tabs">
   <button v-for="(s,i) in sections" :key="s" :aria-pressed="db.tab===i" @click="tab(i)"><Icon :name="['repo','stack','terminal'][i]"/>{{s}}</button>
   <small class="right hint">{{savedNotice}}</small>
  </div>
  <div v-if="db.tab===0" class="library">
   <button class="folderToggle" :aria-expanded="showFolders" @click="showFolders=!showFolders"><Icon name="folder"/>{{label}}<Icon class="right" :name="showFolders?'up':'down'"/></button>
   <aside class="side" :class="{expanded:showFolders}">
    <div class="shortcuts">
     <button v-for="[id,text,icon] in systems.slice(0,4)" :key="id" :class="{on:scope===id}" @click="selectGroup(id)" @dragover.prevent @drop.prevent="id==='none'&&drop('')"><Icon :name="icon"/>{{text}}<small>{{group(id).length}}</small></button>
    </div>
    <div class="line aside-title">编排画布</div>
    <div class="shortcuts">
     <button :class="{on:scope==='workflows'}" @click="selectGroup('workflows')"><Icon name="workflow"/>工作流<small>{{workflowCount}}</small></button>
     <button :class="{on:scope==='multi-agent'}" @click="selectGroup('multi-agent')"><Icon name="agents"/>多 Agent 协作<small>{{multiAgentCount}}</small></button>
    </div>
    <div class="line aside-title">文件夹<button title="新建文件夹" aria-label="新建文件夹" @click="folderDialog()"><Icon name="plus"/></button></div>
    <div v-for="f in visibleFolders" :key="f.id" class="folder" :class="{on:scope===f.id,over:over===f.id}" :style="{paddingLeft:5+f.level*15+'px'}"
     draggable="true" @dragstart="drag={type:'folder',id:f.id}" @dragover.prevent="over=f.id" @dragleave="over=''" @dragend="over='';drag=null" @drop.prevent="drop(f.id)">
     <button v-if="branch(f.id).length" :aria-label="'展开或折叠'+f.name" :aria-expanded="!collapsed.includes(f.id)" @click="collapsed=toggle(collapsed,f.id)"><Icon :name="collapsed.includes(f.id)?'next':'down'"/></button>
     <span v-else class="indent"/>
     <button class="folderName" @click="selectGroup(f.id)" :title="path(f.id)"><Icon name="folder"/><span>{{f.name}}</span></button>
     <small>{{group(f.id).length}}</small>
     <button class="manage" :aria-label="'管理'+f.name" :title="'管理'+f.name" @click="folderDialog(f)"><Icon name="more"/></button>
    </div>
    <div class="line aside-title">标签<button @click="tagDialog()" title="管理标签" aria-label="管理标签"><Icon name="settings"/></button></div>
    <div class="tagCloud"><button v-for="(_,t) in db.colors" :key="t" :class="{on:tag===t}" :style="tagStyle(t)" @click="selectTag(t)"><i/>{{t}}</button></div>
    <div class="shortcuts bottom"><button :class="{on:scope==='trash'}" @click="selectGroup('trash')"><Icon name="trash"/>回收站<small>{{group('trash').length}}</small></button></div>
   </aside>
   <div class="listArea">
    <WorkflowsPanel v-if="scope==='workflows'" ref="workflowsPanelRef" embedded @count="workflowCount=$event" />
    <MultiAgentPanel v-else-if="scope==='multi-agent'" ref="multiAgentPanelRef" @count="multiAgentCount=$event" />
    <template v-else>
    <div class="bar filters">
     <label class="search"><Icon name="search"/><input v-model="q" type="search" placeholder="搜索名称、正文或标签…" aria-label="搜索提示词"><kbd v-if="!q">/</kbd></label>
     <label class="sort"><Icon name="sort"/><select v-model="db.sort" aria-label="排序"><option v-for="x in ['默认排序','最近修改','最近使用','使用次数','名称排序']" :key="x">{{x}}</option></select></label>
     <div class="switches"><button v-for="v in ['list','grid','dense']" :title="display(v)" :aria-label="display(v)" :key="v" :aria-pressed="db.view===v" @click="db.view=v"><Icon :name="v==='dense'?'bars':v"/></button></div>
     <span class="vline"/>
     <input ref="input" type="file" hidden accept=".json" @change="importFile">
     <button @click="input.click()" title="导入个人提示词 JSON" aria-label="导入"><Icon name="download" style="transform:rotate(180deg)"/>导入</button>
     <button aria-label="导出" @click="exportRows(chosen.length?chosen:result)" :disabled="!result.length"><Icon name="download"/>导出</button>
    </div>
    <div class="bar breadcrumb">
     <b>{{label}}</b><span class="counter">{{result.length}}</span><button v-if="db.view==='grid'&&rows.length" @click="selectResults">{{all?'取消全选':'全选筛选结果'}}</button>
     <button v-if="tag" class="badge" :style="tagStyle(tag)" @click="tag=''">{{tag}} <Icon name="x"/></button>
     <button v-if="scope==='trash'&&group('trash').length" class="right red" @click="groupAction('purge',group('trash'))">清空回收站</button>
     <span v-else-if="q" class="right">当前范围内搜索</span>
     <button v-else-if="byId(scope)" class="right" @click="folderDialog(folderTree.find(f=>f.id===scope))"><Icon name="settings"/>管理文件夹</button>
     <small v-else-if="scope==='all'" class="right hint">拖动提示词可移入文件夹</small>
    </div>
    <div class="results" :class="db.view">
     <div class="row cols">
      <input type="checkbox" aria-label="全选筛选结果" :checked="all" :disabled="!rows.length" :indeterminate="!all&&rows.some(x=>selected.includes(x.id))" @change="selectResults">
      <span>名称与说明</span><span class="tags">标签</span><span class="uses">使用次数</span><span class="actions">操作</span>
     </div>
     <article class="row prompt" v-for="p in rows" :key="p.id" :class="{checked:selected.includes(p.id)}"
        :draggable="!p.trash" @dragstart="drag={type:'prompt',list:selected.includes(p.id)?chosen:[p]}" @dragend="over='';drag=null">
      <div class="checks"><input type="checkbox" v-model="selected" :value="p.id" :aria-label="'选择'+p.title">
       <button v-if="!p.trash" class="fav" :class="{star:p.star}" :aria-label="p.star?'取消收藏':'收藏'" :title="p.star?'取消收藏':'收藏'" @click="commit(()=>p.star=!p.star)"><Icon name="star"/></button>
      </div>
      <button class="summary" @click="editor(p)" :title="'预览 '+p.title">
       <span class="tile" :style="tone(p)"><Icon :name="p.icon"/></span>
       <span class="name"><b>{{p.title}}</b><small>{{p.description||last(p).body}}</small></span>
      </button>
      <div class="tags"><button v-for="t in p.tags" :key="t" class="badge" :style="tagStyle(t)" @click="tag=tag===t?'':t">{{t}}</button></div>
      <span class="uses">{{p.uses}}</span>
      <div class="actions" v-if="!p.trash">
       <button class="copy" :title="vars(last(p).body).length?'填写变量并复制':'复制正文'" @click="prepareCopy(p)"><Icon name="copy"/>复制</button>
       <button title="编辑" aria-label="编辑" @click="editor(p,false,true)"><Icon name="pen"/></button>
       <button title="移动到文件夹" aria-label="移动到文件夹" @click="groupAction('move',[p])"><Icon name="move"/></button>
       <button title="另存为通用指令" aria-label="另存为通用指令" @click="keep(p.title,last(p).body,true)"><Icon name="stack"/></button>
       <button class="danger" title="移入回收站" aria-label="移入回收站" @click="dispose([p])"><Icon name="trash"/></button>
      </div>
      <div class="actions" v-else><button @click="dispose([p],false)">恢复</button><button class="red" @click="groupAction('purge',[p])">彻底删除</button></div>
     </article>
    </div>
    <div v-if="!result.length" class="blank"><Icon name="repo"/><b>{{q||tag?'没有匹配的提示词':scope==='trash'?'回收站为空':'这里还没有提示词'}}</b>
     <button v-if="q||tag" @click="q=tag=''">清除筛选</button><button v-else-if="scope!=='trash'" @click="editor(null,false,true)">新建提示词</button></div>
    <div class="bar resultEnd"><span>共 {{result.length}} 项</span><button v-if="result.length>8" class="right" @click="backToSearch"><Icon name="up"/>返回搜索</button></div>
    </template>
   </div>
  </div>
  <div v-else-if="db.tab===1" class="area">
   <div class="bar"><h2>通用指令</h2><small>保存新版本后，已生效的 Agent 继续使用原版本。</small>
    <label class="search right"><Icon name="search"/><input v-model="globalQuery" type="search" placeholder="搜索通用指令…" aria-label="搜索通用指令"></label>
   </div>
   <p v-if="db.global.length&&!filteredGlobal.length">没有匹配的通用指令。</p>
   <div v-if="!db.global.length" class="blank"><b>尚无通用指令</b><button @click="editor(null,true,true)">新建通用指令</button></div>
   <div v-for="x in filteredGlobal" :key="x.id" class="directive">
    <span class="tile" :style="tone(x)"><Icon name="doc"/></span>
    <div class="detail"><button class="title" @click="editor(x,true)">{{x.title}}</button><small>v{{x.versions.length}}</small>
     <p>{{x.description||last(x).body.slice(0,80)}}</p>
     <div class="tags"><button v-for="[id,a] in assigned(x)" :key="id" class="badge" @click="db.agent=id;tab(2)">{{clients[id]}} · v{{a.version}}</button><small v-if="!assigned(x).length">尚未生效</small></div>
    </div>
    <div class="bar">
     <button @click="editor(x,true,true)"><Icon name="pen"/>编辑</button>
     <button @click="copy(null,last(x).body)">复制正文</button>
     <button @click="distribute(x)">版本与生效</button>
     <ActionMenu label="更多操作">
      <button @click="editor(x,true);mode='历史版本'">版本历史</button>
      <button @click="keep(x.title,last(x).body)">存到我的提示词</button>
      <button @click="presetPanel.copyTo({name:x.title,description:x.description,content:last(x).body})">复制到其他应用</button>
      <button @click="keep(x.title,last(x).body,true)">复制为新指令</button>
      <button class="red" :disabled="!!assigned(x).length" @click="removeGlobal(x)">删除</button>
     </ActionMenu>
    </div>
   </div>
  </div>
  <div v-else class="area">
   <AgentBar :current="agent" :busy="busy" :bindings="state?.bindings" @select="id=>db.agent=id"/>
   <div class="device">
    <div class="bar"><Icon :agent="agent"/><h2>{{clients[agent]}}</h2><span class="badge">{{status}}</span>
     <button class="right" @click="run(reload)">刷新</button></div>
    <p v-if="fileError" role="alert" class="red">{{fileError}}</p>
    <a v-if="!writable(agent)||fileError" :href="'/adapters?client='+agent">前往适配器检查绑定 ↗</a>
    <template v-if="file">
     <p>目标文件　<code>{{file.path}}</code></p>
     <p>当前来源　{{globalFor(agent)?globalFor(agent).title+' · v'+globalVersion:state?.prompts[active]?.name||'客户端独立指令'}}</p>
     <div class="bar">
      <button v-if="file.changed&&file.content" @click="importExternal">收录外部修改</button>
      <button :disabled="file.changed" @click="editCurrent">编辑当前指令</button>
      <button class="ghost" :disabled="!file.content" @click="keep(clients[agent]+' 指令',file.content)">存到我的提示词</button>
      <button class="ghost" v-if="globalFor(agent)" @click="distribute(globalFor(agent),globalFor(agent).versions.length,[agent])">对比最新版本</button>
      <button v-if="active" class="red" :disabled="file.changed" @click="previewClient(null)">停用</button>
      <button class="ghost" :disabled="!file.backup||file.changed" @click="previewClient(null,true)">恢复备份</button>
     </div>
     <div v-if="file.content" class="md" v-html="md.render(file.content)"/>
     <p v-else>{{file.changed?'目标文件已删除或清空，请先核对外部修改。':'尚无正文，可选择通用指令或启用预设。'}}</p>
    </template>
   </div>
  </div>
  <ClientPresets v-if="db.tab!==0" :key="db.tab+agent" ref="presetPanel" :state="state" :client="db.tab===2?agent:undefined"
    @changed="run(reload)" @preview="previewClient" @keep="keep"/>
 </section>
 <div v-if="chosen.length&&db.tab===0" class="bulk bar" :inert="busy">
  <button @click="selected=[]" aria-label="取消选择"><Icon name="x"/></button><b>已选 {{chosen.length}} 项</b>
  <template v-if="scope!=='trash'"><button @click="groupAction('move',chosen)">移动</button><button @click="groupAction('labels',chosen)">添加标签</button>
  <button @click="starSelected()">收藏</button><button @click="exportRows(chosen)">导出</button><button class="red" @click="dispose(chosen)">移入回收站</button></template>
  <template v-else><button @click="dispose(chosen,false)">恢复</button><button class="red" @click="groupAction('purge',chosen)">彻底删除</button></template>
 </div>
 <div v-if="notice&&!pane" class="toast" role="status">{{notice}}</div>


 <dialog :inert="busy" ref="dialog" class="pop" :class="{editor:['edit','general','local','send'].includes(pane),wide:full}" @cancel.prevent="!busy&&close()" :aria-label="panelTitle" @keydown.ctrl.enter.prevent="submitLabel&&save()">
  <template v-if="pane">
   <header class="bar"><h2>{{panelTitle}}</h2><button class="right" v-if="['edit','general','local','send'].includes(pane)" @click="full=!full" title="切换全屏"><Icon name="expand"/>{{full?'还原':'全屏'}}</button><button :class="{right:!['edit','general','local','send'].includes(pane)}" @click="close" aria-label="关闭"><Icon name="x"/></button></header>
   <div class="body">
   <template v-if="['edit','general'].includes(pane)">
    <div class="switches">
     <button v-for="m in obj?(obj.trash?['预览']:['预览','编辑','历史版本','属性']):['编辑','预览']" :key="m" :aria-pressed="mode===m" @click="mode=m;warning=''">{{m}}</button>
    </div>
    <template v-if="mode==='编辑'">
     <label>名称<input v-model="form.title" placeholder="提示词名称" maxlength="120"></label>
     <label>使用说明<input v-model="form.description" maxlength="1200" placeholder="适用的任务和预期输出"></label>
     <template v-if="!isGlobal">
      <label>所属文件夹<select v-model="form.folder"><option value="">未分类</option><option v-for="f in folderTree" :value="f.id" :key="f.id">{{path(f.id)}}</option></select></label>
      <div class="tags"><small v-if="!Object.keys(db.colors).length">可在仓库左栏创建标签</small><button v-for="(_,t) in db.colors" :key="t" :style="tagStyle(t)" :class="{badge:form.tags.includes(t)}" :aria-pressed="form.tags.includes(t)" @click="form.tags=toggle(form.tags,t)"><Icon v-if="form.tags.includes(t)" name="check"/>{{t}}</button></div>
     </template>
     <div class="bar"><b>正文 · Markdown</b><small class="right" v-pre>用 {{变量名}} 留出填写位置</small></div>
     <div :class="{split:full}"><textarea maxlength="262144" v-model="form.body" aria-label="提示词正文" placeholder="输入提示词内容…" autofocus/><div v-if="full" class="md" v-html="md.render(form.body)"/></div>
     <small>{{form.body.length}} 字符 · Ctrl + Enter 保存</small>
    </template>
    <template v-if="mode==='预览'">
     <div class="bar"><small>{{isGlobal?'通用指令':path(form.folder)}}</small><small v-if="obj">v{{obj.versions.length}}</small><span v-for="t in form.tags" :key="t" class="badge" :style="tagStyle(t)">{{t}}</span></div>
     <p v-if="form.description">{{form.description}}</p>
     <div class="md" v-html="md.render(form.body||'尚未填写正文')"/>
     <small>{{form.body.length}} 字符{{obj&&!isGlobal?' · 已复制 '+obj.uses+' 次':''}}</small>
    </template>
    <template v-if="mode==='历史版本'">
     <p>恢复会另存为新版本，已分发的指令保持不变。</p>
     <div class="bar"><button v-for="(_,i) in obj.versions" :key="i" :class="{on:versionId===i+1}" @click="versionId=i+1">v{{i+1}} · {{stamp(obj.versions[i].time)}}</button></div>
     <div :class="{split:versionId!==obj.versions.length}"><div><b>所选 v{{versionId}}</b><pre>{{current}}</pre></div><div v-if="versionId!==obj.versions.length"><b>最新 v{{obj.versions.length}}</b><pre>{{last(obj).body}}</pre></div></div>
    </template>
    <template v-if="mode==='属性'"><p>{{isGlobal?'通用指令':path(obj.folder)}}</p><p>最近修改　{{stamp(last(obj).time)}}</p><p>版本数量　{{obj.versions.length}}</p><p v-if="!isGlobal">复制次数　{{obj.uses}}</p><p v-else>当前生效　{{assigned(obj).map(([id])=>clients[id]).join('、')||'无'}}</p></template>
    <div v-if="db.drafts[draftKey]" class="bar"><small>有未提交的本地草稿</small><button @click="discard">丢弃草稿</button></div>
   </template>
   <template v-if="pane==='folder'">
    <label>文件夹名称<input v-model="word" maxlength="40" @keyup.enter="saveFolder" autofocus></label>
    <p v-if="dest">上级文件夹　{{path(dest)}}</p>
    <div class="bar" v-if="obj"><button v-if="obj.level<2" @click="folderDialog(null,obj.id)">新建子文件夹</button><button class="red" @click="deleteFolder">删除文件夹</button></div>
   </template>
   <template v-if="pane==='tags'">
    <div class="tags"><button v-for="(_,t) in db.colors" :key="t" :style="tagStyle(t)" :class="{badge:editTag===t}" @click="tagDialog(t)">{{t}}</button><button @click="tagDialog()">＋ 新建</button></div>
    <label>{{editTag?'重命名':'标签名'}}<input v-model="word" maxlength="22" placeholder="填写标签名称"></label>
    <div class="bar"><button v-for="(c,i) in tones" :key="i" class="swatch" :style="{background:c}" @click="tagColor=i" :aria-label="'颜色 '+(i+1)"><Icon v-if="tagColor===i" name="check"/></button></div>
    <div v-if="editTag" class="bar"><select v-model="merge"><option value="">合并到其他标签</option><option v-for="t in Object.keys(db.colors).filter(t=>t!==editTag)" :key="t">{{t}}</option></select><button :disabled="!merge" @click="updateTag('merge')">合并</button><button class="red" @click="updateTag('delete')">移除标签</button></div>
   </template>
   <template v-if="pane==='fill'">
    <p>{{obj.title}} · 只替换本次复制的内容</p>
    <label v-for="n in vars(current)" :key="n">{{n}}<input v-model="values[n]" :placeholder="'填写'+n"></label>
    <b>复制预览</b><pre>{{filled}}</pre>
   </template>
   <template v-if="pane==='move'">
    <p>选择 {{targets.length}} 条提示词的目标位置</p>
    <button v-for="f in [{id:'',name:'未分类',level:0},...folderTree]" :key="f.id" :style="{paddingLeft:(f.level*16+10)+'px'}" :class="{on:dest===f.id}" @click="dest=f.id"><Icon name="folder"/>{{f.name}}<Icon class="right" v-if="f.id===dest" name="check"/></button>
   </template>
   <div class="tags" v-if="pane==='labels'"><button v-for="(_,t) in db.colors" :key="t" :style="tagStyle(t)" :class="{badge:picked.includes(t)}" @click="picked=toggle(picked,t)"><Icon v-if="picked.includes(t)" name="check"/>{{t}}</button><span v-if="!Object.keys(db.colors).length">请先在左栏创建标签。</span></div>
   <p v-if="pane==='purge'">彻底删除选中的 {{targets.length}} 条提示词？此操作无法撤销。</p>
   <template v-if="pane==='send'">
    <div class="bar"><b>{{obj.title}}</b><select v-model="versionId" aria-label="生效版本"><option v-for="(_,i) in obj.versions" :key="i" :value="i+1">v{{i+1}}{{i===obj.versions.length-1?' · 最新':''}}</option></select></div>
    <p>每个 Agent 只生效一份，仅更新选中的目标。写入前请核对各自的实际路径和正文。</p>
    <div class="tags"><button v-for="id in available" :key="id" :disabled="!writable(id)" :aria-pressed="picked.includes(id)" @click="picked=toggle(picked,id)"><Icon v-if="picked.includes(id)" name="check"/>{{clients[id]}}{{writable(id)?'':' · 待绑定'}}</button></div>
    <div v-if="!preview"><b>版本正文</b><pre>{{current}}</pre></div>
    <div v-for="t in preview?.targets" :key="t.client"><b>{{clients[t.client]}}</b><small>　{{t.path}}</small>
     <p v-if="t.before===(t.after??preview.after)">正文一致</p>
     <div class="split" v-else><div><small>当前正文</small><pre>{{t.before||'（空）'}}</pre></div><div><small>替换后 · v{{versionId}}</small><pre>{{t.after??preview.after}}</pre></div></div>
    </div>
   </template>
   <template v-if="pane==='pick'"><p v-if="!db.global.length">请先在通用指令中创建指令。</p><button v-for="x in db.global" :key="x.id" @click="distribute(x,x.versions.length,[agent])">{{x.title}} · v{{x.versions.length}}<Icon class="right" name="next"/></button></template>
   <template v-if="pane==='local'"><p>{{file.path}}</p><p>先保存为独立预设，再预览并确认写入。原通用版本保持不变。</p><textarea v-model="word" maxlength="262144" aria-label="当前指令"/></template>
   <template v-if="['enable','disable','rollback'].includes(pane)&&preview"><p>{{preview.path}}</p>
    <b>当前正文</b><pre>{{preview.before||'（空）'}}</pre>
    <b>写入后</b><pre>{{preview.will_remove?'（恢复为无文件）':preview.after||'（空）'}}</pre>
   </template>
   <p class="red" role="alert" v-if="warning">{{warning}}</p>
   <p v-if="notice" role="status">{{notice}}</p>
   </div>
   <footer class="bar">
    <button v-if="pane==='fill'" @click="copy(obj,current)">复制原文</button>
    <button class="right" @click="close">{{mode==='编辑'?'稍后继续':'关闭'}}</button>
    <button v-if="submitLabel" class="primary" @click="save">{{obj?'保存修改':'保存'}}</button>
    <template v-if="mode==='预览'&&!obj?.trash">
     <button v-if="isGlobal&&obj" @click="distribute(obj)">版本与生效</button>
     <button v-if="!isGlobal&&obj&&!db.drafts[draftKey]" class="primary" @click="prepareCopy(obj)">{{vars(form.body).length?'填写并复制':'复制正文'}}</button>
     <button v-else @click="copy(null,form.body)">复制正文</button>
    </template>
    <button class="primary" v-if="mode==='历史版本'&&versionId!==obj.versions.length" @click="restore">恢复为新版本</button>
    <button class="primary" v-if="pane==='fill'" :disabled="vars(current).some(n=>!values[n]?.trim())" @click="copy(obj,filled)">填写并复制</button>
    <button class="primary" v-if="pane==='folder'" @click="saveFolder">保存文件夹</button>
    <button class="primary" v-if="pane==='tags'" @click="updateTag('save')">保存标签</button>
    <button class="primary" v-if="pane==='move'" @click="move(targets,dest)">确认移动</button>
    <button class="primary" v-if="pane==='labels'" :disabled="!picked.length" @click="batchTags">应用标签</button>
    <button class="red" v-if="pane==='purge'" @click="purge">确认彻底删除</button>
    <template v-if="pane==='send'">
     <button v-if="!preview" class="primary" :disabled="!picked.length" @click="previewGlobal">预览分发</button>
     <button v-else class="primary" @click="apply">确认应用到 {{picked.length}} 个 Agent</button>
    </template>
    <button class="primary" v-if="pane==='local'" :disabled="!word.trim()" @click="saveAgent">保存预设并预览</button>
    <button class="primary" v-if="['enable','disable','rollback'].includes(pane)" @click="applyClient">确认{{pane==='rollback'?'恢复':pane==='disable'?'停用':'写入'}}</button>
   </footer>
  </template>
 </dialog>
 </div>
</main>
</template>
<style module src="./panels.module.css"></style>
<style scoped src="./promptWorkbench.css"></style>
