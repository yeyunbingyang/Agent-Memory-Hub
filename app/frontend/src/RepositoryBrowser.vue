<script setup>
import { computed, ref, useId, nextTick, onUnmounted, watch } from 'vue'
import { repositoryResults } from './skillRepositories'
import Icon from './SkillIcon.vue'

const props = defineProps({
  groups: Array, pinned: Array, recent: Array, active: String, busy: Boolean, overview: Boolean,
  stars: { type: Object, default: () => ({}) }, starsLoading: Boolean,
})
const emit = defineEmits(['select', 'pin', 'overview', 'manage', 'update', 'remove', 'discover', 'remote', 'refresh-stars', 'fetch-more'])
const trigger = ref(null)
const surface = ref(null)
const input = ref(null)
const results = ref(null)
const id = useId()
const pickerQuery = ref('')
const overviewQuery = ref('')
const tab = ref('all')
const priority = ref(false)
const warning = ref('')
const tabs = { all:'全部', pinned:'置顶', recent:'最近访问', updates:'可更新' }
const query = computed({
  get: () => props.overview ? overviewQuery.value : pickerQuery.value,
  set: value => { if (props.overview) overviewQuery.value = value; else pickerQuery.value = value },
})
const matches = computed(() => repositoryResults(props.groups, query.value, props.overview ? 'all' : tab.value,
  props.pinned, props.recent, props.overview && priority.value))
const pendingCount = computed(() => props.groups.filter(group => group.pending.length).length)
watch([tab, query, priority], () => {
  warning.value = ''
  if (results.value) results.value.scrollTop = 0
})
function pin(repo) {
  if (props.pinned.length >= 3 && !props.pinned.includes(repo)) {
    warning.value = '最多置顶 3 个仓库，请先取消一个星标。'
    return
  }
  warning.value = ''
  emit('pin', repo)
}
function formatStars(count) {
  if (typeof count !== 'number') return '—'
  if (count >= 10000) return `${(count / 1000).toFixed(1).replace(/\.0$/, '')}k`
  if (count >= 1000) return `${(count / 1000).toFixed(1)}k`
  return String(count)
}
function formatDelta(delta) {
  if (delta > 0) return `+${delta}`
  if (delta < 0) return `${delta}`
  return '±0'
}
function starTitle(info) {
  if (!info || typeof info.stars !== 'number') return '暂未获取 GitHub 星数'
  const parts = [`当前 ${info.stars.toLocaleString()} ★`]
  if (typeof info.previous_stars === 'number') {
    parts.push(`上次 ${info.previous_stars.toLocaleString()} (${formatDelta(info.delta ?? (info.stars - info.previous_stars))})`)
  } else {
    parts.push('首次记录')
  }
  if (info.updated_at) {
    try { parts.push(`更新于 ${new Date(info.updated_at).toLocaleString()}`) } catch {}
  }
  return parts.join(' · ')
}
function repoDescription(item) {
  const info = props.stars?.[item.repo]
  return info?.summary_zh || info?.description || item.summary || '—'
}
function repoDescriptionTitle(item) {
  const desc = repoDescription(item)
  return item.summary && desc !== item.summary ? `${desc}\n已关联：${item.summary}` : desc
}
function select(repo) {
  if (!props.overview) surface.value.hidePopover()
  emit('select', repo)
}
function place() {
  if (!trigger.value || !surface.value?.matches(':popover-open')) return
  const box = trigger.value.getBoundingClientRect()
  const el = surface.value
  const compact = innerWidth < 740 || innerHeight < 610
  const top = compact ? 14 : Math.min(box.bottom + 7, innerHeight - 370)
  el.style.top = top + 'px'
  el.style.left = Math.max(10, Math.min(box.left, innerWidth - el.offsetWidth - 10)) + 'px'
  el.style.maxHeight = Math.min(565, innerHeight - top - 14) + 'px'
}
function closeOnScroll() {
  if (surface.value?.matches(':popover-open')) surface.value.hidePopover()
}
function stopFollowing() {
  window.removeEventListener('resize', place)
  window.removeEventListener('scroll', closeOnScroll)
}
function toggle(event) {
  stopFollowing()
  if (event.newState !== 'open' || props.overview) return
  warning.value = pickerQuery.value = ''
  tab.value = 'all'
  window.addEventListener('resize', place)
  window.addEventListener('scroll', closeOnScroll)
  nextTick(() => {
    place()
    if (surface.value?.matches(':popover-open')) input.value?.focus({preventScroll:true})
  })
}
onUnmounted(stopFollowing)
watch(() => props.overview, () => {
  warning.value = ''
  stopFollowing()
})
defineExpose({ focus: () => input.value?.focus() })
</script>

<template>
  <button v-if="!overview" ref="trigger" class="border repoTrigger" :class="{chosen:active}" :popovertarget="id"
    :title="active || '按来源仓库筛选'" aria-label="选择来源仓库">
    <Icon name="repo"/><span class="cut">{{ active || '全部仓库 · '+groups.length }}</span><Icon name="down"/>
  </button>
  <div :key="overview ? 'index':'picker'" :id="id" ref="surface" :popover="overview ? null : 'auto'"
    :class="['repoSurface',overview?'overview':'picker']" :role="overview?'region':'dialog'" aria-label="来源仓库" @toggle="toggle">
    <div class="repoBar">
      <h2>{{ overview ? '来源仓库' : '选择仓库' }} <small v-if="overview">{{ groups.length }}</small></h2>
      <template v-if="overview">
        <button class="outline" @click="emit('remote')">查看全部来源技能</button>
        <button class="outline" :disabled="busy" @click="emit('manage')"><Icon name="settings"/>管理来源</button>
      </template>
      <template v-else>
        <small>置顶 {{ pinned.length }} / 3</small>
        <button class="mini" aria-label="关闭仓库选择" @click="surface.hidePopover()"><Icon name="x"/></button>
      </template>
    </div>
    <div class="repoControls">
      <label class="repoSearch">
        <Icon name="search"/>
        <input ref="input" type="search" v-model="query" aria-label="搜索来源仓库" placeholder="搜索仓库、所有者、项目或技能名…"
          @keydown.enter="!$event.isComposing && matches.length===1 && select(matches[0].repo)">
      </label>
      <template v-if="overview">
        <button class="outline" :aria-pressed="priority" @click="priority=!priority">
          <Icon name="sort"/>有更新优先 <span v-if="pendingCount">{{ pendingCount }}</span>
        </button>
        <button :disabled="starsLoading || !groups.length" class="outline" @click="emit('refresh-stars')">
          <Icon name="star"/>{{ starsLoading ? '获取星数…' : '刷新星数' }}
        </button>
        <button :disabled="busy || !groups.length" class="outline" @click="emit('update','')"><Icon name="refresh"/>更新全部仓库</button>
      </template>
    </div>
    <div v-if="!overview" class="repoTabs">
      <button v-for="(label,key) in tabs" :key="key" :aria-pressed="key===tab" @click="tab=key">
        {{ label }}{{ key==='all'?' '+groups.length:'' }}
      </button>
    </div>
    <div v-if="warning" class="repoWarning" role="status">{{warning}}</div>
    <div v-if="!overview && active" class="resetRepo">
      <button @click="select('')"><Icon name="x"/>取消仓库筛选</button>
    </div>
    <div ref="results" class="repoList">
      <div v-if="overview" class="repoRow repoCols">
        <span>所有者 / 仓库</span><span class="summary">说明</span><span class="starsCol">星数</span><span class="total">技能</span>
        <span>更新</span><span>置顶</span><span class="actions">操作</span>
      </div>
      <div v-for="item in matches" :key="item.repo" class="repoRow" :class="{current:item.repo===active}">
        <button class="identity" :title="item.repo" :aria-label="'查看仓库 '+item.repo" @click="select(item.repo)">
          <span class="mark"><Icon name="repo"/></span>
          <span class="text">
            <strong>{{ overview?item.owner:item.repo }}</strong>
            <small>{{ overview?item.name:item.rows.length+' 项技能 · '+item.summary }}</small>
          </span>
        </button>
        <template v-if="overview">
          <small class="summary" :title="repoDescriptionTitle(item)">{{ repoDescription(item) }}</small>
          <span class="stars" :title="starTitle(stars?.[item.repo])">
            <template v-if="stars?.[item.repo]?.stars != null">
              <span class="starCount">★ {{ formatStars(stars[item.repo].stars) }}</span>
              <span v-if="stars[item.repo].delta != null" class="starDelta"
                :class="{up:stars[item.repo].delta>0,down:stars[item.repo].delta<0,flat:stars[item.repo].delta===0}">
                {{ formatDelta(stars[item.repo].delta) }}
              </span>
            </template>
            <small v-else>{{ starsLoading ? '…' : '—' }}</small>
          </span>
          <span class="total">{{ item.rows.length }}</span>
        </template>
        <span class="status">
          <span v-if="item.pending.length" class="pending">{{ item.pending.length }} 可更新</span>
          <small v-else-if="overview" title="暂无待更新记录">—</small>
        </span>
        <button class="mini pin" :aria-pressed="pinned.includes(item.repo)" :title="pinned.includes(item.repo)?'取消置顶':'置顶仓库'"
          :aria-label="(pinned.includes(item.repo)?'取消置顶 ':'置顶 ')+item.repo" @click="pin(item.repo)"><Icon name="star"/></button>
        <div v-if="overview" class="actions">
          <button class="moreSkills" :disabled="busy" title="从该仓库快速获取其他未安装技能" @click="emit('fetch-more',item.repo)">其他技能</button>
          <a :href="'https://github.com/'+item.repo" target="_blank" rel="noopener noreferrer" :aria-label="'打开远程仓库 '+item.repo">远程<Icon name="external"/></a>
          <button :disabled="busy" @click="emit('update',item.repo)">更新</button>
          <button class="remove" :disabled="busy" @click="emit('remove',item)">移除</button>
        </div>
      </div>
      <div v-if="!matches.length" class="repoEmpty">
        {{ query?'未找到匹配的仓库':!groups.length?'尚无已关联的仓库':tab==='pinned'?'点击仓库旁的星标即可置顶':tab==='recent'?'尚未访问仓库':'当前没有待更新的仓库' }}
        <button v-if="query || tab!=='all' && !overview" @click="query='';tab='all'">查看全部</button>
      </div>
    </div>
    <div class="repoFoot">
      <small v-if="overview">共 {{ matches.length }} 个仓库 · 仅统计技能库中已关联的技能</small>
      <button v-else @click="surface.hidePopover();emit('overview')"><Icon name="stack"/>仓库总览</button>
      <button :disabled="busy" @click="!overview && surface.hidePopover();emit('discover')">发现技能 <Icon name="next"/></button>
    </div>
  </div>
</template>

<style scoped>
.repoSurface{font:14px/1.5 "Segoe UI","Microsoft YaHei UI",sans-serif;color:var(--ink);background:var(--tone-paper);min-width:0}
.repoSurface.picker{position:fixed;inset:auto;margin:0;width:min(455px,calc(100vw - 20px));border:1px solid var(--line);padding:0;border-radius:17px;box-shadow:0 16px 52px #10294526;overflow:auto}
.picker:popover-open{display:flex;flex-direction:column}
.overview{width:100%;container-type:inline-size}
.repoSurface :is(button,a){font:inherit;font-size:13px;cursor:pointer;display:inline-flex;align-items:center;justify-content:center;gap:6px;min-height:33px;padding:4px 9px;background:transparent;border:1px solid transparent;border-radius:9px;color:inherit;text-decoration:none;white-space:nowrap}
.repoSurface :is(button,a):hover{background:var(--soft);color:var(--purple)}
.repoSurface button[disabled]{cursor:default;opacity:.5}
.repoSurface :is(button,a):focus-visible{outline:2px solid var(--purple);outline-offset:-2px}
.repoSurface :deep(svg){width:16px;height:16px;flex:none}
.repoSurface small{font-size:12px;color:var(--muted)}
.repoSurface .mini{padding:0;width:32px;min-height:32px;flex:none}
.repoSurface .outline{border-color:var(--line)}
.repoSurface .outline[aria-pressed=true],.repoTabs button[aria-pressed=true],.repoRow.current,.toolbar button.repoTrigger.chosen{color:var(--purple);background:var(--lav);font-weight:600}
.repoTrigger{max-width:min(225px,100%)}
.repoSurface .pin[aria-pressed=true]{color:var(--tone-amber)}
.pin[aria-pressed=true] :deep(svg){fill:#ffce68}
.repoBar,.repoControls,.repoTabs,.repoFoot,.repoSearch,.actions{display:flex;align-items:center;gap:8px}
.repoBar,.repoControls,.repoFoot{padding:15px 18px;flex-wrap:wrap}
.repoBar{padding-bottom:0}
.repoBar h2{font-size:18px;font-weight:650;margin:0 auto 0 0}
.repoSearch{border:1px solid var(--line);min-height:38px;border-radius:10px;flex:1;min-width:min(220px,100%);padding:0 10px;color:var(--muted)}
.repoSearch:focus-within{border-color:var(--purple);box-shadow:0 0 0 3px var(--lav)}
.repoSearch input{font:inherit;font-size:13px;background:none;border:0;color:var(--ink);flex:1;min-width:0;outline:none}
.repoSearch input:focus-visible{outline:none!important}
.repoSearch input::placeholder{color:var(--muted)}
.repoTabs{gap:3px;padding:0 13px 10px;flex-wrap:wrap}
.repoTabs button{min-height:30px;padding-block:2px}
.repoWarning{padding:5px 18px;background:var(--tone-cream);color:var(--tone-amber);font-size:13px}
.resetRepo{padding:0 12px 5px;color:var(--purple)}
.repoList{max-height:64vh;overflow:auto;scrollbar-width:thin}
.picker .repoList{min-height:90px;padding:0 9px}
.repoRow{display:grid;align-items:center;gap:10px;grid-template-columns:minmax(0,1fr) auto 32px;padding:3px 6px}
.picker .repoRow{border-radius:10px}
.overview .repoRow{grid-template-columns:minmax(0,1.25fr) minmax(0,1.45fr) 114px 46px 76px 36px 242px;padding:8px 18px;border-top:1px solid var(--line)}
.overview .repoCols{background:var(--soft);color:var(--muted);font-size:12px;font-weight:600;position:sticky;top:0;z-index:1;padding-block:11px}
.repoRow:not(.current,.repoCols):hover{background:var(--soft)}
.repoRow .identity{min-width:0;text-align:left;justify-content:flex-start;gap:11px;padding:6px 3px}
.mark{width:34px;height:34px;border-radius:10px;color:var(--purple);background:var(--lav);flex:none;display:grid;place-items:center}
.text{min-width:0}
.text strong,.text small{display:block;white-space:nowrap;text-overflow:ellipsis;overflow:hidden}
.summary{display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;line-height:1.45}
.text strong{font-size:14px;font-weight:600}
.overview .text strong,.overview .text small{white-space:normal;overflow-wrap:anywhere}
.overview .repoRow>:nth-child(n+3){text-align:center;justify-self:center}
.stars{display:inline-flex;flex-direction:column;align-items:center;gap:2px;font-variant-numeric:tabular-nums;line-height:1.25}
.starCount{font-size:13px;font-weight:600;color:var(--ink)}
.starDelta{font-size:11px;font-weight:600;padding:1px 6px;border-radius:999px;background:var(--soft);color:var(--muted)}
.starDelta.up{background:#e7f7ee;color:#157f4b}
.starDelta.down{background:#fdecec;color:#c23b3b}
.starDelta.flat{background:var(--soft);color:var(--muted)}
.total{font-variant-numeric:tabular-nums}
.pending{display:inline-block;background:var(--tone-cream);color:var(--tone-amber);padding:3px 6px;border-radius:7px;font-size:12px}
.actions{gap:1px}
.actions .moreSkills{color:var(--purple);font-weight:500}
.actions .remove{color:var(--red)}
.actions a,.repoFoot button,.repoEmpty button{color:var(--purple)}
.repoFoot{border-top:1px solid var(--line);justify-content:space-between;padding:10px 13px}
.repoEmpty{padding:28px 10px;text-align:center;font-size:13px;color:var(--muted)}
@container (max-width:960px){
  .overview .repoRow{grid-template-columns:minmax(0,1fr) 110px 46px 76px 36px 242px}
  .summary{display:none}
}
@container (max-width:700px){
  .overview .repoRow{grid-template-columns:minmax(0,1fr) 92px 32px 70px 32px;gap:5px;padding-inline:10px}
  .overview .mark,.repoCols .actions{display:none}
  .overview .repoRow .actions{grid-column:1/-1;justify-self:end}
  .repoBar,.repoControls{padding-inline:11px}
  .repoSearch{flex-basis:100%}
}
@media(max-width:520px){
  .repoTabs button{padding-inline:6px;font-size:12px}
  .picker .mark{display:none}
  .picker .repoRow{gap:4px}
  .repoBar h2{font-size:16px}
}
</style>
