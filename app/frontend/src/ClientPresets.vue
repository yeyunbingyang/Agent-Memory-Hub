<script setup>
import { computed, ref, toRef } from 'vue'
import MarkdownIt from 'markdown-it'
import { clients, request, submit } from './api'
import { newId } from './prototypeRuntime'
import { agentApps } from './agentSelection'
import { confirmAction, copyText } from './interaction'
import PanelDrawer from './PanelDrawer.vue'

const props=defineProps({client:String,state:Object,hub:Boolean})
const emit=defineEmits(['changed','keep','preview'])
const client=toRef(props,'client')
const state=toRef(props,'state')
const api='/asset-sync/prompts'
const busy=ref(false),error=ref(''),notice=ref(''),query=ref(''),target=ref(null)
const editor=ref(null),original=ref(null),reading=ref(false),copying=ref(null),exchange=ref(null)
const markdown=new MarkdownIt({html:false}).disable(['image','link','autolink'])
const dirty=computed(()=>editor.value&&['name','content','description'].some(k=>editor.value[k]!==original.value[k]))
const editingFile=computed(()=>editor.value?.kind==='file')
const active=computed(()=>state.value?.prompt_applied[client.value])
const rows=computed(()=>Object.entries(state.value?.prompts||{}).filter(([,x])=>
 (!x.client||x.client===client.value)&&[x.name,x.description,x.content].some(v=>v?.toLowerCase().includes(query.value.trim().toLowerCase()))))

async function perform(task){
 if(busy.value)return
 busy.value=true
 error.value=notice.value=''
 try{await task()}catch(e){error.value=e.message}finally{busy.value=false}
}
function edit(id=null,entry={},kind='preset'){
 reading.value=false
 error.value=''
 editor.value={kind,id:id||newId(),name:entry.name||'',description:entry.description||'',content:entry.content||'',
   client:id?entry.client:client.value,revision:entry.revision}
 original.value={...editor.value}
}
function hubFile(extra=''){
 return perform(async()=>{
  target.value=await request('/core-prompts')
  const {content,revision}=target.value
  edit('instructions',{name:'AGENTS.md',content,revision},'file')
  if(extra)editor.value.content+= (content?'\n\n':'')+extra
 })
}
function fromHub(){
 return perform(async()=>{
  const x=await request('/core-prompts')
  edit(null,{name:'项目指令副本',content:x.content},'template')
 })
}
function copyTo(entry){error.value='';copying.value={entry,apps:[]}}
defineExpose({copyTo})
async function closeEditor() {
  if (busy.value || (dirty.value && !await confirmAction('放弃未保存的提示词修改？'))) return
  editor.value = null
  original.value = null
  error.value = ''
}

function importCurrent() {
  return perform(async () => {
    const value = await request(`${api}/import/${client.value}`)
    edit(null, { name: '原始提示词', content: value.content })
  })
}


function saveEntry(){
 return perform(async()=>{
   const {id,name,description,content,client:owner,revision}=editor.value
   if(editingFile.value){
     await submit('/core-prompts/instructions','PUT',{revision,content})
     notice.value='已更新本项目的 AGENTS.md。'
   }else if(editor.value.kind==='template'){
     await submit('/core-prompts/templates/'+id,'PUT',{name,description,content})
     notice.value='已另存为通用指令。'
     emit('changed')
   }else{
     const sync=Object.values(state.value.prompt_applied).includes(id)
     await submit(api+'/'+id,'PUT',{name,description,content,client:owner,sync_active:sync})
     emit('changed')
     notice.value=sync?'已保存并同步启用中的预设。':'已保存预设。'
   }
   editor.value=null
 })
}
async function remove(id,entry){
 if(!await confirmAction('删除预设「'+entry.name+'」？'))return
 return perform(async()=>{await submit(api+'/'+id,'DELETE');emit('changed')})
}
function copyToApps() {
  return perform(async () => {
    const { entry, apps } = copying.value
    for (const app of apps) {
      const { name, description, content } = entry
      await submit(`${api}/${newId()}`, 'PUT', { name, description: description || '', content, client: app })
    }
    copying.value = null
    emit('changed')
    notice.value = '已复制为独立预设。'
  })
}

function base64(text) {
  const bytes = new TextEncoder().encode(text)
  let binary = ''
  for (const byte of bytes) binary += String.fromCharCode(byte)
  return btoa(binary)
}

function share(entry) {
  return perform(async () => {
    const args = new URLSearchParams({ resource: 'prompt', app: entry.client || client.value,
      name: entry.name, content: base64(entry.content) })
    if (entry.description) args.set('description', entry.description)
    notice.value = await copyText(`ccswitch://v1/import?${args}`, '已复制分享链接。')
  })
}

function copyContent(entry,event) {
  const el=event?.currentTarget
  return perform(async () => {
    const ok=await copyText(entry.content,'已复制')
    if(ok && el?.isConnected){el.classList.add('hub-copied');el.setAttribute('aria-label','已复制');setTimeout(()=>{el.classList.remove('hub-copied');el.removeAttribute('aria-label')},1500)}
    else notice.value=ok
  })
}

function importExchange() {
  return perform(async () => {
    const text = exchange.value.text.trim()
    if (text.startsWith('ccswitch:')) {
      const url = new URL(text)
      if (url.hostname !== 'v1' || url.pathname !== '/import' || url.searchParams.get('resource') !== 'prompt') {
        throw new Error('这不是 CC Switch 提示词分享链接。')
      }
      const content = url.searchParams.get('content') || ''
      const raw = atob(content.replaceAll('-', '+').replaceAll('_', '/'))
      edit(null, { name: url.searchParams.get('name'), description: url.searchParams.get('description'),
        content: new TextDecoder('utf-8', { fatal: true }).decode(Uint8Array.from(raw, char => char.charCodeAt(0))) })
      exchange.value = null
      return
    }
    let data
    try { data = JSON.parse(text) } catch { throw new Error('请输入提示词库 JSON 或分享链接。') }
    if (data?.version !== 1 || !Array.isArray(data.prompts) || data.prompts.length > 200 || data.prompts.some(item =>
      !item || typeof item.name !== 'string' || !item.name.trim() || item.name.length > 120 ||
      typeof item.content !== 'string' || !item.content || item.content.length > 262144 ||
      (item.description != null && (typeof item.description !== 'string' || item.description.length > 1200)) ||
      (item.client != null && !Object.hasOwn(clients, item.client)))) throw new Error('提示词库格式或条目数量有误。')
    for (const item of data.prompts) {
      await submit(`${api}/${newId()}`, 'PUT', {
        name: item.name, description: item.description || '', content: item.content, client: item.client || client.value,
      })
    }
    exchange.value = null
    emit('changed')
    notice.value = `已导入 ${data.prompts.length} 条提示词。`
  })
}


</script>

<template>
  <section class="presets" :aria-label="hub?'Hub 项目指令':'客户端独立预设'">
    <div v-if="hub" :class="$style.toolGroup">
      <strong>Agent Hub 项目指令</strong>
      <button :disabled="busy" @click="hubFile()">编辑 AGENTS.md</button>
      <button :disabled="busy" @click="fromHub">另存为通用指令</button>
      <slot :append="hubFile"/>
    </div>
    <template v-else-if="client&&state">
      <div :class="$style.toolGroup">
        <strong>独立预设</strong>
        <input type="search" v-model="query" placeholder="搜索预设…" aria-label="搜索预设">
        <button @click="edit()">＋ 添加预设</button>
        <button :disabled="!state.bindings[client]" @click="importCurrent">导入当前文件</button>
        <button @click="exchange={text:''}">导入 JSON 或分享链接</button>
        <button @click="exchange={exporting:true,text:JSON.stringify({version:1,prompts:Object.values(state.prompts)},null,2)}">导出预设库</button>
      </div>
      <div class="preset" v-for="[id,entry] in rows" :key="id">
        <div><strong>{{entry.name}}</strong> <small v-if="id===active">已启用</small>
          <p>{{entry.description||entry.content.split('\n')[0]}}</p>
        </div>
        <div :class="$style.toolGroup">
          <button :disabled="!state.bindings[client]||state.scan_only?.includes(client)" @click="emit('preview',id===active?null:id)">{{id===active?'停用':'启用'}}</button>
          <button :disabled="!!state.global_prompts?.[client]&&id===active" @click="edit(id,entry)">编辑</button>
          <button @click="emit('keep',entry.name,entry.content,false)">存到我的提示词</button>
          <button @click="emit('keep',entry.name,entry.content,true)">另存为通用指令</button>
          <button @click="copyTo(entry)">复制到其他应用</button>
          <button @click="copyContent(entry,$event)">复制正文</button>
          <button @click="share(entry)">复制分享链接</button>
          <button :disabled="Object.values(state.prompt_applied).includes(id)" @click="remove(id,entry)">删除</button>
        </div>
      </div>
      <p v-if="!rows.length">{{query?'没有匹配的预设。':'尚无独立预设，可添加或导入当前文件。'}}</p>
    </template>
    <p v-if="error" role="alert" :class="$style.error">{{error}}</p>
    <p v-if="notice" role="status">{{notice}}</p>
    <PanelDrawer v-if="editor" :class="$style.promptDrawer" :title="editingFile?'项目指令 · AGENTS.md':editor.kind==='template'?'另存为通用指令':'编辑独立预设'" @close="closeEditor">
      <form :class="[$style.form, $style.promptForm]" @submit.prevent="saveEntry">
        <div :class="$style.promptFields">
          <code v-if="editingFile" :class="$style.path">{{ target.path }}</code>
          <div v-else :class="$style.promptMeta">
            <label>名称<input v-model.trim="editor.name" :readonly="busy || reading" maxlength="120" placeholder="输入提示词名称" required></label>
            <label>说明（选填）<textarea v-model="editor.description" :readonly="busy || reading" rows="1" maxlength="1200" placeholder="简述适用场景"></textarea></label>
          </div>
          <div :class="$style.selectLine">
            <strong>提示词正文</strong>
            <div :class="$style.tabs" role="group" aria-label="正文视图">
              <button type="button" :aria-pressed="!reading" @click="reading = false">编辑</button>
              <button type="button" :aria-pressed="reading" :disabled="!editor.content.trim()" @click="reading = true">预览</button>
            </div>
          </div>
          <textarea v-show="!reading" v-model="editor.content" :class="$style.promptSource" aria-label="提示词正文（Markdown）"
            :readonly="busy" placeholder="输入 Markdown 正文…" spellcheck="false" maxlength="262144" required></textarea>
          <article v-if="reading" :class="$style.promptPreview" aria-label="Markdown 预览" tabindex="0" v-html="markdown.render(editor.content)"></article>
        </div>
        <p v-if="error" :class="[$style.status, $style.error]" role="alert">{{ error }}</p>
        <footer>
          <span>{{ editor.content.length.toLocaleString() }} 字符{{ editor.content.length > 262144 ? ' · 超出 262144 字符上限' : '' }}{{ dirty ? ' · 未保存' : '' }}</span>
          <button type="button" :disabled="busy" @click="closeEditor">取消</button>
          <button type="submit" :disabled="busy || !editor.name || !editor.content.trim() || editor.content.length > 262144" :class="$style.primary">{{ editingFile ? '保存到 AGENTS.md' : Object.values(state?.prompt_applied||{}).includes(editor.id) ? '保存并同步' : '保存' }}</button>
        </footer>
      </form>
    </PanelDrawer>
    <PanelDrawer v-if="copying" title="复制到其他应用" @close="copying = null">
      <form :class="$style.form" @submit.prevent="copyToApps">
        <p v-if="error" :class="[$style.status, $style.error]" role="alert">{{ error }}</p>
        <template v-for="(label, id) in agentApps" :key="id">
          <label v-if="id !== client" :class="$style.check"><input v-model="copying.apps" type="checkbox" :value="id">{{ label }}</label>
        </template>
        <footer><button type="button" @click="copying = null">取消</button><button type="submit" :disabled="busy || !copying.apps.length" :class="$style.primary">复制预设</button></footer>
      </form>
    </PanelDrawer>
    <PanelDrawer v-if="exchange" :title="exchange.exporting ? '导出提示词库' : '导入提示词'" @close="exchange = null">
      <form :class="$style.form" @submit.prevent="exchange.exporting ? perform(async () => { notice = await copyText(exchange.text, '已复制提示词库。'); exchange = null }) : importExchange()">
        <p v-if="error" :class="[$style.status, $style.error]" role="alert">{{ error }}</p>
        <label>{{ exchange.exporting ? '提示词库 JSON' : 'JSON 或分享链接' }}<textarea v-model="exchange.text" :readonly="exchange.exporting" rows="12" required></textarea></label>
        <footer><button type="button" @click="exchange = null">取消</button><button type="submit" :disabled="busy" :class="$style.primary">{{ exchange.exporting ? '复制 JSON' : '导入' }}</button></footer>
      </form>
    </PanelDrawer>

  </section>
</template>
<style module src="./panels.module.css"></style>
<style scoped>
.presets{margin-top:18px;font-size:13px;min-width:0}
.preset{display:flex;gap:14px;align-items:center;justify-content:space-between;padding:15px 0;border-top:1px solid var(--line);margin-top:12px;flex-wrap:wrap}
.preset>div:first-child{flex:1;min-width:min(260px,100%);overflow-wrap:anywhere}
.preset p{margin:6px 0;color:var(--muted);display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
</style>
