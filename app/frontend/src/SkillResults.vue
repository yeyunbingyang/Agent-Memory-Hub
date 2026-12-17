<script setup>
import { computed, ref, watch } from 'vue'
import Icon from './SkillIcon.vue'
import ActionMenu from './ActionMenu.vue'

const props = defineProps({
  changes:Function, globalChanges:Function, rows: Array, mode: String, apps: Object, busy: Boolean, loading: Boolean,
  writable: Function, readOnly: Function, favorites: Set, description: Function, origin: Function,
  grouped: Boolean, groupName: Function, usage: Function, discovery: Boolean,
  globalMode: Boolean, globalCount: Number,
})
const emit = defineEmits(['favorite', 'details', 'bulk', 'bulk-global', 'usage', 'sort', 'clear', 'drag-start', 'drag-end'])
const selected = defineModel('selected', { required: true })
const cards = computed(() => props.mode === 'cards' || props.discovery)
const matrix = computed(() => props.mode === 'matrix')
const count = computed(() => Object.keys(props.apps).length)
const selectedSet = computed(() => new Set(selected.value))
const checked = computed(() => props.rows.filter(row => selectedSet.value.has(row.name)).length)
const folded = ref(new Set())
const groups = computed(() => {
  const result = new Map()
  for (const row of props.rows) {
    const key = props.grouped ? props.groupName(row) : ''
    if (!result.has(key)) result.set(key, [])
    result.get(key).push(row)
  }
  return result
})
function expandAll(){folded.value.clear()}
defineExpose({expandAll})
watch(()=>props.grouped,expandAll)
function selectResults(event) {
  const names = props.rows.map(row => row.name)
  selected.value = event.target.checked ? [...new Set([...selected.value, ...names])] : selected.value.filter(name => !names.includes(name))
}
function title(row) { return row.display_name || row.name }
const region = ref(null)
function toTop() {
  region.value?.scrollTo({top:0})
  region.value?.scrollIntoView({block:'start'})
}
</script>

<template>
  <div v-if="!rows.length" class="empty">
    <Icon name="search"/><h3>{{ loading ? '正在读取技能…' : '没有符合条件的技能' }}</h3>
    <button v-if="!loading" class="border" @click="emit('clear')">清空筛选</button>
  </div>
  <template v-else>
    <div v-if="cards" ref="region">
      <label v-if="!discovery" class="cluster context">
        <input class="check" type="checkbox" :checked="checked === rows.length" :indeterminate="checked > 0 && checked < rows.length" :disabled="busy" @change="selectResults">
        全选筛选结果 <small>{{ rows.length }} 项</small>
      </label>
      <div class="cards">
        <article v-for="row in rows" :key="discovery ? JSON.stringify([row.repo,row.branch,row.manifest,row.skill_id,row.name]) : row.name"
          class="card" :class="{checked: !discovery && selectedSet.has(row.name)}"
          :draggable="!discovery && !busy" @dragstart="!discovery && emit('drag-start', row, $event)" @dragend="emit('drag-end')">
          <div class="row">
            <Icon :skill="row.name"/>
            <div class="grow"><button class="titlebtn" :title="title(row) + ' · ' + origin(row)" @click="emit('details',row)">
              <b class="cut">{{ title(row) }}</b><span class="source cut">{{ origin(row) }}</span>
            </button></div>
            <button v-if="!discovery" class="icon star" :class="{on:favorites.has(row.name)}" :disabled="busy"
              :aria-pressed="favorites.has(row.name)" :aria-label="'收藏 '+row.name" @click="emit('favorite',row)"><Icon name="star"/></button>
          </div>
          <button class="description" @click="emit('details',row)">
            <span class="cut">{{ description(row).definition }}</span><small class="cut">{{ description(row).usage }}</small>
          </button>
          <div class="between"><slot name="status" :row="row"/>
            <button v-if="!discovery" class="usage muted" :disabled="busy" title="登记一次使用" @click="emit('usage',row)">已使用 {{ usage(row).count }} 次</button>
          </div>
          <div class="between bottom">
            <template v-if="!discovery">
              <input class="check" v-model="selected" type="checkbox" :value="row.name" :disabled="busy" :aria-label="'选择 '+row.name">
              <div v-if="globalMode" class="row distribution"><slot name="global" :row="row"/></div>
              <div v-else class="row distribution"><slot v-for="(_,id) in apps" name="switch" :row="row" :id="id"/></div>
            </template>
            <slot name="actions" :row="row"/>
          </div>
        </article>
      </div>
    </div>
    <div v-else class="scroll" ref="region" role="region" aria-label="技能列表，可横向滚动" tabindex="0">
      <table :class="{matrix}" :style="{minWidth:(matrix ? (count+(globalMode?1:0))*82+402 : Math.max(760,690+(globalMode?110:count*33)))+'px'}" aria-label="已安装 Skills 应用开关">
        <thead><tr>
          <th style="width:42px"><input class="check" type="checkbox" aria-label="全选筛选结果" :disabled="busy"
            :checked="checked===rows.length" :indeterminate="checked>0 && checked<rows.length" @change="selectResults"></th>
          <th :style="{width:matrix?'auto':'29%'}">技能名称 <small>({{ rows.length }})</small></th>
          <template v-if="matrix">
            <th v-if="globalMode" style="width:88px" class="center">
              <ActionMenu v-if="globalCount" label="全部管理 Agent 批量启闭">
                <template #trigger><Icon name="agents"/>全局</template>
                <p class="muted">全部管理 Agent（{{ globalCount }}） · {{ selected.length ? '已选 '+selected.length : '筛选结果 '+rows.length }} 项</p>
                <button v-for="value in [true,false]" :key="String(value)" :disabled="busy||!globalChanges?.(value)" :aria-label="'全局'+(value?' 启用':' 停用')+globalChanges?.(value)+'项'"
                  @click="emit('bulk-global',value)">{{ value?'全局启用':'全局停用' }} {{ globalChanges?.(value) }} 项</button>
              </ActionMenu>
              <template v-else><Icon name="agents"/><span class="tiny">全局</span><a href="/adapters">去绑定</a></template>
            </th>
            <th v-for="(label,id) in apps" :key="id" style="width:82px" class="center">
              <ActionMenu v-if="writable(id)" :label="label+' 批量启闭'">
                <template #trigger><Icon :agent="id"/>{{ id==='dsh'?'DeepSeek':label }}</template>
                <p class="muted">{{ label }} · {{ selected.length ? '已选 '+selected.length : '筛选结果 '+rows.length }} 项</p>
                <button v-for="value in [true,false]" :key="String(value)" :disabled="busy||!changes(id,value)" :aria-label="label+(value?' 启用':' 停用')+changes(id,value)+'项'"
                  @click="emit('bulk',id,value)">{{ value?'启用':'停用' }} {{ changes(id,value) }} 项</button>
              </ActionMenu>
              <template v-else><Icon :agent="id"/><span class="tiny">{{ label }}</span>
                <a :href="'/adapters?client='+id">{{ readOnly(id)?'只读 · 配置':'去绑定' }}</a></template>
            </th>
          </template>
          <template v-else>
            <th>定义与用法</th>
            <th v-if="globalMode" style="width:136px">全局启闭<span class="agent-hint">{{ globalCount ? globalCount+' 个管理 Agent' : '未绑定 Agent' }}</span></th>
            <th v-else :style="{width:(count*33+22)+'px'}">Agent 分发<span v-if="count>=4" class="agent-hint">点击图标启闭</span></th>
            <th style="width:71px" class="center"><button title="按使用次数排序" @click="emit('sort','used')"><Icon name="sort"/>使用</button></th>
          </template>
          <th style="width:58px" class="center">操作</th>
        </tr></thead>
        <tbody v-for="[group,items] in groups" :key="group">
          <tr v-if="group"><td class="tableGroup" :colspan="matrix?count+(globalMode?4:3):6">
            <button :aria-expanded="!folded.has(group)" @click="folded.has(group)?folded.delete(group):folded.add(group)">
              <Icon :name="folded.has(group)?'next':'down'"/>{{ group }} · {{ items.length }}
            </button>
          </td></tr>
          <tr v-for="row in folded.has(group)?[]:items" :key="row.name" :class="{checked:selectedSet.has(row.name)}"
            :draggable="!discovery && !busy" @dragstart="!discovery && emit('drag-start', row, $event)" @dragend="emit('drag-end')">
            <td><input class="check" v-model="selected" type="checkbox" :value="row.name" :disabled="busy" :aria-label="'选择 '+row.name"></td>
            <td><div class="row">
              <Icon :skill="row.name"/>
              <div class="grow"><button class="titlebtn" :title="row.name+' · '+origin(row)" :aria-label="row.name" @click="emit('details',row)">
                <b class="cut">{{ title(row) }}</b><span class="source cut">{{ origin(row) }}</span>
              </button></div>
              <button class="icon star" :class="{on:favorites.has(row.name)}" :aria-pressed="favorites.has(row.name)" :disabled="busy"
                :aria-label="(favorites.has(row.name)?'取消收藏 ':'收藏 ')+row.name" @click="emit('favorite',row)"><Icon name="star"/></button>
            </div></td>
            <template v-if="matrix">
              <td v-if="globalMode" class="center"><slot name="global" :row="row"/></td>
              <td v-for="(_,id) in apps" :key="id" class="center"><slot name="switch" :id="id" :row="row"/></td>
            </template>
            <template v-else>
              <td><button class="description" :aria-label="'查看说明 '+row.name" @click="emit('details',row)">
                <span class="cut">{{ description(row).definition }}</span><small class="cut">{{ description(row).usage }}</small>
              </button></td>
              <td>
                <div v-if="globalMode" class="row distribution"><slot name="global" :row="row"/></div>
                <div v-else class="row distribution"><slot v-for="(_,id) in apps" name="switch" :id="id" :row="row"/></div>
              </td>
              <td class="center"><button class="usage" :disabled="busy" title="登记一次使用" :aria-label="'记录使用 '+row.name" @click="emit('usage',row)">{{ usage(row).count }}</button></td>
            </template>
            <td class="center"><slot name="status" :row="row"/><slot name="actions" :row="row"/></td>
          </tr>
        </tbody>
      </table>
    </div>
  </template>
  <div class="between foot">
    <span>共 {{ rows.length }} 项</span>
    <button v-if="rows.length>10" @click="toTop"><Icon name="up"/>返回列表顶部</button>
  </div>
</template>
