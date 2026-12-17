// 无脱敏原型（--full 构建）的真实数据入口：默认导出为空，脱敏构建与在线展示构建保持占位数据；
// 只有 `node scripts/build-prototype.mjs --full` 会用 Vite 虚拟模块把它替换为本仓真实文档、真实技能与真实提示词范本。
// 本文件本身不读取磁盘，也不包含任何真实内容，避免真实资料进入脱敏原型。
export const realDocuments = null
export const realSkills = []
export const realCorePrompts = null
