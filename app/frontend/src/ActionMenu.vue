<script setup>
import { ref, useId } from 'vue'

defineProps({ label: { type: String, required: true }, text: { type: String, default: '⋯' }, primary: Boolean })
const menu = ref(null)
const trigger = ref(null)
const id = useId()
function closeAfterAction(event) {
  if (event.target.closest('button:not(:disabled), a')) menu.value.hidePopover()
}
function position(event) {
  if (event.newState !== 'open') return
  const bounds = trigger.value.getBoundingClientRect()
  requestAnimationFrame(() => {
    if (!menu.value?.matches(':popover-open')) return
    const { width, height } = menu.value.getBoundingClientRect()
    menu.value.style.left = `${Math.max(8, Math.min(bounds.right - width, innerWidth - width - 8))}px`
    menu.value.style.top = `${Math.max(8, Math.min(bounds.bottom + 4, innerHeight - height - 8))}px`
  })
}
</script>

<template>
  <button ref="trigger" type="button" :class="[$style.menuButton, primary && $style.primary]"
    :aria-label="label" :title="label" :popovertarget="id"><slot name="trigger">{{ text }}</slot></button>
  <div :id="id" ref="menu" :class="$style.menuItems" popover @beforetoggle="position" @click="closeAfterAction"><slot /></div>
</template>

<style module src="./panels.module.css"></style>
