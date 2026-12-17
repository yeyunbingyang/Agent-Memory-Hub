import { createApp } from 'vue'
import App from './App.vue'
import './controls.css'
import './appearance.css'
import './workbench.css'

import { isPages } from './prototypeRuntime'
import { installReadOnly } from './pagesReadOnly'

if (isPages) installReadOnly()
createApp(App).mount('#app')
