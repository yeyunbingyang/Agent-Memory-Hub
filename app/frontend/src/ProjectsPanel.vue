<script setup>
import { ref } from 'vue'
import { useWorkbenchHistory } from './workbenchHistory'
import { currentRoute } from './prototypeRuntime'
import { usePanel } from './panelState'
import ClientPresets from './ClientPresets.vue'
import { request } from './api'
import ProjectSkills from './ProjectSkills.vue'
import ProjectPromptPanel from './ProjectPromptPanel.vue'
import ProjectDocuments from './ProjectDocuments.vue'

import I from './SkillIcon.vue'
const skills = ref(null)
const sections = { prompt: '共用提示词', skills: '项目技能', documents: '项目文档' }
const requested = currentRoute().searchParams.get('tab')
const view = ref(Object.hasOwn(sections, requested) ? requested : 'prompt')
useWorkbenchHistory('projectWorkspace', { view })
const prompt = ref(null)
const templates = ref({})
const selected = ref('')
async function loadTemplates() {
  templates.value = (await request('/core-prompts')).templates
}
const { state, error, perform } = usePanel(null, loadTemplates)
</script>

<template>
  <main id="main" class="hubBoard" :class="$style.page">
    <header class="head row">
      <h1><slot name="heading" /></h1>
      <span class="sp" />
      <button :disabled="skills?.busy" @click="skills.add()">
        <I name="plus" />
        添加项目
      </button>
    </header>
    <ProjectSkills
      ref="skills"
      :hub="view === 'hub'"
      :active="view === 'skills'"
      :can-switch="() => prompt?.confirmSwitch() ?? true"
      @hub="view = 'hub'"
      @select="view === 'hub' && (view = 'prompt')"
    >
      <template #default="{ project }">
        <div v-if="view === 'hub'" class="pad legacy">
          <h2>Hub 项目指令</h2>
          <p>此处只管理 Agent Hub 根目录的 AGENTS.md，追加内容将先打开合并草稿。</p>
          <ClientPresets hub @changed="perform(loadTemplates)" v-slot="{ append }">
            <template v-if="Object.keys(templates).length">
              <select aria-label="选择通用指令" v-model="selected">
                <option value="">选择通用指令</option>
                <option v-for="(item, id) in templates" :key="id" :value="id">{{ item.name }}</option>
              </select>
              <button :disabled="!selected" @click="append(templates[selected].content)">追加到项目指令</button>
            </template>
          </ClientPresets>
        </div>
        <div v-else-if="project" class="tabs" role="group" aria-label="项目工作台">
          <button
            v-for="(label, id) in sections"
            :key="id"
            :class="{ sel: view === id }"
            :aria-pressed="view === id"
            @click="view = id"
          >
            <I :name="{ prompt: 'repo', skills: 'cube', documents: 'doc' }[id]" />
            {{ label }}
          </button>
          <span class="sp" />
          <small>项目 ID　{{ project }}</small>
        </div>
        <p v-if="error" :class="[$style.status, $style.error]" role="alert">无法读取预设。{{ error }}</p>
        <ProjectPromptPanel
          v-if="project"
          v-show="view === 'prompt'"
          :key="project"
          ref="prompt"
          :project="project"
          :presets="state?.prompts"
        />
        <div v-if="project && view === 'documents'" class="legacy pad">
          <ProjectDocuments :key="project" :project="project" />
        </div>
      </template>
    </ProjectSkills>
  </main>
</template>
<style module src="./panels.module.css"></style>
