<script setup>
import {onBeforeUnmount,onUnmounted, onMounted, ref } from 'vue'

defineProps({ title: { type: String, required: true } })
const emit = defineEmits(['close'])
const drawer = ref(null)
const opener=document.activeElement
onMounted(()=>drawer.value.showModal())
onBeforeUnmount(()=>drawer.value?.close())
onUnmounted(()=>{if(opener?.isConnected&&!opener.disabled)opener.focus({preventScroll:true});else document.querySelector('main input[type=search]')?.focus({preventScroll:true})})
</script>

<template>
  <dialog ref="drawer" :class="$style.drawer" :aria-label="title" @cancel.prevent="emit('close')">
    <header :class="$style.drawerHeader">
      <h2>{{ title }}</h2>
      <button type="button" :class="$style.iconButton" aria-label="关闭" @click="emit('close')">×</button>
    </header>
    <slot />
  </dialog>
</template>

<style module src="./panels.module.css"></style>
