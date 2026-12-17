<script setup>
import { relations } from './graphIndex'
import Icon from './SkillIcon.vue'

defineProps({links:{type:Array,required:true}})
defineEmits(['inspect'])
</script>

<template>
  <button v-for="edge in links" :key="edge.source+edge.kind+edge.target" class="edge" :disabled="!edge.node" :class="{broken:edge.issue}"
    :style="{'--edge':edge.issue?'#ff818b':relations[edge.kind][1]}" @click="$emit('inspect',edge.node)">
    <svg viewBox="0 0 70 28" :class="{rev:!edge.forward}"><path d="M3 23 C37 23 28 6 65 6"/><path d="M58 1 L65 6 L58 11"/></svg>
    <span>{{edge.node?.name||edge.key}}<small>{{relations[edge.kind][0]}} {{edge.version?' · '+edge.version:''}}
    {{({missing:'目标缺失',version:'版本待核对',unknown:'暂无法核对'})[edge.issue]}}</small></span>
    <Icon v-if="edge.node" name="next"/>
  </button>
</template>
