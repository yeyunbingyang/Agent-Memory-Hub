// 仅在当前页面会话内保留项目选择和未保存正文，按项目和原版本隔离。
export const projectContext = { current: '' }
export const projectDrafts = new Map()
