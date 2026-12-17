// 实时快照原型（--live 构建）的实时数据入口：默认导出为空，只有 `build-prototype.mjs --live`
// 会用 Vite 虚拟模块把它替换为本机数据库快照（来自 runtime/prototype-snapshot.local.json）。
// 本文件本身不读取文件，避免真实个人提示词与技能状态进入公开仓库或脱敏原型。
export const liveSnapshot = null
