<script setup>
defineProps({ feedback: Object, busy: Boolean })
defineEmits(['verify'])
</script>

<template>
  <div v-if="feedback.check" class="hub-toast waiting" role="alert">
    {{ feedback.check.label }} · 状态待核对
    <button type="button" :disabled="busy" @click="$emit('verify')">重新读取</button>
  </div>
  <div v-else-if="feedback.wait || feedback.msg" class="hub-toast" role="status">
    {{ feedback.wait ? feedback.action : feedback.msg }}
    <button v-if="!feedback.wait && feedback.open" type="button" @click="feedback.open()">查看收藏</button>
  </div>
</template>
