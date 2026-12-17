<script setup>
import { computed, ref, watch } from 'vue'
import Icon from './SkillIcon.vue'

const props = defineProps({
  modelValue: { type: String, default: '' },
  options: { type: Array, default: () => [] },
  placeholder: { type: String, default: '' },
  required: Boolean,
  disabled: Boolean,
  maxlength: [Number, String],
  emptyText: { type: String, default: '暂无已有选项，可直接输入新建' },
})

const emit = defineEmits(['update:modelValue'])

const open = ref(false)
const activeIndex = ref(-1)
const inputEl = ref(null)
const typing = ref(false)

const normalizedOptions = computed(() => {
  const seen = new Set()
  const out = []
  for (const item of props.options || []) {
    const text = String(item ?? '').trim()
    if (!text) continue
    const key = text.toLowerCase()
    if (seen.has(key)) continue
    seen.add(key)
    out.push(text)
  }
  return out
})

const query = computed(() => (props.modelValue || '').trim().toLowerCase())

const filtered = computed(() => {
  if (!typing.value || !query.value) return normalizedOptions.value
  return normalizedOptions.value.filter(opt => opt.toLowerCase().includes(query.value))
})

const hasExact = computed(() => {
  if (!query.value) return true
  return normalizedOptions.value.some(opt => opt.toLowerCase() === query.value)
})

watch(filtered, list => {
  if (activeIndex.value >= list.length) activeIndex.value = list.length - 1
})

function onInput(event) {
  typing.value = true
  open.value = true
  activeIndex.value = -1
  emit('update:modelValue', event.target.value)
}

function onFocus() {
  if (props.disabled) return
  typing.value = false
  open.value = true
  activeIndex.value = -1
}

function onBlur() {
  emit('update:modelValue', (props.modelValue || '').trim())
  open.value = false
  typing.value = false
  activeIndex.value = -1
}

function toggleDropdown() {
  if (props.disabled) return
  if (open.value) {
    open.value = false
  } else {
    typing.value = false
    open.value = true
    activeIndex.value = -1
    inputEl.value?.focus()
  }
}

function pick(value) {
  emit('update:modelValue', value)
  open.value = false
  typing.value = false
  activeIndex.value = -1
}

function clearValue() {
  emit('update:modelValue', '')
  typing.value = false
  open.value = true
  activeIndex.value = -1
  inputEl.value?.focus()
}

function onKeydown(event) {
  if (!open.value && (event.key === 'ArrowDown' || event.key === 'ArrowUp')) {
    open.value = true
    activeIndex.value = 0
    event.preventDefault()
    return
  }
  if (!open.value) return
  if (event.key === 'ArrowDown') {
    event.preventDefault()
    if (filtered.value.length) activeIndex.value = (activeIndex.value + 1) % filtered.value.length
  } else if (event.key === 'ArrowUp') {
    event.preventDefault()
    if (filtered.value.length) activeIndex.value = (activeIndex.value - 1 + filtered.value.length) % filtered.value.length
  } else if (event.key === 'Enter' && activeIndex.value >= 0 && filtered.value[activeIndex.value]) {
    event.preventDefault()
    pick(filtered.value[activeIndex.value])
  } else if (event.key === 'Escape') {
    open.value = false
    activeIndex.value = -1
  }
}
</script>

<template>
  <div class="comboWrap" :class="{ open, disabled }">
    <div class="comboControl">
      <input
        ref="inputEl"
        type="text"
        class="comboField"
        :value="modelValue"
        :placeholder="placeholder || (normalizedOptions.length ? '选择已有项，或直接输入新值…' : '输入内容…')"
        :required="required"
        :disabled="disabled"
        :maxlength="maxlength"
        autocomplete="off"
        role="combobox"
        aria-autocomplete="list"
        :aria-expanded="open"
        @input="onInput"
        @focus="onFocus"
        @blur="onBlur"
        @keydown="onKeydown"
      />
      <button
        v-if="modelValue && !disabled"
        type="button"
        class="comboBtn"
        tabindex="-1"
        aria-label="清空"
        @mousedown.prevent="clearValue"
      >
        <Icon name="x" />
      </button>
      <button
        type="button"
        class="comboBtn comboChevron"
        tabindex="-1"
        :disabled="disabled"
        aria-label="展开或收起候选列表"
        @mousedown.prevent="toggleDropdown"
      >
        <Icon :name="open ? 'up' : 'down'" />
      </button>
    </div>
    <div v-if="open" class="comboMenu" role="listbox">
      <button
        v-for="(item, idx) in filtered"
        :key="item"
        type="button"
        role="option"
        class="comboOption"
        :class="{ active: idx === activeIndex, selected: item.toLowerCase() === query }"
        :aria-selected="item.toLowerCase() === query"
        @mousedown.prevent="pick(item)"
      >
        <span class="comboLabel">{{ item }}</span>
        <span v-if="item.toLowerCase() === query" class="comboBadge">当前</span>
      </button>
      <button
        v-if="query && !hasExact"
        type="button"
        class="comboOption comboNew"
        @mousedown.prevent="pick(modelValue.trim())"
      >
        <Icon name="plus" />
        <span class="comboLabel">使用新值「{{ modelValue.trim() }}」</span>
      </button>
      <div v-if="!filtered.length && !query" class="comboEmpty">{{ emptyText }}</div>
    </div>
  </div>
</template>

<style scoped>
.comboWrap {
  position: relative;
  width: 100%;
  font-weight: 400;
}
.comboControl {
  display: flex;
  align-items: center;
  border: 1px solid var(--line);
  border-radius: 9px;
  background: var(--tone-paper, #fff);
  transition: border-color 0.15s ease, box-shadow 0.15s ease;
}
.comboWrap.open .comboControl,
.comboControl:focus-within {
  border-color: var(--purple);
  box-shadow: 0 0 0 3px var(--lav);
}
.comboWrap.disabled .comboControl {
  opacity: 0.6;
  background: var(--soft);
}
.comboField {
  flex: 1;
  min-width: 0;
  border: 0 !important;
  outline: none !important;
  box-shadow: none !important;
  background: transparent !important;
  padding: 8px 6px 8px 11px !important;
  font: inherit;
  font-size: 13px;
  color: var(--ink);
}
.comboBtn {
  flex: none;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 28px;
  height: 28px;
  min-height: 28px !important;
  padding: 0 !important;
  margin-right: 3px;
  border: 0 !important;
  border-radius: 6px !important;
  background: transparent !important;
  color: var(--muted);
  cursor: pointer;
}
.comboBtn:hover:not(:disabled) {
  background: var(--soft) !important;
  color: var(--purple);
}
.comboBtn :deep(svg) {
  width: 14px;
  height: 14px;
}
.comboMenu {
  position: absolute;
  top: calc(100% + 4px);
  left: 0;
  right: 0;
  z-index: 60;
  max-height: 220px;
  overflow-y: auto;
  scrollbar-width: thin;
  background: var(--tone-paper, #fff);
  border: 1px solid var(--line);
  border-radius: 10px;
  box-shadow: 0 10px 28px rgba(16, 41, 69, 0.14);
  padding: 4px;
  display: flex;
  flex-direction: column;
  gap: 2px;
}
.comboOption {
  display: flex !important;
  align-items: center;
  justify-content: space-between !important;
  gap: 8px;
  width: 100%;
  min-height: 32px !important;
  padding: 6px 10px !important;
  border: 0 !important;
  border-radius: 7px !important;
  background: transparent !important;
  color: var(--ink);
  font-size: 13px;
  text-align: left;
  cursor: pointer;
}
.comboOption:hover,
.comboOption.active {
  background: var(--soft) !important;
  color: var(--purple);
}
.comboOption.selected {
  background: var(--lav) !important;
  color: var(--purple);
  font-weight: 600;
}
.comboLabel {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.comboBadge {
  font-size: 11px;
  padding: 1px 6px;
  border-radius: 999px;
  background: var(--tone-paper, #fff);
  color: var(--purple);
  flex: none;
}
.comboNew {
  color: var(--purple) !important;
  border-top: 1px solid var(--line) !important;
  border-radius: 0 0 7px 7px !important;
  margin-top: 2px;
  padding-top: 8px !important;
  justify-content: flex-start !important;
}
.comboNew :deep(svg) {
  width: 14px;
  height: 14px;
  flex: none;
}
.comboEmpty {
  padding: 10px 12px;
  font-size: 12px;
  color: var(--muted);
  text-align: center;
}
</style>
